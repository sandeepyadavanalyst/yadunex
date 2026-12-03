"""File storage: validation by content (magic bytes), quota, tenant-prefixed keys, attachment to records."""

import hashlib
import uuid

from django.conf import settings
from django.db import connection, transaction
from django.db.models import Sum
from django.utils import timezone

from yadunex.platform_core.audit import services as audit
from yadunex.platform_core.common.context import require_current
from yadunex.platform_core.common.errors import EntitlementLimitReached, NotFoundError, ValidationFailed

from . import storage
from .models import StoredFile

GB = 1024**3

# Allowed types are recognised from the bytes, never from the name or the browser's claim. No SVG, HTML or
# scripts: anything a browser could execute is refused outright.
_ZIP_EXT = {
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
}
_TEXT_EXT = {"txt": "text/plain", "csv": "text/csv"}


def sniff(data: bytes, name: str) -> str | None:
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if data.startswith(b"%PDF-"):
        return "application/pdf"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data.startswith(b"PK\x03\x04") and ext in _ZIP_EXT:
        return _ZIP_EXT[ext]
    if data[4:8] == b"ftyp" and ext in ("mp4", "m4a"):
        return "video/mp4" if ext == "mp4" else "audio/mp4"
    if ext in _TEXT_EXT and b"\x00" not in data[:4096]:
        try:
            head = data[:4096].decode("utf-8")
        except UnicodeDecodeError:
            return None
        if "<script" in head.lower() or "<html" in head.lower():
            return None
        return _TEXT_EXT[ext]
    return None


#: The name must also agree with the content, so a download never arrives as "photo.exe" holding a PNG.
EXTENSIONS = {
    "application/pdf": {"pdf"},
    "image/png": {"png"},
    "image/jpeg": {"jpg", "jpeg"},
    "image/gif": {"gif"},
    "image/webp": {"webp"},
    "video/mp4": {"mp4"},
    "audio/mp4": {"m4a"},
    **{t: {e} for e, t in _ZIP_EXT.items()},
    **{t: {e} for e, t in _TEXT_EXT.items()},
}


def _err(field, message, code="invalid"):
    return ValidationFailed(errors=[{"field": field, "code": code, "message": message}])


def storage_used(tenant_id=None) -> int:
    tenant_id = tenant_id or require_current().tenant_id
    return (
        StoredFile.unscoped.filter(tenant_id=tenant_id, status=StoredFile.Status.ACTIVE).aggregate(s=Sum("size"))["s"]
        or 0
    )


def _enforce_storage(extra: int) -> None:
    from yadunex.platform_core.billing import entitlements

    ctx = require_current()
    limit_gb = entitlements.value("limit:storage_gb", ctx.tenant_id)
    if limit_gb is None:
        return
    with connection.cursor() as cur:  # serialise concurrent uploads of this tenant (same pattern as enforce_limit)
        cur.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", [f"quota:{ctx.tenant_id}:storage"])
    if storage_used(ctx.tenant_id) + extra > limit_gb * GB:
        raise EntitlementLimitReached(
            f"Your plan's file storage ({limit_gb} GB) is full.",
            meta={"feature": "limit:storage_gb", "limit": limit_gb},
        )


@transaction.atomic
def store(data: bytes, name: str, *, purpose: str) -> StoredFile:
    ctx = require_current()
    limits = settings.YX_FILES["MAX_BYTES"]
    if purpose not in limits:
        raise _err("purpose", "Unknown upload purpose")
    if not data:
        raise _err("file", "The file is empty", "required")
    if len(data) > limits[purpose]:
        raise _err("file", f"Files can be at most {limits[purpose] // (1024 * 1024)} MB", "too_large")
    clean_name = (name or "file").replace("\\", "/").rsplit("/", 1)[-1].strip()[:255] or "file"
    content_type = sniff(data, clean_name)
    if content_type is None:
        raise _err("file", "This file type isn't allowed. Use PDF, images, Office documents, text or CSV.", "type")
    ext = clean_name.rsplit(".", 1)[-1].lower() if "." in clean_name else ""
    if ext not in EXTENSIONS[content_type]:
        raise _err("file", f"The file's content doesn't match its name (it is {content_type}).", "type_mismatch")
    _enforce_storage(len(data))
    key = f"t/{ctx.tenant_id}/{timezone.now():%Y/%m}/{uuid.uuid4().hex}"
    storage.backend().put(key, data)
    f = StoredFile.objects.create(
        key=key,
        original_name=clean_name,
        content_type=content_type,
        size=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
        purpose=purpose,
        uploaded_by_id=ctx.membership_id,
    )
    audit.record(
        "files.upload", "files.stored_file", f.id, changes={"name": clean_name, "size": len(data), "purpose": purpose}
    )
    return f


def claim(file_id, *, owner_type: str, owner_id, purpose: str | None = None) -> StoredFile:
    """Attach an uploaded file to a record. Only the uploader can attach, and only once."""
    ctx = require_current()
    f = StoredFile.objects.select_for_update().filter(id=file_id, status=StoredFile.Status.ACTIVE).first()
    if f is None or (f.uploaded_by_id and str(f.uploaded_by_id) != str(ctx.membership_id)):
        raise NotFoundError("File not found")
    if f.owner_type and (f.owner_type != owner_type or str(f.owner_id) != str(owner_id)):
        raise _err("file_id", "This file is already attached elsewhere", "attached")
    if purpose and f.purpose != purpose:
        raise _err("file_id", "This file was uploaded for something else", "purpose")
    f.owner_type, f.owner_id = owner_type, owner_id
    f.save(update_fields=["owner_type", "owner_id", "updated_at"])
    return f


def delete(f: StoredFile) -> None:
    if f.status == StoredFile.Status.DELETED:
        return
    f.status = StoredFile.Status.DELETED
    f.save(update_fields=["status", "updated_at"])
    key = f.key
    transaction.on_commit(lambda: storage.backend().delete(key))
    audit.record("files.delete", "files.stored_file", f.id, changes={"name": f.original_name})


def can_read(authz, ctx, f: StoredFile) -> bool:
    if f.status != StoredFile.Status.ACTIVE:
        return False
    if not f.owner_type:
        return bool(ctx.membership_id) and str(f.uploaded_by_id) == str(ctx.membership_id)
    from .registry import reader

    check = reader(f.owner_type)
    return bool(check and check(authz, ctx, f))
