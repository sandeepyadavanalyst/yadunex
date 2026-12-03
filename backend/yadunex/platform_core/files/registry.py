"""Who may read a file attached to a module record is that module's decision. Modules register a checker per
owner_type; the files core never imports modules (ADR-001)."""

from collections.abc import Callable

#: owner_type -> (authz, ctx, stored_file) -> bool
_readers: dict[str, Callable] = {}


def register_reader(owner_type: str, can_read: Callable) -> None:
    _readers[owner_type] = can_read


def reader(owner_type: str) -> Callable | None:
    return _readers.get(owner_type)
