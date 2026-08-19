# Mittelhessen Trend Radar — plugin-first source platform

A launchable research platform for discovering **regional weak signals**, structuring them into
mega → macro → micro → local trend paths, clustering organisations and evidence locally, and
preserving a machine-readable provenance trail.

## Research-use collection boundary

> **SCRAPING / DATA COLLECTION IS FOR RESEARCH PURPOSES ONLY.** Prefer documented APIs,
> open-data portals and RSS feeds. HTML collection is disabled by default and, when explicitly
> enabled, must obey `robots.txt`, source terms, per-domain rate limits and an allowlist. The
> platform does not log in as another person, bypass paywalls, CAPTCHAs or access controls,
> evade anti-bot measures, or collect private areas.

The source catalogue can import candidates from `public-apis/public-apis`, but a catalogue
entry is **not permission to call or scrape it**. Every enabled connector carries its own
terms/licence note and collection policy.

## Implemented

- **Five plugin kinds:** source, transform, model, agent and view.
- **Layered profiles:** base → research policy → tenant → user → runtime overlay, with
  deterministic last-layer-wins merging.
- **User plugins:** ordinary users can install declarative API/RSS sources and declarative
  screens; untrusted custom HTML screens run in sandboxed iframes. Executable Python plugins
  are trusted-local/admin only because they are arbitrary code.
- **Every screen is a plugin:** Executive Radar, Local Cluster Map, Ontology, Sources,
  Evidence & PROV-O, LLM & Agents, Model Lab and Plugin Manager.
- **OpenRouter BYO model:** API keys are stored only in a process-memory vault and disappear
  on restart.
- **DeepSeek Harness bridge:** optional pinned `dsh` headless runner using OpenRouter via the
  Harness `llm-pi-ai` seam. The dashboard remains usable without Node.js.
- **JAX local clustering:** organisation- or signal-level nodes; semantic, geographic,
  temporal, ontology and provenance-reliability lenses; normalized spectral embedding; JAX
  k-means; soft memberships and perturbation-based stability.
- **Dynamic marked Hawkes model:** JAX likelihood and stability-constrained branching matrix.
- **SymPy derivations:** executable symbolic definitions for affinity, normalized Laplacian,
  Hawkes kernel and analytical compensator.
- **PROV-O ledger:** `prov:Entity`, `prov:Activity` and `prov:Agent` linked through
  `prov:used`, `prov:wasGeneratedBy`, `prov:wasDerivedFrom`,
  `prov:wasAssociatedWith`, `prov:wasAttributedTo` and `prov:hadPrimarySource`.

## Run on macOS

```bash
chmod +x RUN_ON_MAC.command
./RUN_ON_MAC.command
```

The launcher creates `.venv`, installs dependencies, starts FastAPI and opens
`http://127.0.0.1:8080`.

Manual launch:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e .
trend-radar serve --reload
```

## Real local source workflow

1. Find a documented local API, RSS feed or open-data endpoint.
2. Verify the source's current terms, licence and collection limits.
3. Copy `config/sources/example-local-source.yaml` and fill in the URL and terms note.
4. Install it as a declarative source plugin in the Plugin Manager or place it under
   `user-plugins/`.
5. Collect snapshots, then use OpenRouter or the local heuristic fallback to extract
   structured signals.
6. Recompute organisation or evidence clusters in JAX.
7. Inspect the full PROV-O lineage before using a result.

## OpenRouter

Open **LLM & Agents**, enter an OpenRouter key and model, and save it to the **ephemeral
vault**. The key is never returned by the API, written to SQLite or included in provenance.
Production deployments should replace this local vault with a proper secret manager.

## DeepSeek Harness

The optional bridge invokes:

```bash
npx --yes @deepseek-ai/dsh@0.1.0-rc.7 --profile headless "<task>"
```

inside a temporary `DSH_HOME`, with telemetry disabled and a generated `llm-pi-ai`
OpenRouter route. Node 22.19+ is required by the pinned Harness release. DeepSeek Harness is
still a developer preview, so the version is deliberately pinned.

## Plugin layout

```text
plugins/<kind>/<plugin-id>/plugin.yaml
user-plugins/<plugin-id>/plugin.yaml
```

Python packages may also publish the entry-point group `mittelhessen_trend.plugins`.
Additional roots can be supplied through `TREND_RADAR_PLUGIN_PATH`.

A view plugin declares one of:

- `renderer: builtin:<name>` for trusted built-ins;
- `renderer: declarative` with a safe screen schema;
- `renderer: iframe` for sandboxed user HTML.

## Mathematical model

For node pair \(i,j\), the combined affinity is

\[
W_{ij}=\exp\left[\beta_s c_{ij}-\beta_g\frac{d_{ij}^2}{2\sigma_g^2}
-\beta_t\frac{|t_i-t_j|}{\sigma_t}+\beta_oJ_{ij}
+\beta_r\log\sqrt{r_ir_j}\right].
\]

After mutual k-nearest-neighbour sparsification,

\[
L_{\mathrm{sym}}=I-D^{-1/2}WD^{-1/2}
\]

is eigendecomposed. JAX k-means runs in the spectral coordinates. Soft memberships provide
assignment entropy; repeated feature perturbations provide label-invariant co-cluster
stability.

The marked exponential Hawkes intensity is

\[
\lambda_k(t)=\mu_k(t)+\sum_{i:t_i<t}m_iA_{k,c_i}\omega_{k,c_i}
 e^{-\omega_{k,c_i}(t-t_i)},
\]

with \(\rho(A)<1\) enforced by spectral-radius normalization.

## Engineering limits

The dense spectral implementation is intended for regional sets of up to a few thousand
nodes. Larger graphs should install an approximate-neighbour model plugin and sparse
eigensolver. The local demo's user header is not authentication; production multi-tenant use
requires SSO/RBAC, per-tenant storage, audit controls and a hardened plugin sandbox.
