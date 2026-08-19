from pathlib import Path

from trend_radar.plugins import PluginKind, PluginRegistry


def test_views_are_plugins(tmp_path: Path):
    root = Path(__file__).resolve().parents[1] / "plugins"
    registry = PluginRegistry([root], {})
    registry.discover()
    views = registry.view_descriptors()
    assert len(views) >= 8
    assert all(view["renderer"] for view in views)
    assert registry.get("model.jax-local-clusters").manifest.kind is PluginKind.MODEL
