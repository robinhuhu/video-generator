import importlib

import pytest

from services.quality_gate import run_preflight_checks
from services.render_profiles import get_render_params, normalize_render_profile
from services.text_sanitizer import collect_text_issues


@pytest.fixture()
def client_with_isolated_storage(tmp_path, monkeypatch):
    app_module = importlib.import_module("app")

    from services.project_manager import ProjectManager
    from services.template_engine import TemplateEngine

    project_root = tmp_path / "projects"
    template_root = tmp_path / "template_presets"

    monkeypatch.setattr(app_module, "pm", ProjectManager(str(project_root)))
    monkeypatch.setattr(app_module, "template_engine", TemplateEngine(str(template_root)))
    app_module.app.config["TESTING"] = True

    return app_module.app.test_client(), app_module


def _create_project(client):
    resp = client.post("/api/projects", json={"name": "quality-test"})
    assert resp.status_code == 200
    return resp.get_json()["id"]


def test_render_profile_defaults():
    assert normalize_render_profile("high") == "high"
    assert normalize_render_profile("unknown") == "publish"
    params = get_render_params("draft")
    assert params["audio_bitrate"] == "128k"


def test_preflight_catches_missing_assets_and_enforced_rules(tmp_path):
    img = tmp_path / "img.png"
    img.write_bytes(b"ok")
    cfg = {
        "subtitle_char_limit": 10,
        "ducking_config": {"enabled": True},
        "bgm_path": "",
    }
    scenes = [
        {"image": "", "script": "正常文本"},
        {"image": str(img), "script": "这是一段很长很长的字幕文本"},
    ]
    result = run_preflight_checks(cfg, scenes)
    assert result["ok"] is False
    assert any(e["field"] == "image" for e in result["errors"])
    assert any(e["field"] == "script" and e.get("code") == "subtitle_overflow" for e in result["errors"])
    assert any(w["field"] == "ducking_config.enabled" for w in result["warnings"])


def test_collect_text_issues_detects_garbled_text():
    payload = {"scenes": [{"script": "鏈鍙鍙鍦鍦", "dialogues": []}]}
    issues = collect_text_issues(payload)
    assert len(issues) >= 1
    assert issues[0]["field"] == "script"


def test_quality_report_endpoint_not_found(client_with_isolated_storage):
    client, _ = client_with_isolated_storage
    project_id = _create_project(client)
    resp = client.get(f"/api/projects/{project_id}/quality-report")
    assert resp.status_code == 404
