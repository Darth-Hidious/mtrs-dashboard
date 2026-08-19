from __future__ import annotations

from datetime import datetime, timedelta, timezone
import random

from .models import DocumentRecord, SignalRecord
from .provenance import ProvLedger
from .storage import Store

TRENDS = [
    ("AI & automation", "Industrial AI", "AI-assisted production", "AI adoption by Mittelhessen manufacturers"),
    ("Demographic change", "Skilled-labour shortage", "Workforce automation", "Automation in regional SMEs"),
    ("Energy transition", "Distributed energy", "Industrial storage", "Battery and heat-storage projects"),
    ("Health transformation", "Decentralised diagnostics", "Point-of-care", "Regional diagnostic and care networks"),
    ("Resilient industry", "Supply-chain sovereignty", "Advanced materials", "Regional materials cluster"),
    ("Digital sovereignty", "Secure infrastructure", "Sovereign cloud", "Regional regulated cloud adoption"),
]
ORGANISATIONS = [
    "Synthetic University Gießen",
    "Synthetic University Marburg",
    "Synthetic Automation GmbH",
    "Synthetic Diagnostics AG",
    "Synthetic Energy Cooperative",
    "Synthetic Materials Lab",
    "Synthetic Logistics GmbH",
    "Synthetic Public Hospital",
    "Synthetic Chamber of Commerce",
    "Synthetic Cloud Systems",
    "Synthetic Robotics Mittelhessen",
    "Synthetic Precision Tools KG",
    "Synthetic Bioanalytics GmbH",
    "Synthetic District Agency",
    "Synthetic Mobility Lab",
    "Synthetic Applied Research Centre",
]


def seed(store: Store, ledger: ProvLedger, count: int = 72) -> None:
    if store.list_signals(limit=1):
        return
    rng = random.Random(27)
    source_agent = ledger.agent("urn:mtr:agent:demo-generator", "software", {"synthetic": True})
    for index in range(count):
        mega, macro, micro, local = TRENDS[index % len(TRENDS)]
        created = datetime.now(timezone.utc) - timedelta(days=rng.randint(0, 320))
        organisation = ORGANISATIONS[index % len(ORGANISATIONS)]
        secondary = ORGANISATIONS[(index * 5 + 3) % len(ORGANISATIONS)]
        document = DocumentRecord(
            source_plugin="source.synthetic-demo",
            source_url=f"urn:mtr:synthetic:{index}",
            title=f"Synthetic regional signal {index + 1}: {local}",
            text=(
                f"Synthetic demonstration record linking {organisation} and {secondary} to {local}. "
                "It exists only to exercise the dashboard and is not a claim about a real organisation."
            ),
            collected_at=created,
            region="Mittelhessen",
            licence_note="Synthetic demonstration data",
            metadata={"synthetic": True},
        )
        document_entity = ledger.entity(
            "SyntheticDocument",
            document.model_dump(mode="json"),
            {"synthetic": True, "documentId": document.id},
        )
        document.prov_uri = str(document_entity)
        ledger.attributed(document_entity, source_agent)
        store.put_document(document)
        signal = SignalRecord(
            document_id=document.id,
            title=document.title.replace("Synthetic regional signal", "Signal"),
            summary=document.text,
            event_type=micro.lower().replace(" ", "-"),
            mega_trend=mega,
            macro_trend=macro,
            micro_trend=micro,
            local_trend=local,
            organisations=[organisation, secondary] if index % 4 == 0 else [organisation],
            sectors=[macro],
            tags=[mega, micro, "synthetic"],
            latitude=50.58 + rng.uniform(-0.38, 0.38),
            longitude=8.68 + rng.uniform(-0.50, 0.50),
            direction=rng.choice([-1, 0, 1]),
            strength=rng.uniform(0.35, 0.92),
            novelty=rng.uniform(0.25, 0.95),
            confidence=rng.uniform(0.45, 0.91),
            locality=rng.uniform(0.55, 0.98),
            source_quote="Synthetic demonstration quotation; not a claim about a real organisation.",
            extraction_method="synthetic-demo",
            model="none",
            created_at=created,
        )
        signal_entity = ledger.entity(
            "SyntheticTrendSignal",
            signal.model_dump(mode="json"),
            {"synthetic": True, "signalId": signal.id},
        )
        ledger.derived(signal_entity, document_entity)
        ledger.attributed(signal_entity, source_agent)
        signal.prov_uri = str(signal_entity)
        store.put_signal(signal)
    ledger.save()
