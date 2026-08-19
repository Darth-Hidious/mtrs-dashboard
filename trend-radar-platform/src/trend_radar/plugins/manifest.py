from __future__ import annotations

import re
from enum import StrEnum
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

PLUGIN_ID = re.compile(r"^[a-z][a-z0-9_.-]{2,127}$")


class PluginKind(StrEnum):
    SOURCE = "source"
    TRANSFORM = "transform"
    MODEL = "model"
    AGENT = "agent"
    VIEW = "view"


class ViewConfig(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    route: str
    title: str
    icon: str = "grid"
    order: int = 100
    renderer: str
    screen_schema: dict[str, Any] = Field(default_factory=dict, alias="schema", serialization_alias="schema")
    entry: str | None = None
    sandbox: bool = False


class PluginManifest(BaseModel):
    id: str
    name: str
    version: str = "0.1.0"
    kind: PluginKind
    description: str = ""
    entrypoint: str | None = None
    trusted: bool = False
    capabilities: list[str] = Field(default_factory=list)
    requires: list[str] = Field(default_factory=list)
    config: dict[str, Any] = Field(default_factory=dict)
    view: ViewConfig | None = None
    root: Path | None = Field(default=None, exclude=True)

    @field_validator("id")
    @classmethod
    def valid_id(cls, value: str) -> str:
        if not PLUGIN_ID.match(value):
            raise ValueError("plugin id must be lowercase and contain only letters, digits, . _ -")
        return value

    @model_validator(mode="after")
    def validate_view(self) -> "PluginManifest":
        if self.kind is PluginKind.VIEW and self.view is None:
            raise ValueError("view plugins require a view section")
        return self

    @classmethod
    def from_path(cls, path: Path) -> "PluginManifest":
        manifest = cls.model_validate(yaml.safe_load(path.read_text()) or {})
        manifest.root = path.parent.resolve()
        return manifest
