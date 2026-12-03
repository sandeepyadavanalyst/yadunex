"""Module manifest framework (docs/04-module-dependency-matrix.md §5).

Every module declares what it is — dependencies, permissions, settings, navigation — in one manifest.
The permission catalog, module catalog and configuration definitions are derived from manifests,
so nothing about modules or permissions is hard-coded elsewhere.
"""

from __future__ import annotations

from dataclasses import dataclass, field

HARD = "hard"
SOFT = "soft"

ACTIONS = (
    "view",
    "create",
    "update",
    "delete",
    "approve",
    "reject",
    "verify",
    "publish",
    "export",
    "import",
    "print",
    "assign",
    "configure",
    "override",
    "reverse",
)


@dataclass(frozen=True)
class Perm:
    code: str
    description: str = ""
    sensitive: bool = False
    system_critical: bool = False
    # Role-template codes that receive this permission by default (see rbac/templates.py)
    default_roles: tuple[str, ...] = ()

    def __post_init__(self):
        parts = self.code.split(".")
        if len(parts) != 3 or parts[2] not in ACTIONS or not all(parts):
            raise ValueError(f"Invalid permission code {self.code!r}; expected module.resource.action")


@dataclass(frozen=True)
class Setting:
    key: str
    schema: dict
    default: object
    scopes: tuple[str, ...] = ("institute", "campus")
    description: str = ""
    sensitive: bool = False


@dataclass(frozen=True)
class NavItem:
    key: str
    label: str
    path: str
    permission: str
    icon: str = ""
    #: Sidebar section ("Academics", "People", "Administration"…). Empty = top level.
    group: str = ""


@dataclass(frozen=True)
class ModuleManifest:
    code: str
    name: str
    version: str = "1.0.0"
    tier: str = "core"
    toggleable: bool = True
    depends_on: dict[str, str] = field(default_factory=dict)
    permissions: tuple[Perm, ...] = ()
    settings: tuple[Setting, ...] = ()
    nav: tuple[NavItem, ...] = ()
    implemented: bool = True

    def hard_dependencies(self) -> list[str]:
        return [code for code, kind in self.depends_on.items() if kind == HARD]


class ModuleRegistry:
    def __init__(self):
        self._modules: dict[str, ModuleManifest] = {}

    def register(self, manifest: ModuleManifest) -> None:
        existing = self._modules.get(manifest.code)
        # An implemented manifest replaces a catalog placeholder for the same module.
        if existing and existing.implemented and manifest.implemented and existing != manifest:
            raise ValueError(f"Module {manifest.code!r} registered twice")
        if existing and existing.implemented and not manifest.implemented:
            return
        for perm in manifest.permissions:
            if not perm.code.startswith(f"{manifest.code}."):
                raise ValueError(f"Permission {perm.code} must be namespaced by module {manifest.code}")
        self._modules[manifest.code] = manifest

    def get(self, code: str) -> ModuleManifest:
        return self._modules[code]

    def all(self) -> list[ModuleManifest]:
        return sorted(self._modules.values(), key=lambda m: m.code)

    def permissions(self) -> list[Perm]:
        return [p for m in self.all() for p in m.permissions]

    def settings(self) -> dict[str, Setting]:
        return {s.key: s for m in self.all() for s in m.settings}

    def validate(self) -> None:
        for m in self.all():
            for dep in m.depends_on:
                if dep not in self._modules:
                    raise ValueError(f"Module {m.code} depends on unknown module {dep}")
        # cycle detection on hard deps
        visiting, done = set(), set()

        def visit(code, path):
            if code in done:
                return
            if code in visiting:
                raise ValueError(f"Dependency cycle: {' -> '.join([*path, code])}")
            visiting.add(code)
            for dep in self._modules[code].hard_dependencies():
                visit(dep, [*path, code])
            visiting.discard(code)
            done.add(code)

        for m in self.all():
            visit(m.code, [])


registry = ModuleRegistry()
