from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from .clustering_service import ClusterService
from .collection import ResearchCollector, ResearchPolicy
from .deepseek_bridge import DeepSeekHarnessBridge
from .demo_data import seed
from .extraction import SignalExtractor
from .layers import EffectiveProfile, LayerStack
from .openrouter import EphemeralCredentialVault, OpenRouterClient
from .plugins import PluginRegistry
from .provenance import ProvLedger
from .settings import Settings
from .storage import Store


@dataclass
class Runtime:
    settings: Settings
    profile: EffectiveProfile
    registry: PluginRegistry
    store: Store
    ledger: ProvLedger
    vault: EphemeralCredentialVault
    llm: OpenRouterClient
    extractor: SignalExtractor
    collector: ResearchCollector
    clusters: ClusterService
    harness: DeepSeekHarnessBridge


def build_runtime(settings: Settings | None = None) -> Runtime:
    settings = settings or Settings()
    profile = LayerStack(settings.profile).load()
    project_root = Path(__file__).resolve().parents[2]
    builtin_plugins = project_root / "plugins"
    users_root = settings.data_dir / "users"
    users_root.mkdir(parents=True, exist_ok=True)
    roots = [builtin_plugins, users_root]
    if settings.plugin_path:
        roots.extend(Path(value) for value in settings.plugin_path.split(os.pathsep) if value)
    registry = PluginRegistry(roots, profile.config)
    registry.discover()
    store = Store(settings.database_path)
    ledger = ProvLedger(settings.provenance_path)
    vault = EphemeralCredentialVault()
    environment_key = os.getenv("OPENROUTER_API_KEY", "").strip()
    if environment_key:
        vault.configure(
            environment_key,
            os.getenv("OPENROUTER_MODEL", settings.openrouter_model),
            os.getenv("OPENROUTER_BASE_URL", settings.openrouter_base_url),
        )
    llm = OpenRouterClient(vault)
    extractor = SignalExtractor(llm, ledger)
    policy = ResearchPolicy.from_config(profile.config.get("collection_policy", {}))
    collector = ResearchCollector(policy, settings.contact_email, ledger)
    clusters = ClusterService(ledger)
    harness_config = registry.get("agent.deepseek-harness").effective_config
    harness = DeepSeekHarnessBridge(vault, ledger, harness_config)
    if profile.config.get("settings", {}).get("seed_demo_data", False):
        seed(store, ledger)
        if store.latest_cluster("organisations") is None:
            result = clusters.run(store.list_signals(), k=5, lens="combined", mode="organisations")
            store.put_cluster(result)
    return Runtime(
        settings=settings,
        profile=profile,
        registry=registry,
        store=store,
        ledger=ledger,
        vault=vault,
        llm=llm,
        extractor=extractor,
        collector=collector,
        clusters=clusters,
        harness=harness,
    )
