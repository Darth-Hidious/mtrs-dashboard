from pathlib import Path

from rdflib.namespace import PROV

from trend_radar.provenance import ProvLedger


def test_prov_o_relations(tmp_path: Path):
    ledger = ProvLedger(tmp_path / "p.trig")
    source = ledger.entity("PrimarySource", "https://example.org", uri="https://example.org")
    activity = ledger.activity("CollectionActivity")
    entity = ledger.entity("RawSnapshot", "hello")
    ledger.used(activity, source)
    ledger.generated(entity, activity)
    ledger.primary_source(entity, source)
    assert (entity, PROV.wasGeneratedBy, activity) in ledger.graph
    assert (activity, PROV.used, source) in ledger.graph
    assert (entity, PROV.hadPrimarySource, source) in ledger.graph
