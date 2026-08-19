from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .collection import CollectionDenied
from .plugins import PluginError, PluginKind
from .public_apis import refresh_public_api_catalog
from .runtime import Runtime, build_runtime
from .symbolic import symbolic_model


class LlmConfigRequest(BaseModel):
    api_key: str
    model: str
    base_url: str = "https://openrouter.ai/api/v1"


class CollectRequest(BaseModel):
    plugin_id: str = "source.declarative-research-source"
    source_type: Literal["api", "rss", "html"]
    url: str
    terms_note: str
    region: str = "Mittelhessen"
    max_items: int = Field(default=25, ge=1, le=250)
    tags: list[str] = Field(default_factory=list)
    allowed_domains: list[str] = Field(default_factory=list)
    items_path: str = ""
    title_field: str = "title"
    text_field: str = "description"
    url_field: str = "url"
    extract: bool = True


class ClusterRequest(BaseModel):
    k: int = Field(default=5, ge=2, le=20)
    lens: Literal["combined", "semantic", "geographic", "temporal", "ontology", "reliability"] = "combined"
    mode: Literal["organisations", "signals"] = "organisations"


class AgentRequest(BaseModel):
    task: str = Field(min_length=5, max_length=20_000)


class DeclarativePluginRequest(BaseModel):
    manifest: dict[str, Any]
    html: str | None = None


def create_app(runtime: Runtime | None = None) -> FastAPI:
    rt = runtime or build_runtime()
    app = FastAPI(title="Mittelhessen Trend Radar", version="0.3.0")
    app.state.runtime = rt
    project_root = Path(__file__).resolve().parents[2]
    web_root = project_root / "web"
    app.mount("/web", StaticFiles(directory=web_root), name="web")

    @app.get("/", response_class=HTMLResponse)
    async def index():
        return FileResponse(web_root / "index.html")

    @app.get("/api/health")
    async def health():
        return {
            "ok": True,
            "version": "0.3.0",
            "profile": rt.profile.name,
            "signals": len(rt.store.list_signals()),
            "llm": rt.vault.snapshot(),
            "deepseek_harness_available": rt.harness.available(),
            "deepseek_harness_diagnostic": rt.harness.diagnostic(),
        }

    @app.get("/api/research-policy")
    async def research_policy():
        return rt.profile.config.get("collection_policy", {})

    @app.get("/api/layers")
    async def layers():
        return {
            "profile": rt.profile.name,
            "paths": [str(path) for path in rt.profile.paths],
            "layers": list(rt.profile.layers),
            "effective": rt.profile.config,
        }

    @app.get("/api/plugins")
    async def plugins():
        return rt.registry.snapshot()

    @app.get("/api/views")
    async def views():
        return rt.registry.view_descriptors()

    @app.get("/plugin-assets/{plugin_id}/{asset_path:path}")
    async def plugin_asset(plugin_id: str, asset_path: str):
        try:
            return FileResponse(rt.registry.asset_path(plugin_id, asset_path))
        except Exception as exc:
            raise HTTPException(404, str(exc)) from exc

    @app.post("/api/plugins/install-declarative")
    async def install_plugin(
        request: DeclarativePluginRequest,
        x_user_id: str = Header(default="local"),
    ):
        plugin_id = str(request.manifest.get("id", ""))
        if ".user." not in plugin_id:
            raise HTTPException(400, "User plugin ids must contain '.user.'")
        try:
            manifest = rt.registry.install_declarative(
                rt.settings.user_plugin_dir(x_user_id), request.manifest, request.html
            )
            rt.registry.discover()
            return {"installed": manifest.id, "visible_now": True, "user": x_user_id}
        except Exception as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.get("/api/documents")
    async def documents(limit: int = 200):
        return [item.model_dump(mode="json") for item in rt.store.list_documents(min(limit, 1000))]

    @app.get("/api/signals")
    async def signals(limit: int = 1000):
        return [item.model_dump(mode="json") for item in rt.store.list_signals(min(limit, 3000))]

    @app.get("/api/clusters/latest")
    async def latest_cluster(mode: Literal["organisations", "signals"] = "organisations"):
        item = rt.store.latest_cluster(mode)
        return item.model_dump(mode="json") if item else {
            "nodes": [], "cluster_labels": {}, "diagnostics": {}, "mode": mode
        }

    @app.post("/api/clusters/recompute")
    async def recompute_cluster(request: ClusterRequest):
        signals_data = rt.store.list_signals()
        if len(signals_data) < 2:
            raise HTTPException(400, "At least two signals are required")
        try:
            result = rt.clusters.run(
                signals_data, request.k, request.lens, request.mode
            )
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        rt.store.put_cluster(result)
        return result.model_dump(mode="json")

    @app.post("/api/sources/collect")
    async def collect(request: CollectRequest):
        try:
            collected = await rt.collector.collect(request.plugin_id, request.model_dump())
        except CollectionDenied as exc:
            raise HTTPException(403, str(exc)) from exc
        except Exception as exc:
            raise HTTPException(400, str(exc)) from exc
        extracted_output = []
        for document in collected:
            rt.store.put_document(document)
            if request.extract:
                extracted = await rt.extractor.extract(document)
                for signal in extracted:
                    rt.store.put_signal(signal)
                    extracted_output.append(signal)
        return {
            "documents": [item.model_dump(mode="json") for item in collected],
            "signals": [item.model_dump(mode="json") for item in extracted_output],
            "research_only": True,
        }

    @app.post("/api/sources/run/{plugin_id}")
    async def run_source_plugin(plugin_id: str):
        try:
            plugin = rt.registry.get(plugin_id)
            if plugin.manifest.kind is not PluginKind.SOURCE:
                raise PluginError("Plugin is not a source")
            if plugin.manifest.entrypoint != "declarative":
                raise PluginError("Only declarative source plugins run through this endpoint")
            config = {**plugin.effective_config, "plugin_id": plugin_id, "extract": True}
            request = CollectRequest.model_validate(config)
        except Exception as exc:
            raise HTTPException(400, str(exc)) from exc
        return await collect(request)

    @app.post("/api/catalog/public-apis/refresh")
    async def refresh_catalog():
        entries = await refresh_public_api_catalog(rt.ledger)
        rt.store.put_catalog(entries)
        return {"count": len(entries), "catalogue_only": True}

    @app.get("/api/catalog/public-apis")
    async def catalog(category: str | None = None, limit: int = 300):
        return rt.store.list_catalog(category, min(limit, 1000))

    @app.get("/api/llm")
    async def llm_config():
        return rt.vault.snapshot()

    @app.post("/api/llm")
    async def configure_llm(request: LlmConfigRequest):
        try:
            rt.vault.configure(request.api_key, request.model, request.base_url)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        return {**rt.vault.snapshot(), "secret_persisted": False}

    @app.delete("/api/llm")
    async def clear_llm():
        rt.vault.clear()
        return rt.vault.snapshot()

    @app.get("/api/agents/runs")
    async def agent_runs():
        return [item.model_dump(mode="json") for item in rt.store.list_agent_runs()]

    @app.post("/api/agents/deepseek-harness")
    async def run_agent(request: AgentRequest):
        workspace = rt.settings.data_dir / "agent-workspace"
        rt.harness.prepare_workspace(
            workspace,
            rt.store.list_signals(),
            rt.ledger.serialize("json-ld"),
        )
        run = await rt.harness.run(request.task, workspace)
        rt.store.put_agent_run(run)
        return run.model_dump(mode="json")

    @app.get("/api/model/symbolic")
    async def symbolic():
        return symbolic_model()

    @app.get("/api/provenance/export")
    async def provenance_export(format: str = "json-ld"):
        try:
            body = rt.ledger.serialize(format)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        media = "application/ld+json" if format == "json-ld" else "text/turtle"
        return PlainTextResponse(body, media_type=media)

    @app.get("/api/provenance/neighbourhood")
    async def provenance_neighbourhood(uri: str, depth: int = 3):
        return rt.ledger.neighbourhood(uri, depth)

    return app


app = create_app()
