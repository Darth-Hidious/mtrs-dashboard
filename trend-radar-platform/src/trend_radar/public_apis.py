from __future__ import annotations

import re

import httpx

from .provenance import ProvLedger

README_URL = "https://raw.githubusercontent.com/public-apis/public-apis/master/README.md"
ROW = re.compile(r"^\|\s*\[([^\]]+)\]\(([^)]+)\)\s*\|\s*(.*?)\s*\|\s*([^|]*)\|\s*([^|]*)\|\s*([^|]*)\|")


async def refresh_public_api_catalog(ledger: ProvLedger) -> list[dict]:
    headers = {"User-Agent": "MittelhessenTrendRadar/0.3 research-catalog"}
    async with httpx.AsyncClient(headers=headers, timeout=30, follow_redirects=True) as client:
        response = await client.get(README_URL)
        response.raise_for_status()
    category = "Uncategorised"
    entries: list[dict] = []
    for line in response.text.splitlines():
        if line.startswith("### "):
            category = line[4:].strip()
            continue
        match = ROW.match(line)
        if not match:
            continue
        name, link, description, auth, https, cors = [value.strip() for value in match.groups()]
        entries.append(
            {
                "category": category,
                "name": name,
                "url": link,
                "description": description,
                "auth": auth.strip("` "),
                "https": https,
                "cors": cors,
                "catalogue_only": True,
                "notice": (
                    "Catalogue entry only; verify the API's current terms, licence and documentation "
                    "before enabling it."
                ),
            }
        )
    activity = ledger.activity(
        "ApiCatalogueImport", {"catalogue": "public-apis/public-apis", "count": len(entries)}
    )
    source = ledger.entity("PrimarySource", README_URL, {"url": README_URL}, uri=README_URL)
    entity = ledger.entity(
        "ApiCatalogue", entries, {"entryCount": len(entries), "catalogueOnly": True}
    )
    ledger.used(activity, source)
    ledger.generated(entity, activity)
    ledger.derived(entity, source)
    ledger.save()
    return entries
