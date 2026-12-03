import json

from revforecast import config, pipeline, slides


def test_slides_render(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(config, "POWERBI_DIR", tmp_path / "powerbi")
    monkeypatch.setattr(config, "SITE_DATA_DIR", tmp_path / "site")
    pipeline.main(["--demo"])
    paths = slides.main(tmp_path / "dashboard.json", tmp_path / "linkedin")
    assert len(paths) == 11
    assert (tmp_path / "linkedin" / "carousel.pdf").stat().st_size > 10_000
    assert json.loads((tmp_path / "dashboard.json").read_text())["meta"]["demo"] is True
