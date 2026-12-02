"""Global search (Ctrl+K). Each module registers a provider that searches ONLY what the caller may see, using the
same scope filters as its list endpoints; this core never imports modules (module boundaries, ADR-001)."""

from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class Provider:
    key: str
    module_code: str
    label: str
    #: (authz, ctx, query, limit) -> list of {"id", "title", "subtitle", "url"}
    search: Callable


_providers: dict[str, Provider] = {}


def register(provider: Provider) -> None:
    _providers[provider.key] = provider


def providers() -> list[Provider]:
    return list(_providers.values())
