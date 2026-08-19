from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, Field


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class DocumentRecord(BaseModel):
    id: str = Field(default_factory=lambda: f"doc-{uuid4()}")
    source_plugin: str
    source_url: str
    title: str
    text: str
    published_at: datetime | None = None
    collected_at: datetime = Field(default_factory=utcnow)
    content_type: str = "text/plain"
    language: str = "unknown"
    region: str = "Mittelhessen"
    licence_note: str = ""
    research_only: bool = True
    metadata: dict[str, Any] = Field(default_factory=dict)
    sha256: str = ""
    prov_uri: str = ""


class SignalRecord(BaseModel):
    id: str = Field(default_factory=lambda: f"sig-{uuid4()}")
    document_id: str
    title: str
    summary: str
    event_type: str
    mega_trend: str = ""
    macro_trend: str = ""
    micro_trend: str = ""
    local_trend: str = ""
    organisations: list[str] = Field(default_factory=list)
    sectors: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    latitude: float | None = None
    longitude: float | None = None
    occurred_at: datetime | None = None
    direction: Literal[-1, 0, 1] = 0
    strength: float = Field(default=0.5, ge=0, le=1)
    novelty: float = Field(default=0.5, ge=0, le=1)
    confidence: float = Field(default=0.5, ge=0, le=1)
    locality: float = Field(default=0.5, ge=0, le=1)
    source_quote: str = ""
    extraction_method: str = "heuristic"
    model: str = ""
    created_at: datetime = Field(default_factory=utcnow)
    embedding: list[float] = Field(default_factory=list)
    prov_uri: str = ""


class ClusterNode(BaseModel):
    node_id: str
    label: str
    node_type: Literal["organisation", "signal"]
    signal_ids: list[str]
    cluster: int
    x: float
    y: float
    membership: list[float]
    entropy: float
    stability: float
    confidence: float
    locality: float
    tags: list[str] = Field(default_factory=list)
    prov_uri: str = ""


class ClusterResult(BaseModel):
    id: str = Field(default_factory=lambda: f"cluster-run-{uuid4()}")
    created_at: datetime = Field(default_factory=utcnow)
    k: int
    lens: str
    mode: Literal["organisations", "signals"] = "organisations"
    nodes: list[ClusterNode]
    cluster_labels: dict[int, str] = Field(default_factory=dict)
    diagnostics: dict[str, Any] = Field(default_factory=dict)
    prov_uri: str = ""


class AgentRun(BaseModel):
    id: str = Field(default_factory=lambda: f"agent-{uuid4()}")
    agent_plugin: str
    task: str
    status: Literal["queued", "running", "completed", "failed", "unavailable"]
    model: str = ""
    stdout: str = ""
    stderr: str = ""
    started_at: datetime = Field(default_factory=utcnow)
    ended_at: datetime | None = None
    prov_uri: str = ""
