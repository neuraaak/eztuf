"""Build-time native dependency inventories for PEP 770 wheels."""

from __future__ import annotations

import json
import tempfile
import tomllib
from pathlib import Path
from typing import TYPE_CHECKING, Any, override

from hatchling.builders.hooks.plugin.interface import BuildHookInterface

if TYPE_CHECKING:
    from collections.abc import Mapping


NATIVE_CRATES = (Path("src/updater"), Path("src/updater/gui"))


def cargo_sbom(crate: Path) -> dict[str, Any]:
    """Inventory every locked package, including optional and target-only crates."""
    manifest = tomllib.loads((crate / "Cargo.toml").read_text(encoding="utf-8"))
    lock = tomllib.loads((crate / "Cargo.lock").read_text(encoding="utf-8"))
    packages = lock["package"]
    components = []
    references: dict[str, list[tuple[str, str]]] = {}
    for package in packages:
        name, version = package["name"], package["version"]
        reference = f"pkg:cargo/{name}@{version}"
        source = package.get("source", "local")
        if (
            source != "local"
            and source != "registry+https://github.com/rust-lang/crates.io-index"
        ):
            raise ValueError(f"Unsupported Cargo source for inventory: {source}")
        references.setdefault(name, []).append((version, reference))
        component = {
            "type": "library",
            "name": name,
            "version": version,
            "bom-ref": reference,
            "purl": reference,
        }
        if checksum := package.get("checksum"):
            component["hashes"] = [{"alg": "SHA-256", "content": checksum}]
        components.append(component)
    dependencies = []
    for package in packages:
        resolved = []
        for dependency in package.get("dependencies", []):
            parts = dependency.split()
            candidates = references[parts[0]]
            if len(parts) > 1:
                candidates = [
                    candidate for candidate in candidates if candidate[0] == parts[1]
                ]
            if len(candidates) != 1:
                raise ValueError(f"Ambiguous Cargo dependency: {dependency}")
            resolved.append(candidates[0][1])
        dependencies.append(
            {
                "ref": f"pkg:cargo/{package['name']}@{package['version']}",
                "dependsOn": sorted(resolved),
            }
        )
    root = manifest["package"]
    return {
        "bomFormat": "CycloneDX",
        "specVersion": "1.6",
        "version": 1,
        "metadata": {
            "component": {
                "type": "application",
                "name": root["name"],
                "version": root["version"],
                "bom-ref": f"pkg:cargo/{root['name']}@{root['version']}",
            },
            "properties": [
                {
                    "name": "eztuf:inventory-scope",
                    "value": "Cargo.lock: all features, development dependencies and target platforms; not an exact linked-binary inventory",
                }
            ],
        },
        "components": sorted(
            (item for item in components if item["name"] != root["name"]),
            key=lambda item: item["bom-ref"],
        ),
        "dependencies": sorted(dependencies, key=lambda item: item["ref"]),
    }


class CustomBuildHook(BuildHookInterface):
    @override
    def initialize(self, version: str, build_data: dict[str, Any]) -> None:
        if self.target_name != "wheel" or version == "editable":
            return
        self._sbom_dir = tempfile.TemporaryDirectory(prefix="eztuf-sboms-")
        for relative in NATIVE_CRATES:
            crate = Path(self.root) / relative
            bom = cargo_sbom(crate)
            name = bom["metadata"]["component"]["name"]
            destination = Path(self._sbom_dir.name) / f"{name}.cdx.json"
            destination.write_text(
                json.dumps(bom, sort_keys=True, indent=2) + "\n", encoding="utf-8"
            )
            build_data["sbom_files"].append(str(destination))

    @override
    def finalize(
        self, version: str, build_data: Mapping[str, Any], artifact_path: str
    ) -> None:
        if hasattr(self, "_sbom_dir"):
            self._sbom_dir.cleanup()
