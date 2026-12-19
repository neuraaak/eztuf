"""Repository internals, ported from tufup 0.9.0 (MIT, Dennis)."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from importlib.machinery import ModuleSpec
    from typing import Any


import ast
import importlib.util
import logging
import pathlib
import sys

# Third-party imports
# Local imports
from eztuf.repo._types import _NOT_FOUND

logger = logging.getLogger(__name__)


def _find_module_spec(module_name: str, root_dir: pathlib.Path) -> ModuleSpec:
    """Find a module in root_dir, or else on sys.path."""
    path_start = root_dir.joinpath(*module_name.split("."))
    candidates = [
        path_start.with_name(path_start.name + ".py"),
        path_start / "__init__.py",
    ]
    module_path = next((path for path in candidates if path.is_file()), None)
    spec = None
    if module_path is not None:
        spec = importlib.util.spec_from_file_location(module_name, module_path)
    spec = spec or importlib.util.find_spec(module_name)
    if spec is None:
        raise ModuleNotFoundError(module_name)
    return spec


def _find_literal_assignment(source_path: pathlib.Path, name: str) -> Any:
    """
    Return the literal value assigned to name at the top level of a module
    source, or _NOT_FOUND if there is none or the value is not a literal.
    """
    tree = ast.parse(source_path.read_bytes())
    for statement in tree.body:
        if isinstance(statement, ast.Assign):
            targets, value = statement.targets, statement.value
        elif isinstance(statement, ast.AnnAssign) and statement.value:
            targets, value = [statement.target], statement.value
        else:
            continue
        if any(isinstance(t, ast.Name) and t.id == name for t in targets):
            try:
                return ast.literal_eval(value)
            except (ValueError, TypeError, SyntaxError):
                return _NOT_FOUND  # not a literal: fall back to import
    return _NOT_FOUND


def _read_attr(attr_desc: str, root_dir: pathlib.Path | None = None) -> Any:
    """
    Read a module attribute, e.g. "my_app.__version__", without importing the
    module if possible.

    Same lookup as ``setuptools.config.expand.read_attr``, which tufup used: the
    module is searched in root_dir (default: cwd), then on sys.path, and its
    source is parsed for a literal assignment to the attribute. The module is
    imported only when that fails.
    """
    module_name, _, attr_name = attr_desc.rpartition(".")
    module_name = module_name or "__init__"
    spec = _find_module_spec(module_name, root_dir or pathlib.Path.cwd())
    if spec.origin and spec.origin.endswith(".py"):
        value = _find_literal_assignment(pathlib.Path(spec.origin), attr_name)
        if value is not _NOT_FOUND:
            return value
    # import the module
    module = sys.modules.get(module_name)
    if module is None:
        module = importlib.util.module_from_spec(spec)
        sys.modules[module_name] = module
        if spec.loader is None:
            raise ImportError(f"no loader for module {module_name}")
        spec.loader.exec_module(module)
    return getattr(module, attr_name)


def validate_config(config: dict) -> None:
    """Reject unsupported settings and invalid values before filesystem changes."""
    from tuf.api.metadata import TOP_LEVEL_ROLE_NAMES

    from eztuf.common import TargetMeta

    allowed = {
        "app_name",
        "app_version_attr",
        "repo_dir",
        "keys_dir",
        "key_map",
        "encrypted_keys",
        "expiration_days",
        "thresholds",
    }
    if not isinstance(config, dict):
        raise ValueError("Repository configuration must be a JSON object")
    unknown = config.keys() - allowed
    if unknown:
        raise ValueError(f"Unknown repository settings: {sorted(unknown)}")
    name = config.get("app_name")
    if not isinstance(name, str) or not name:
        raise ValueError("app_name must be a nonempty string")
    TargetMeta(name=name, version="0")
    attr = config.get("app_version_attr")
    if attr is not None and not isinstance(attr, str):
        raise ValueError("app_version_attr must be a string or null")
    for key in ("repo_dir", "keys_dir"):
        value = config.get(key)
        if value is not None and (
            not isinstance(value, (str, pathlib.Path)) or not str(value).strip()
        ):
            raise ValueError(f"{key} must be a nonempty path or null")
    encrypted = config.get("encrypted_keys")
    if encrypted is not None and (
        not isinstance(encrypted, list)
        or not all(isinstance(item, str) and item for item in encrypted)
    ):
        raise ValueError("encrypted_keys must be a list of nonempty names")
    for key in ("key_map", "expiration_days", "thresholds"):
        value = config.get(key)
        if value is None:
            continue
        if not isinstance(value, dict) or set(value) != set(TOP_LEVEL_ROLE_NAMES):
            raise ValueError(f"{key} must define root, targets, snapshot and timestamp")
        for role, setting in value.items():
            if key == "key_map":
                valid = (
                    isinstance(setting, list)
                    and bool(setting)
                    and all(isinstance(item, str) and bool(item) for item in setting)
                )
            else:
                valid = type(setting) is int and setting > 0
            if not valid:
                raise ValueError(
                    f"Invalid {key}.{role}: expected {'a nonempty list of key names' if key == 'key_map' else 'a positive integer'}"
                )
