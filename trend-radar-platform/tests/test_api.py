from pathlib import Path

from fastapi.testclient import TestClient

from trend_radar.api import create_app
from trend_radar.runtime import build_runtime
from trend_radar.settings import Settings


def test_dashboard_api(tmp_path: Path):
    project = Path(__file__).resolve().parents[1]
    settings = Settings(
        profile=project / "config/profiles/demo.yaml",
        data_dir=tmp_path / "data",
    )
    runtime = build_runtime(settings)
    client = TestClient(create_app(runtime))
    assert client.get("/api/health").json()["ok"] is True
    assert len(client.get("/api/views").json()) >= 8
    signals = client.get("/api/signals").json()
    assert len(signals) > 20
    cluster = client.get("/api/clusters/latest?mode=organisations").json()
    assert cluster["mode"] == "organisations"
    assert len(cluster["nodes"]) > 5
    response = client.post(
        "/api/clusters/recompute",
        json={"k": 4, "lens": "ontology", "mode": "signals"},
    )
    assert response.status_code == 200
    assert response.json()["mode"] == "signals"
