from __future__ import annotations

import json
import os
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml


class LayerError(ValueError):
    pass


def deep_merge(base: Any, overlay: Any) -> Any:
    """Mappings recurse; lists/scalars replace; ``{"$delete": true}`` deletes."""
    if isinstance(base, dict) and isinstance(overlay, dict):
        merged = deepcopy(base)
        for key, value in overlay.items():
            if isinstance(value, dict) and value.get("$delete") is True:
                merged.pop(key, None)
                continue
            merged[key] = deep_merge(merged[key], value) if key in merged else deepcopy(value)
        return merged
    return deepcopy(overlay)


@dataclass(frozen=True)
class EffectiveProfile:
    name: str
    config: dict[str, Any]
    layers: tuple[dict[str, Any], ...]
    paths: tuple[Path, ...]


class LayerStack:
    def __init__(self, profile_path: Path):
        self.profile_path = profile_path.resolve()

    def load(self) -> EffectiveProfile:
        if not self.profile_path.exists():
            raise LayerError(f"Profile not found: {self.profile_path}")
        profile = yaml.safe_load(self.profile_path.read_text()) or {}
        paths: list[Path] = []
        layers: list[dict[str, Any]] = []
        effective: dict[str, Any] = {}
        for item in profile.get("layers", []):
            path = (self.profile_path.parent / item).resolve()
            if not path.exists():
                raise LayerError(f"Layer not found: {path}")
            layer = yaml.safe_load(path.read_text()) or {}
            paths.append(path)
            layers.append(layer)
            effective = deep_merge(effective, layer)
        env_name = profile.get("runtime_overlay_env")
        if env_name and os.getenv(env_name):
            raw = os.environ[env_name]
            try:
                overlay = json.loads(raw)
            except json.JSONDecodeError:
                overlay = yaml.safe_load(raw)
            if not isinstance(overlay, dict):
                raise LayerError(f"{env_name} must decode to a mapping")
            overlay = {"name": "runtime-overlay", **overlay}
            layers.append(overlay)
            effective = deep_merge(effective, overlay)
        return EffectiveProfile(
            name=profile.get("name", self.profile_path.stem),
            config=effective,
            layers=tuple(layers),
            paths=tuple(paths),
        )
