"""Public callback contracts for applications embedding eztuf."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from typing import Any


from collections.abc import Callable
from pathlib import Path
from typing import Literal, Protocol, TypedDict

type Theme = Literal["light", "dark", "system"]
type PasswordProvider = Callable[[Path], str | None]


class Installer(Protocol):
    """Install an update; return False to cancel, None or True after handoff."""

    def __call__(
        self, *, src_dir: Path, dst_dir: Path, **kwargs: Any
    ) -> bool | None: ...


class RolesDict[T](TypedDict):
    """One setting for each of the four supported TUF roles."""

    root: T
    targets: T
    snapshot: T
    timestamp: T


__all__ = ["Installer", "PasswordProvider", "RolesDict", "Theme"]
