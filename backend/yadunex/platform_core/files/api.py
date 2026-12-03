from urllib.parse import quote

from django.http import FileResponse
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response

from yadunex.platform_core.common.api import TenantAPIView
from yadunex.platform_core.common.errors import NotFoundError, PermissionDeniedError, ValidationFailed

from . import services, storage
from .models import StoredFile

INLINE_TYPES = ("image/png", "image/jpeg", "image/gif", "image/webp", "application/pdf")


def file_payload(f: StoredFile) -> dict:
    return {
        "id": str(f.id),
        "name": f.original_name,
        "content_type": f.content_type,
        "size": f.size,
        "purpose": f.purpose,
        "created_at": f.created_at,
        "url": f"/files/{f.id}/content",
    }


class _Files(TenantAPIView):
    module_code = "institute"  # always-on core service

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if self.ctx.membership_id is None:
            raise PermissionDeniedError()

    def _readable(self, pk) -> StoredFile:
        f = StoredFile.objects.filter(id=pk).first()
        if f is None or not services.can_read(self.authz, self.ctx, f):
            raise NotFoundError()  # no existence oracle
        return f


class FileUploadView(_Files):
    """Upload first, then attach by id in the owning module's own request (which checks its permissions)."""

    parser_classes = [MultiPartParser]

    def post(self, request):
        upload = request.FILES.get("file")
        if upload is None:
            raise ValidationFailed(errors=[{"field": "file", "code": "required", "message": "Choose a file to upload"}])
        limit = max(services.settings.YX_FILES["MAX_BYTES"].values())
        if upload.size > limit:  # refuse before reading it into memory
            raise ValidationFailed(errors=[{"field": "file", "code": "too_large", "message": "The file is too large"}])
        f = services.store(upload.read(), upload.name, purpose=str(request.data.get("purpose", "")))
        return Response(file_payload(f), status=201)


class FileDetailView(_Files):
    def get(self, request, pk):
        return Response(file_payload(self._readable(pk)))

    def delete(self, request, pk):
        f = self._readable(pk)
        if f.owner_type or str(f.uploaded_by_id) != str(self.ctx.membership_id):
            raise PermissionDeniedError("Remove attached files from the record they belong to")
        services.delete(f)
        return Response(status=204)


class FileContentView(_Files):
    allow_when_read_only = True

    def get(self, request, pk):
        f = self._readable(pk)
        inline = request.query_params.get("disposition") == "inline" and f.content_type in INLINE_TYPES
        resp = FileResponse(storage.backend().open(f.key), content_type=f.content_type)
        resp["Content-Length"] = str(f.size)
        resp["Content-Disposition"] = (
            f"{'inline' if inline else 'attachment'}; filename*=UTF-8''{quote(f.original_name)}"
        )
        # Never let the browser treat stored bytes as a page of our origin.
        resp["X-Content-Type-Options"] = "nosniff"
        resp["Content-Security-Policy"] = "sandbox; default-src 'none'; img-src 'self'; style-src 'unsafe-inline'"
        resp["Cache-Control"] = "private, no-store"
        return resp
