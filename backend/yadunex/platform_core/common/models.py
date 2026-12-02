"""Base model classes.

Every tenant-owned table inherits `TenantScopedModel` and is registered for RLS in its migration via
`EnableTenantIsolation` (see migration_ops.py). A meta-test fails the build if either is missing.
"""

from django.db import models

from .context import get_current, require_current
from .ids import uuid7


class CrossTenantWrite(RuntimeError):
    pass


class BaseModel(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class TenantManager(models.Manager):
    """Default manager: always filtered to the current tenant; refuses to run without a context."""

    def get_queryset(self):
        ctx = require_current()
        return super().get_queryset().filter(tenant_id=ctx.tenant_id)


class TenantScopedModel(BaseModel):
    tenant = models.ForeignKey("tenancy.Institute", on_delete=models.PROTECT, related_name="+", editable=False)

    objects = TenantManager()
    # Unfiltered manager. RLS still applies at the database. Use only in platform-core code paths
    # that set the tenant context explicitly (lint-restricted in module code).
    unscoped = models.Manager()  # noqa: DJ012

    class Meta:
        abstract = True
        base_manager_name = "unscoped"

    def save(self, *args, **kwargs):
        ctx = get_current()
        if self.tenant_id is None:
            self.tenant_id = require_current().tenant_id
        elif ctx is not None and ctx.tenant_id != self.tenant_id:
            raise CrossTenantWrite(f"Refusing to write {type(self).__name__} for another tenant")
        super().save(*args, **kwargs)
