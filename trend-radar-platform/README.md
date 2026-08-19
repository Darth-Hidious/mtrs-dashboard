# Mittelhessen Trend Radar — plugin-first platform

A source implementation for regional weak-signal collection, local organisation/evidence clustering, probabilistic trend dynamics and auditable provenance.

## Research-use collection boundary

> **DATA COLLECTION IS FOR RESEARCH PURPOSES ONLY.** Prefer documented APIs, open-data portals and RSS. HTML collection is disabled by default and, when explicitly enabled, obeys `robots.txt`, source terms, domain allowlists and rate limits. The platform does not bypass logins, paywalls, CAPTCHAs, access controls or anti-bot systems.

A listing in `public-apis/public-apis` is discovery metadata, **not permission to call or scrape that service**. Each enabled connector must carry its own terms/licence note.

## Architecture

Everything is a plugin:

- `source` — API, RSS, approved HTML or file-drop ingestion;
- `transform` — OpenRouter structured extraction or a local fallback;
- `model` — JAX local clustering and dynamic marked Hawkes inference;
- `agent` — optional DeepSeek Harness bridge;
- `view` — every dashboard screen, loaded by the UI shell.

Profiles are ordered layers: base → research policy → tenant → user → runtime overlay. Later layers win. Mappings merge recursively; lists/scalars replace; `{"$delete": true}` removes a key.

## Implemented in the downloadable source package

- OpenRouter BYO key held only in an ephemeral in-memory vault;
- optional `@deepseek-ai/dsh@0.1.0-rc.7` headless sidecar configured through its `llm-pi-ai` route;
- public-apis catalogue importer;
- policy-gated API/RSS/HTML collector with SSRF protection, robots checks, rate limits and content limits;
- JAX multi-layer kNN spectral clustering with semantic, geographic, temporal, ontology and evidence-reliability lenses;
- soft membership entropy and perturbation-based co-cluster stability;
- stability-constrained marked Hawkes log likelihood;
- SymPy definitions for affinity, normalized Laplacian and Hawkes compensator;
- PROV-O ledger exported as JSON-LD, Turtle or TriG;
- plugin screens for Executive Radar, Local Cluster Map, Ontology, Sources, Provenance, LLM/Agents, Model Lab and Plugin Manager;
- ordinary-user installation of declarative source plugins and sandboxed HTML view plugins.

The complete tested source archive is supplied alongside this branch in the ChatGPT deliverable. This directory records the core architecture and implementation seams for continued GitHub development.
