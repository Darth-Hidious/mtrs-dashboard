# Validation

Validated on 19 August 2026:

- Python bytecode compilation for all backend modules.
- JavaScript syntax checks for the plugin shell and built-in view module.
- Seven automated tests covering layer merge semantics, user/view plugin discovery, PROV-O
  relations, HTML-policy fail-closed behaviour, JAX clustering/UQ, Hawkes stability and the
  launchable FastAPI dashboard.
- End-to-end local launch through Uvicorn.
- `GET /api/health` returned 200 with 72 synthetic signals.
- Eight plugin-defined screens loaded from `/api/views`.
- The initial organisation graph contained 16 nodes.

The live OpenRouter call and DeepSeek Harness subprocess require the user's own credentials
and a compatible Node.js runtime, so they are integration paths rather than CI network tests.
