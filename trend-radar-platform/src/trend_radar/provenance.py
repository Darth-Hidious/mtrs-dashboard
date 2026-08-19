from __future__ import annotations

import hashlib
import json
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from rdflib import Graph, Literal, Namespace, RDF, URIRef
from rdflib.namespace import DCTERMS, PROV, XSD

MTR = Namespace("https://example.org/mittelhessen-trend-radar/")
SCHEMA = Namespace("https://schema.org/")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def content_uri(kind: str, value: Any) -> URIRef:
    raw = value if isinstance(value, bytes) else json.dumps(value, sort_keys=True, default=str).encode()
    digest = hashlib.sha256(raw).hexdigest()
    return URIRef(f"urn:mtr:{kind}:sha256:{digest}")


class ProvLedger:
    """Persistent PROV-O graph with content-addressed entities."""

    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.graph = Graph()
        self.graph.bind("prov", PROV)
        self.graph.bind("mtr", MTR)
        self.graph.bind("dcterms", DCTERMS)
        self.graph.bind("schema", SCHEMA)
        self._lock = threading.RLock()
        if self.path.exists():
            try:
                self.graph.parse(self.path, format="trig")
            except Exception:
                pass
        self.software_agent = URIRef("urn:mtr:agent:software:mittelhessen-trend-radar-0.3.0")
        self.graph.add((self.software_agent, RDF.type, PROV.SoftwareAgent))
        self.graph.add((self.software_agent, DCTERMS.title, Literal("Mittelhessen Trend Radar 0.3.0")))

    def _attrs(self, subject: URIRef, attrs: dict[str, Any]) -> None:
        for key, value in attrs.items():
            if value is None or value == "":
                continue
            predicate = MTR[key]
            if isinstance(value, (list, dict)):
                obj = Literal(json.dumps(value, sort_keys=True), datatype=RDF.JSON)
            elif isinstance(value, datetime):
                obj = Literal(value.isoformat(), datatype=XSD.dateTime)
            elif isinstance(value, bool):
                obj = Literal(value, datatype=XSD.boolean)
            elif isinstance(value, (int, float)):
                obj = Literal(value)
            else:
                obj = Literal(str(value))
            self.graph.add((subject, predicate, obj))

    def agent(self, identifier: str, kind: str, attrs: dict[str, Any] | None = None) -> URIRef:
        uri = URIRef(identifier)
        cls = PROV.SoftwareAgent if kind == "software" else PROV.Organization if kind == "organization" else PROV.Agent
        self.graph.add((uri, RDF.type, cls))
        self._attrs(uri, attrs or {})
        return uri

    def entity(self, kind: str, value: Any, attrs: dict[str, Any] | None = None, uri: str | None = None) -> URIRef:
        ref = URIRef(uri) if uri else content_uri(kind, value)
        self.graph.add((ref, RDF.type, PROV.Entity))
        self.graph.add((ref, RDF.type, MTR[kind]))
        self._attrs(ref, attrs or {})
        return ref

    def activity(
        self,
        kind: str,
        attrs: dict[str, Any] | None = None,
        started: datetime | None = None,
        ended: datetime | None = None,
    ) -> URIRef:
        start = started or _now()
        end = ended or _now()
        ref = content_uri("activity", {"kind": kind, "attrs": attrs or {}, "started": start.isoformat()})
        self.graph.add((ref, RDF.type, PROV.Activity))
        self.graph.add((ref, RDF.type, MTR[kind]))
        self.graph.add((ref, PROV.startedAtTime, Literal(start.isoformat(), datatype=XSD.dateTime)))
        self.graph.add((ref, PROV.endedAtTime, Literal(end.isoformat(), datatype=XSD.dateTime)))
        self._attrs(ref, attrs or {})
        self.graph.add((ref, PROV.wasAssociatedWith, self.software_agent))
        return ref

    def generated(self, entity: URIRef, activity: URIRef) -> None:
        self.graph.add((entity, PROV.wasGeneratedBy, activity))

    def used(self, activity: URIRef, entity: URIRef) -> None:
        self.graph.add((activity, PROV.used, entity))

    def derived(self, entity: URIRef, source: URIRef) -> None:
        self.graph.add((entity, PROV.wasDerivedFrom, source))

    def associated(self, activity: URIRef, agent: URIRef) -> None:
        self.graph.add((activity, PROV.wasAssociatedWith, agent))

    def attributed(self, entity: URIRef, agent: URIRef) -> None:
        self.graph.add((entity, PROV.wasAttributedTo, agent))

    def primary_source(self, entity: URIRef, source: URIRef) -> None:
        self.graph.add((entity, PROV.hadPrimarySource, source))

    def save(self) -> None:
        with self._lock:
            temp = self.path.with_suffix(".tmp")
            self.graph.serialize(temp, format="trig")
            temp.replace(self.path)

    def serialize(self, fmt: str = "json-ld") -> str:
        formats = {"json-ld": "json-ld", "turtle": "turtle", "trig": "trig"}
        if fmt not in formats:
            raise ValueError("format must be json-ld, turtle or trig")
        value = self.graph.serialize(format=formats[fmt], indent=2)
        return value.decode() if isinstance(value, bytes) else value

    def neighbourhood(self, uri: str, depth: int = 3) -> dict[str, Any]:
        root = URIRef(uri)
        frontier = {root}
        seen = {root}
        triples: set[tuple] = set()
        for _ in range(max(0, min(depth, 6))):
            nxt = set()
            for node in frontier:
                for triple in self.graph.triples((node, None, None)):
                    triples.add(triple)
                    if isinstance(triple[2], URIRef) and triple[2] not in seen:
                        nxt.add(triple[2])
                for triple in self.graph.triples((None, None, node)):
                    triples.add(triple)
                    if isinstance(triple[0], URIRef) and triple[0] not in seen:
                        nxt.add(triple[0])
            seen |= nxt
            frontier = nxt
        nodes = sorted({str(x) for t in triples for x in (t[0], t[2]) if isinstance(x, URIRef)})
        edges = [{"source": str(s), "predicate": str(p), "target": str(o)} for s, p, o in triples]
        return {"root": uri, "nodes": nodes, "edges": edges}
