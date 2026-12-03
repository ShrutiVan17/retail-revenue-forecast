import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

from revforecast import api, config, pipeline  # noqa: E402


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    out = tmp_path_factory.mktemp("outputs")
    site = tmp_path_factory.mktemp("site")
    mp = pytest.MonkeyPatch()
    mp.setattr(config, "OUTPUT_DIR", out)
    mp.setattr(config, "POWERBI_DIR", out / "powerbi")
    mp.setattr(config, "SITE_DATA_DIR", site)
    pipeline.main(["--demo"])
    api._dashboard.cache_clear()
    api._retriever.cache_clear()
    yield TestClient(api.app)
    mp.undo()


def test_endpoints(client):
    assert client.get("/health").json()["outputs_ready"] is True
    fc = client.get("/forecast").json()
    assert len(fc["weeks"]) == 12
    assert len(client.get("/customers/at-risk?limit=5").json()) == 5
    ans = client.post("/ask", json={"question": "What is the forecast for next quarter?"}).json()
    assert ans["sources"][0] == "forecast"
    assert client.post("/ask", json={"question": "x"}).status_code == 422
