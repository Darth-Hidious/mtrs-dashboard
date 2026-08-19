# Architecture

## Ordered composition

```text
base layer
  → research-policy layer
  → tenant layer
  → user layer
  → runtime overlay
       ↓
PluginRegistry
  source | transform | model | agent | view
```

Mappings merge recursively. Lists and scalar values replace. Later layers win. A mapping of
`{"$delete": true}` removes a key. This gives operators, tenants and users independent control
without forking the platform.

## Capability seams

| Seam | Definition | Example providers | Consumers |
|---|---|---|---|
| Source | collect lawful public research artefacts | API, RSS, approved HTML, file drop | ingestion runtime |
| Transform | derive structured signals | OpenRouter, local heuristic | signal store |
| Model | infer relationships and dynamics | JAX spectral, JAX Hawkes | views, alerts, agents |
| Agent | execute bounded agent work | DeepSeek Harness bridge | research workflows |
| View | render one dashboard screen | built-in, declarative, sandboxed HTML | plugin shell |

## Data path

```text
Source plugin
  → policy gate (terms, robots, rate, SSRF, size, allowlist)
  → immutable raw snapshot
  → OpenRouter / local extraction
  → structured signal
  → organisation aggregation or signal features
  → JAX multi-layer graph
  → spectral clusters + uncertainty
  → view plugins
```

Every arrow is represented as a PROV-O activity or derivation relation.

## Agent path

DeepSeek Harness is mounted as an optional sidecar rather than vendored. The bridge creates a
temporary Harness home, writes an OpenRouter `llm-pi-ai` route and default model selection,
disables telemetry, chooses a restrictive permission mode and invokes the pinned headless
profile. This makes the agent provider replaceable and keeps the dashboard operational when
Node.js is absent.

## User-installable views

Trusted built-in screens call named renderers from the bundled JavaScript module. A normal
user can create a declarative screen with an endpoint, presentation type, field mappings and
filters. User HTML is served only through a sandboxed iframe. Untrusted JavaScript is not
imported into the dashboard's origin.
