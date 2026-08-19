from __future__ import annotations

import hashlib
import re

from pydantic import BaseModel, Field, ValidationError

from .models import DocumentRecord, SignalRecord
from .openrouter import LlmNotConfigured, OpenRouterClient
from .provenance import ProvLedger


class ExtractedSignal(BaseModel):
    title: str
    summary: str
    event_type: str = "weak-signal"
    mega_trend: str = ""
    macro_trend: str = ""
    micro_trend: str = ""
    local_trend: str = ""
    organisations: list[str] = Field(default_factory=list)
    sectors: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    latitude: float | None = None
    longitude: float | None = None
    direction: int = Field(default=0, ge=-1, le=1)
    strength: float = Field(default=0.5, ge=0, le=1)
    novelty: float = Field(default=0.5, ge=0, le=1)
    confidence: float = Field(default=0.5, ge=0, le=1)
    locality: float = Field(default=0.5, ge=0, le=1)
    source_quote: str = ""


class ExtractionEnvelope(BaseModel):
    signals: list[ExtractedSignal] = Field(default_factory=list)


SYSTEM_PROMPT = """You extract regional trend signals for research. Return strict JSON only.
Do not invent facts, organisations, dates, coordinates or locations. Distinguish direct evidence
from inference. A weak signal is an observed event, not a generic prediction. Keep source_quote
verbatim and under 280 characters. Use the hierarchy mega trend -> macro trend -> micro trend ->
local manifestation. Output {"signals": [objects with title, summary, event_type, mega_trend,
macro_trend, micro_trend, local_trend, organisations, sectors, tags, latitude, longitude,
direction (-1/0/1), strength, novelty, confidence, locality, source_quote]}. If there is no
defensible signal, return an empty list."""


class SignalExtractor:
    def __init__(self, client: OpenRouterClient, ledger: ProvLedger):
        self.client = client
        self.ledger = ledger

    async def extract(self, document: DocumentRecord) -> list[SignalRecord]:
        prompt = (
            f"SOURCE TITLE: {document.title}\nSOURCE URL: {document.source_url}\n"
            f"REGION: {document.region}\n\nTEXT:\n{document.text[:18000]}"
        )
        input_hash = hashlib.sha256(prompt.encode()).hexdigest()
        try:
            raw, metadata = await self.client.chat_json(
                [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": prompt},
                ]
            )
            envelope = ExtractionEnvelope.model_validate(raw)
            method = "openrouter-llm"
            model = metadata.get("model", "")
        except LlmNotConfigured:
            envelope = ExtractionEnvelope(signals=self._heuristic(document))
            metadata = {"provider": "local", "model": "heuristic-v1", "usage": {}}
            method = "heuristic"
            model = "heuristic-v1"
        except (ValidationError, ValueError, KeyError) as exc:
            envelope = ExtractionEnvelope(signals=self._heuristic(document))
            metadata = {
                "provider": "local-fallback",
                "model": "heuristic-v1",
                "usage": {},
                "error": str(exc),
            }
            method = "heuristic-fallback"
            model = "heuristic-v1"

        source_entity = self.ledger.entity(
            "RawSnapshotReference", document.prov_uri, uri=document.prov_uri
        )
        safe_model = re.sub(r"[^a-zA-Z0-9_.-]", "-", model)
        model_agent = self.ledger.agent(
            f"urn:mtr:agent:model:{metadata.get('provider')}:{safe_model}",
            "software",
            {"provider": metadata.get("provider"), "model": model},
        )
        activity = self.ledger.activity(
            "SignalExtraction",
            {
                "method": method,
                "model": model,
                "promptSha256": hashlib.sha256(SYSTEM_PROMPT.encode()).hexdigest(),
                "inputSha256": input_hash,
                "usage": metadata.get("usage", {}),
                "researchOnly": True,
            },
        )
        self.ledger.used(activity, source_entity)
        self.ledger.associated(activity, model_agent)
        results: list[SignalRecord] = []
        for item in envelope.signals[:10]:
            signal = SignalRecord(
                document_id=document.id,
                title=item.title[:240],
                summary=item.summary[:1200],
                event_type=item.event_type[:100],
                mega_trend=item.mega_trend[:120],
                macro_trend=item.macro_trend[:120],
                micro_trend=item.micro_trend[:120],
                local_trend=item.local_trend[:160],
                organisations=item.organisations[:20],
                sectors=item.sectors[:20],
                tags=item.tags[:30],
                latitude=item.latitude,
                longitude=item.longitude,
                occurred_at=document.published_at,
                direction=-1 if item.direction < 0 else 1 if item.direction > 0 else 0,
                strength=item.strength,
                novelty=item.novelty,
                confidence=item.confidence,
                locality=item.locality,
                source_quote=item.source_quote[:280],
                extraction_method=method,
                model=model,
            )
            entity = self.ledger.entity(
                "TrendSignal",
                signal.model_dump(mode="json"),
                {
                    "signalId": signal.id,
                    "eventType": signal.event_type,
                    "confidence": signal.confidence,
                    "locality": signal.locality,
                },
            )
            self.ledger.generated(entity, activity)
            self.ledger.derived(entity, source_entity)
            self.ledger.attributed(entity, model_agent)
            signal.prov_uri = str(entity)
            results.append(signal)
        self.ledger.save()
        return results

    @staticmethod
    def _heuristic(document: DocumentRecord) -> list[ExtractedSignal]:
        text = re.sub(r"\s+", " ", document.text).strip()
        if len(text) < 80:
            return []
        tags = [str(value) for value in document.metadata.get("tags", [])]
        title = document.title[:180]
        lowered = f"{title} {text[:1200]}".lower()
        event_type = "regional-development"
        if any(term in lowered for term in ("funding", "grant", "investment", "million", "förder")):
            event_type = "investment"
        elif any(term in lowered for term in ("hiring", "jobs", "stellen", "workforce")):
            event_type = "workforce"
        elif any(term in lowered for term in ("research", "study", "patent", "university", "forschung")):
            event_type = "research"
        elif any(term in lowered for term in ("regulation", "directive", "gesetz", "verordnung")):
            event_type = "regulation"
        return [
            ExtractedSignal(
                title=title,
                summary=text[:700],
                event_type=event_type,
                macro_trend="Regional innovation and structural change",
                micro_trend=event_type,
                local_trend=title,
                tags=tags or [event_type],
                strength=0.45,
                novelty=0.40,
                confidence=0.35,
                locality=0.70 if document.region.lower() == "mittelhessen" else 0.40,
                source_quote=text[:240],
            )
        ]
