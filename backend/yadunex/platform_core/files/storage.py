"""Storage backends. Keys are opaque; callers never build paths themselves."""

import os
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured


class LocalStorage:
    """Filesystem storage for development, tests and single-node on-prem installs."""

    def __init__(self, root: str):
        self.root = Path(root).resolve()

    def _path(self, key: str) -> Path:
        p = (self.root / key).resolve()
        if self.root not in p.parents:  # defence in depth: keys are generated, never user input
            raise ValueError("Invalid storage key")
        return p

    def put(self, key: str, data: bytes) -> None:
        p = self._path(key)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".part")
        tmp.write_bytes(data)
        os.replace(tmp, p)

    def open(self, key: str):
        return self._path(key).open("rb")

    def delete(self, key: str) -> None:
        self._path(key).unlink(missing_ok=True)


_backend = None


def backend():
    """The configured backend. S3-compatible object storage (SSE-KMS, docs/14 §2) plugs in here."""
    global _backend
    if _backend is None:
        kind = settings.YX_FILES.get("BACKEND", "local")
        if kind != "local":
            raise ImproperlyConfigured(f"Storage backend {kind!r} is not available in this build")
        _backend = LocalStorage(settings.YX_FILES["LOCAL_ROOT"])
    return _backend


def reset_backend():
    global _backend
    _backend = None
