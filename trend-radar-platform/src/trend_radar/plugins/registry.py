from __future__ import annotations

import importlib.metadata
import importlib.util
import json
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import Any, Iterable

import yaml

from .manifest import PluginKind, PluginManifest


class PluginError(RuntimeError):
    pass


@dataclass
class RegisteredPlugin:
    manifest: PluginManifest
    enabled: bool
    effective_config: dict[str, Any]
    module: ModuleType | None = None


class PluginRegistry:
    """Plugin manifests with a hard boundary between declarative and executable plugins."""

    def __init__(self, roots: Iterable[Path], layer_config: dict[str, Any]):
        self.roots = [Path(p).resolve() for p in roots if Path(p).exists()]
        self.layer_config = layer_config
        self._plugins: dict[str, RegisteredPlugin] = {}

    def discover(self) -> None:
        self._plugins.clear()
        manifests: dict[str, PluginManifest] = {}
        for root in self.roots:
            for path in root.rglob("plugin.yaml"):
                manifest = PluginManifest.from_path(path)
                if manifest.id in manifests:
                    raise PluginError(f"Duplicate plugin id {manifest.id}: {path}")
                manifests[manifest.id] = manifest
        for ep in importlib.metadata.entry_points(group="mittelhessen_trend.plugins"):
            obj = ep.load()
            manifest = PluginManifest.model_validate(obj.manifest())
            manifest.root = Path(getattr(obj, "root", ".")).resolve()
            manifests[manifest.id] = manifest
        configured = self.layer_config.get("plugins", {})
        for plugin_id, manifest in manifests.items():
            override = configured.get(plugin_id, {}) or {}
            enabled = bool(override.get("enabled", True))
            config = {**manifest.config, **(override.get("config", {}) or {})}
            self._plugins[plugin_id] = RegisteredPlugin(manifest, enabled, config)
        self._validate_requirements()

    def _validate_requirements(self) -> None:
        enabled = {pid for pid, item in self._plugins.items() if item.enabled}
        for pid, item in self._plugins.items():
            if not item.enabled:
                continue
            missing = [req for req in item.manifest.requires if req not in enabled]
            if missing:
                raise PluginError(f"Plugin {pid} has disabled/missing requirements: {missing}")

    def all(self, kind: PluginKind | None = None) -> list[RegisteredPlugin]:
        values = list(self._plugins.values())
        if kind is not None:
            values = [p for p in values if p.manifest.kind is kind]
        return sorted(values, key=lambda p: p.manifest.id)

    def get(self, plugin_id: str) -> RegisteredPlugin:
        if plugin_id not in self._plugins:
            raise PluginError(f"Unknown plugin: {plugin_id}")
        return self._plugins[plugin_id]

    def load_python(self, plugin_id: str) -> ModuleType:
        plugin = self.get(plugin_id)
        if plugin.module is not None:
            return plugin.module
        manifest = plugin.manifest
        if not manifest.trusted:
            raise PluginError("Untrusted executable plugins are not loaded into the server process")
        if not manifest.entrypoint or manifest.entrypoint == "declarative":
            raise PluginError(f"Plugin {plugin_id} has no Python entrypoint")
        file_name, _, _symbol = manifest.entrypoint.partition(":")
        path = (manifest.root / file_name).resolve()
        if manifest.root not in path.parents:
            raise PluginError("Entrypoint escapes plugin root")
        spec = importlib.util.spec_from_file_location(f"trend_plugin_{plugin_id.replace('.', '_')}", path)
        if spec is None or spec.loader is None:
            raise PluginError(f"Unable to import {path}")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        plugin.module = module
        return module

    def view_descriptors(self) -> list[dict[str, Any]]:
        result = []
        for plugin in self.all(PluginKind.VIEW):
            if not plugin.enabled:
                continue
            manifest = plugin.manifest
            view = manifest.view
            assert view is not None
            entry = None
            if view.entry:
                entry = f"/plugin-assets/{manifest.id}/{view.entry}"
            result.append(
                {
                    "id": manifest.id,
                    "name": manifest.name,
                    "description": manifest.description,
                    "route": view.route,
                    "title": view.title,
                    "icon": view.icon,
                    "order": view.order,
                    "renderer": view.renderer,
                    "schema": view.screen_schema,
                    "sandbox": view.sandbox or not manifest.trusted,
                    "entry": entry,
                    "capabilities": manifest.capabilities,
                }
            )
        return sorted(result, key=lambda item: (item["order"], item["id"]))

    def asset_path(self, plugin_id: str, relative: str) -> Path:
        plugin = self.get(plugin_id)
        root = plugin.manifest.root
        if plugin.manifest.kind is not PluginKind.VIEW or root is None:
            raise PluginError("Not a view plugin")
        path = (root / relative).resolve()
        if root not in path.parents and path != root:
            raise PluginError("Asset escapes plugin root")
        if not path.is_file():
            raise PluginError("Asset not found")
        return path

    @staticmethod
    def install_declarative(user_root: Path, manifest_data: dict[str, Any], html: str | None = None) -> PluginManifest:
        manifest = PluginManifest.model_validate(manifest_data)
        if manifest.trusted or manifest.entrypoint not in (None, "declarative"):
            raise PluginError("Ordinary users may install only declarative plugins")
        if manifest.kind not in (PluginKind.SOURCE, PluginKind.VIEW):
            raise PluginError("User-installable declarative plugins must be source or view plugins")
        if manifest.kind is PluginKind.VIEW:
            assert manifest.view is not None
            if manifest.view.renderer not in ("declarative", "iframe"):
                raise PluginError("User views must use the declarative or iframe renderer")
            if manifest.view.renderer == "iframe" and not html:
                raise PluginError("Iframe view plugins require HTML content")
        target = user_root / manifest.id
        if target.exists():
            raise PluginError("Plugin already exists")
        target.mkdir(parents=True)
        (target / "plugin.yaml").write_text(yaml.safe_dump(manifest_data, sort_keys=False))
        if html:
            (target / "index.html").write_text(html)
        return PluginManifest.from_path(target / "plugin.yaml")

    def snapshot(self) -> list[dict[str, Any]]:
        return [
            {
                "id": p.manifest.id,
                "name": p.manifest.name,
                "version": p.manifest.version,
                "kind": p.manifest.kind.value,
                "description": p.manifest.description,
                "enabled": p.enabled,
                "trusted": p.manifest.trusted,
                "capabilities": p.manifest.capabilities,
                "requires": p.manifest.requires,
                "config": p.effective_config,
                "root": str(p.manifest.root) if p.manifest.root else None,
            }
            for p in self.all()
        ]
