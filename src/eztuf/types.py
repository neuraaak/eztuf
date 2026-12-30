"""Public callback contracts for applications embedding eztuf."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from typing import Any


from collections.abc import Callable
from pathlib import Path
from typing import Literal, Protocol, TypedDict

type Theme = Literal["light", "dark", "system"]
type GuiLanguage = Literal["system", "en", "fr"]
type GuiLayout = Literal["classic", "centered", "split", "compact"]
type GuiButtons = Literal["rounded", "pill", "square"]
type GuiBackground = Literal[
    "plain", "cubes", "data", "matrix", "ripple", "contours", "circuit", "orbits"
]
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


__all__ = [
    "GuiBackground",
    "GuiButtons",
    "GuiLanguage",
    "GuiLayout",
    "Installer",
    "PasswordProvider",
    "RolesDict",
    "Theme",
]
