from pathlib import Path

import pytest

from trend_radar.collection import CollectionDenied, ResearchCollector, ResearchPolicy
from trend_radar.provenance import ProvLedger


@pytest.mark.asyncio
async def test_html_disabled_before_network(tmp_path: Path):
    collector = ResearchCollector(
        ResearchPolicy(html_scraping_enabled=False),
        "research@example.org",
        ProvLedger(tmp_path / "p.trig"),
    )
    with pytest.raises(CollectionDenied, match="HTML collection is disabled"):
        await collector.collect(
            "source.test",
            {"source_type": "html", "url": "https://example.com", "terms_note": "test"},
        )
