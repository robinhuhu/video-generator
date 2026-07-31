import importlib
import time
import base64
from io import BytesIO

import pytest


@pytest.fixture()
def client_with_isolated_storage(tmp_path, monkeypatch):
    app_module = importlib.import_module("app")
    helpers_module = importlib.import_module("routes.helpers")
    from services.project_manager import ProjectManager
    from services.template_engine import TemplateEngine

    new_pm = ProjectManager(str(tmp_path / "projects"))
    new_te = TemplateEngine(str(tmp_path / "template_presets"))
    monkeypatch.setattr(helpers_module, "pm", new_pm)
    monkeypatch.setattr(helpers_module, "template_engine", new_te)
    monkeypatch.setattr(app_module, "pm", new_pm)
    monkeypatch.setattr(app_module, "template_engine", new_te)
    for mod_name in [
        "routes.projects", "routes.scenes", "routes.generation", "routes.timeline",
        "routes.templates", "routes.utils", "routes.story_video", "routes.story_images", "routes.story_image_editor", "routes.story_render", "routes.story_audio", "routes.story_publish",
    ]:
        module = importlib.import_module(mod_name)
        monkeypatch.setattr(module, "pm", new_pm)
        monkeypatch.setattr(module, "template_engine", new_te)
    app_module.app.config["TESTING"] = True
    return app_module.app.test_client()


def _project_id(client):
    response = client.post("/api/projects", json={"name": "故事视频"})
    assert response.status_code == 200
    return response.get_json()["id"]


def test_story_video_meta_exposes_phase_zero_contract(client_with_isolated_storage):
    response = client_with_isolated_storage.get("/api/story-video/meta")
    assert response.status_code == 200
    data = response.get_json()
    assert any(item["id"] == "handdrawn_diary" for item in data["styles"])
    assert data["capabilities"]["storyboard_generation"] is True
    assert data["capabilities"]["image_generation"] is True
    assert data["capabilities"]["uploaded_voiceover"] is True
    providers = client_with_isolated_storage.get("/api/story-video/image-providers").get_json()["providers"]
    assert any(item["id"] == "openai_images" and item["requires_api_key"] for item in providers)


def test_project_story_video_defaults_and_partial_update(client_with_isolated_storage):
    client = client_with_isolated_storage
    project_id = _project_id(client)
    initial = client.get(f"/api/projects/{project_id}/story-video")
    assert initial.status_code == 200
    assert initial.get_json()["story_video"]["source"]["ratio"] == "9:16"

    update = client.put(
        f"/api/projects/{project_id}/story-video",
        json={
            "source": {"title": "夏天的故事", "copy": "第一句。第二句。", "target_duration_sec": 45},
            "visual": {"style_preset_id": "warm_picture_book"},
        },
    )
    assert update.status_code == 200
    story_video = update.get_json()["story_video"]
    assert story_video["source"]["title"] == "夏天的故事"
    assert story_video["source"]["ratio"] == "9:16"
    assert story_video["visual"]["style_preset_id"] == "warm_picture_book"
    assert update.get_json()["history"]["undo_count"] == 1


def test_story_video_rejects_invalid_style(client_with_isolated_storage):
    client = client_with_isolated_storage
    project_id = _project_id(client)
    response = client.put(
        f"/api/projects/{project_id}/story-video",
        json={"visual": {"style_preset_id": "not-a-style"}},
    )
    assert response.status_code == 400
    assert "style_preset_id" in response.get_json()["error"]


def test_story_video_config_is_preserved_by_manifest_and_undo(client_with_isolated_storage):
    client = client_with_isolated_storage
    project_id = _project_id(client)
    update = client.put(
        f"/api/projects/{project_id}/story-video",
        json={"source": {"title": "初版标题"}},
    )
    assert update.status_code == 200

    manifest = client.get(f"/api/projects/{project_id}/manifest").get_json()["manifest"]
    assert manifest["story_video"]["source"]["title"] == "初版标题"

    second_update = client.put(
        f"/api/projects/{project_id}/story-video",
        json={"source": {"title": "修改后的标题"}},
    )
    assert second_update.status_code == 200
    undo = client.post(f"/api/projects/{project_id}/history/undo", json={})
    assert undo.status_code == 200
    assert undo.get_json()["project"]["story_video"]["source"]["title"] == "初版标题"


def test_storyboard_plan_apply_and_export(client_with_isolated_storage):
    client = client_with_isolated_storage
    project_id = _project_id(client)
    story_video = {
        "source": {
            "title": "雨天的车站",
            "copy": "雨下了一整夜。清晨，他仍然站在车站。终于，列车进站了！",
            "target_duration_sec": 30,
        },
        "visual": {"style_preset_id": "warm_picture_book"},
    }
    plan_response = client.post(
        f"/api/projects/{project_id}/story-video/storyboard/plan",
        json={"story_video": story_video},
    )
    assert plan_response.status_code == 200
    plan = plan_response.get_json()["storyboard"]
    assert plan["scene_count"] == 3
    assert "温暖绘本" in plan["scenes"][0]["visual_prompt"]

    apply_response = client.post(
        f"/api/projects/{project_id}/story-video/storyboard/apply",
        json={"story_video": story_video, "scenes": plan["scenes"]},
    )
    assert apply_response.status_code == 200
    applied = apply_response.get_json()
    assert applied["scene_count"] == 3
    assert applied["timeline_sync"]["video_clip_count"] == 3
    assert applied["project"]["story_video"]["workflow_stage"] == "storyboard"
    assert applied["project"]["scenes"][0]["story_scene_id"] == plan["scenes"][0]["id"]
    assert applied["project"]["video_title"] == "雨天的车站"
    first_scene = applied["project"]["scenes"][0]
    assert first_scene["script"] == plan["scenes"][0]["narration"]
    assert applied["timeline_sync"]["timeline"]["subtitle_tracks"][0]["items"][0]["text"] == plan["scenes"][0]["caption"]

    exported = client.get(f"/api/projects/{project_id}/story-video/storyboard")
    assert exported.status_code == 200
    data = exported.get_json()
    assert data["scenes"][0]["caption"] == plan["scenes"][0]["caption"]
    assert data["story_video"]["source"]["title"] == "雨天的车站"


def test_storyboard_plan_requires_copy(client_with_isolated_storage):
    client = client_with_isolated_storage
    project_id = _project_id(client)
    response = client.post(f"/api/projects/{project_id}/story-video/storyboard/plan", json={})
    assert response.status_code == 400
    assert "文案" in response.get_json()["error"]


def test_demo_image_job_generates_candidates_and_selection(client_with_isolated_storage):
    client = client_with_isolated_storage
    project_id = _project_id(client)
    story_video = {"source": {"copy": "第一幕。第二幕。", "target_duration_sec": 12}}
    plan = client.post(
        f"/api/projects/{project_id}/story-video/storyboard/plan",
        json={"story_video": story_video},
    ).get_json()["storyboard"]
    apply_response = client.post(
        f"/api/projects/{project_id}/story-video/storyboard/apply",
        json={"story_video": story_video, "scenes": plan["scenes"]},
    )
    assert apply_response.status_code == 200
    scene_id = plan["scenes"][0]["id"]

    job_response = client.post(
        f"/api/projects/{project_id}/story-video/image-jobs",
        json={"provider": "demo_placeholder", "candidate_count": 2},
    )
    assert job_response.status_code == 202
    job_id = job_response.get_json()["job"]["id"]
    job = None
    for _ in range(80):
        job_response = client.get(f"/api/projects/{project_id}/story-video/image-jobs/{job_id}")
        job = job_response.get_json()["job"]
        if job["status"] in {"completed", "completed_with_errors", "failed"}:
            break
        time.sleep(0.03)
    assert job["status"] == "completed", (job.get("error"), job["failed_scenes"])
    project = client.get(f"/api/projects/{project_id}").get_json()
    first_scene = next(scene for scene in project["scenes"] if scene.get("story_scene_id") == scene_id)
    assert len(first_scene["image_candidates"]) == 2
    candidate = first_scene["image_candidates"][0]

    selected = client.post(
        f"/api/projects/{project_id}/story-video/scenes/{scene_id}/image/select",
        json={"candidate_id": candidate["id"]},
    )
    assert selected.status_code == 200
    assert selected.get_json()["scene"]["image"] == candidate["path"]

    uploaded = client.post(
        f"/api/projects/{project_id}/story-video/scenes/{scene_id}/image/upload",
        data={"image": (BytesIO(b"not-a-real-png-but-a-valid-upload-flow"), "manual.png")},
        content_type="multipart/form-data",
    )
    assert uploaded.status_code == 201
    uploaded_scene = uploaded.get_json()["scene"]
    assert uploaded_scene["image_selected_candidate"].startswith("upload_")
    assert uploaded_scene["image"].endswith("manual.png")
    assert client.get(f"/api/projects/{project_id}").get_json()["story_video"]["workflow_stage"] == "image_review"


def test_image_transform_is_non_destructive_and_syncs_to_timeline(client_with_isolated_storage):
    client = client_with_isolated_storage
    project_id = _project_id(client)
    story_video = {"source": {"copy": "只有一幕。", "target_duration_sec": 6}}
    plan = client.post(
        f"/api/projects/{project_id}/story-video/storyboard/plan",
        json={"story_video": story_video},
    ).get_json()["storyboard"]
    client.post(
        f"/api/projects/{project_id}/story-video/storyboard/apply",
        json={"story_video": story_video, "scenes": plan["scenes"]},
    )
    scene_id = plan["scenes"][0]["id"]
    update = client.put(
        f"/api/projects/{project_id}/story-video/scenes/{scene_id}/image-transform",
        json={"image_transform": {"scale": 1.45, "position_x": -28, "brightness": 0.12, "saturation": 1.2}},
    )
    assert update.status_code == 200
    transform = update.get_json()["image_transform"]
    assert transform["scale"] == 1.45
    assert transform["position_x"] == -28.0
    assert transform["focus_x"] == 50.0
    assert update.get_json()["timeline_sync"]["timeline"]["video_tracks"][0]["clips"][0]["image_transform"]["brightness"] == 0.12

    render_plan = client.get(f"/api/projects/{project_id}/timeline/render-plan")
    assert render_plan.status_code == 200
    rendered_scene = render_plan.get_json()["scenes"][0]
    assert rendered_scene["story_scene_id"] == scene_id
    assert rendered_scene["image_transform"] == transform

    read = client.get(f"/api/projects/{project_id}/story-video/scenes/{scene_id}/image-transform")
    assert read.status_code == 200
    assert read.get_json()["image_transform"] == transform


def test_story_render_submits_preview_to_isolated_output(client_with_isolated_storage, monkeypatch):
    client = client_with_isolated_storage
    project_id = _project_id(client)
    story_video = {"source": {"copy": "一张图。", "target_duration_sec": 5}}
    plan = client.post(
        f"/api/projects/{project_id}/story-video/storyboard/plan",
        json={"story_video": story_video},
    ).get_json()["storyboard"]
    client.post(
        f"/api/projects/{project_id}/story-video/storyboard/apply",
        json={"story_video": story_video, "scenes": plan["scenes"]},
    )
    scene_id = plan["scenes"][0]["id"]
    client.post(
        f"/api/projects/{project_id}/story-video/scenes/{scene_id}/image/upload",
        data={"image": (BytesIO(b"render-input"), "render.png")},
        content_type="multipart/form-data",
    )

    render_module = importlib.import_module("routes.story_render")
    captured = {}

    def fake_generate(target_project_id, req=None):
        from flask import jsonify
        captured["project_id"] = target_project_id
        captured["options"] = req
        return jsonify({"status": "queued"})

    monkeypatch.setattr(render_module, "generate_video", fake_generate)
    response = client.post(
        f"/api/projects/{project_id}/story-video/render",
        json={"mode": "preview", "include_voiceover": False, "include_captions": False},
    )
    assert response.status_code == 202
    assert captured["project_id"] == project_id
    assert captured["options"]["output_variant"] == "story_preview"
    assert captured["options"]["render_profile"] == "draft"
    assert captured["options"]["rerender_scope"] == "visual_only"


def test_uploaded_voiceover_requests_timed_captions(client_with_isolated_storage, monkeypatch):
    client = client_with_isolated_storage
    project_id = _project_id(client)
    story_video = {"source": {"copy": "字幕比旁白短。", "target_duration_sec": 6}}
    plan = client.post(f"/api/projects/{project_id}/story-video/storyboard/plan", json={"story_video": story_video}).get_json()["storyboard"]
    client.post(f"/api/projects/{project_id}/story-video/storyboard/apply", json={"story_video": story_video, "scenes": plan["scenes"]})
    scene_id = plan["scenes"][0]["id"]
    client.post(
        f"/api/projects/{project_id}/story-video/scenes/{scene_id}/image/upload",
        data={"image": (BytesIO(b"render-input"), "render.png")}, content_type="multipart/form-data",
    )
    audio_module = importlib.import_module("routes.story_audio")
    monkeypatch.setattr(audio_module, "get_duration", lambda path: 6.0)
    uploaded = client.post(
        f"/api/projects/{project_id}/story-video/audio/voiceover",
        data={"voiceover": (BytesIO(b"voice-data"), "narration.mp3")}, content_type="multipart/form-data",
    )
    assert uploaded.status_code == 200
    settings = client.put(
        f"/api/projects/{project_id}/story-video/audio",
        json={
            "voiceover_trim_start_sec": 0.5, "voiceover_trim_end_sec": 4.5,
            "voiceover_offset_sec": 0.2, "voiceover_volume": 1.15,
            "voiceover_fade_in_sec": 0.3, "voiceover_fade_out_sec": 0.4,
        },
    )
    assert settings.status_code == 200
    assert settings.get_json()["audio"]["voiceover_trim_end_sec"] == 4.5
    stream = client.get(f"/api/projects/{project_id}/story-video/audio/voiceover/stream")
    assert stream.status_code == 200
    assert stream.data == b"voice-data"

    render_module = importlib.import_module("routes.story_render")
    captured = {}
    monkeypatch.setattr(render_module, "generate_video", lambda pid, req=None: _capture_queued_response(captured, pid, req))
    response = client.post(
        f"/api/projects/{project_id}/story-video/render",
        json={"mode": "final", "include_voiceover": True, "include_captions": True},
    )
    assert response.status_code == 202
    assert captured["options"]["rerender_scope"] == "subtitles_only"
    assert captured["options"]["include_uploaded_voiceover"] is True
    assert client.get(f"/api/projects/{project_id}").get_json()["story_video"]["workflow_stage"] == "render_final"


def _capture_queued_response(captured, project_id, options):
    from flask import jsonify
    captured["project_id"] = project_id
    captured["options"] = options
    return jsonify({"status": "queued"})


def test_publish_package_inspection_and_build_route(client_with_isolated_storage, monkeypatch):
    client = client_with_isolated_storage
    project_id = _project_id(client)
    inspected = client.get(f"/api/projects/{project_id}/story-video/publish-package")
    assert inspected.status_code == 200
    assert inspected.get_json()["publish"]["ready"] is False

    publish_module = importlib.import_module("routes.story_publish")
    monkeypatch.setattr(
        publish_module,
        "build_story_publish_package",
        lambda project, final_path, output_dir: {"ready": True, "duration_sec": 12.3, "files": []},
    )
    built = client.post(f"/api/projects/{project_id}/story-video/publish-package", json={})
    assert built.status_code == 200
    assert built.get_json()["publish"]["ready"] is True
    assert built.get_json()["download_url"].endswith("/publish-package/download")


def test_openai_image_provider_compiles_project_visual_settings(client_with_isolated_storage, monkeypatch):
    client = client_with_isolated_storage
    project_id = _project_id(client)
    story_video = {
        "source": {"copy": "小雨走进车站。", "target_duration_sec": 6},
        "visual": {
            "style_preset_id": "warm_picture_book",
            "custom_style_prompt": "雨后蓝绿色",
            "negative_prompt": "畸形手",
            "character_profiles": [{"name": "小雨", "description": "短发，黄色雨衣"}],
        },
    }
    plan = client.post(f"/api/projects/{project_id}/story-video/storyboard/plan", json={"story_video": story_video}).get_json()["storyboard"]
    client.post(f"/api/projects/{project_id}/story-video/storyboard/apply", json={"story_video": story_video, "scenes": plan["scenes"]})

    image_module = importlib.import_module("services.image_generation")
    captured = {}

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {"data": [{"b64_json": base64.b64encode(b"fake-image").decode("ascii")}]}

    def fake_post(url, json=None, headers=None, timeout=None):
        captured.update({"url": url, "payload": json, "headers": headers})
        return FakeResponse()

    monkeypatch.setattr(image_module.requests, "post", fake_post)
    response = client.post(
        f"/api/projects/{project_id}/story-video/image-jobs",
        json={"provider": "openai_images", "candidate_count": 1, "provider_config": {"api_key": "test-key", "model": "gpt-image-2"}},
    )
    assert response.status_code == 202
    job_id = response.get_json()["job"]["id"]
    for _ in range(80):
        job = client.get(f"/api/projects/{project_id}/story-video/image-jobs/{job_id}").get_json()["job"]
        if job["status"] in {"completed", "completed_with_errors", "failed"}:
            break
        time.sleep(0.03)
    assert job["status"] == "completed", job
    assert captured["url"] == "https://api.openai.com/v1/images/generations"
    assert captured["payload"]["model"] == "gpt-image-2"
    assert "picture-book" in captured["payload"]["prompt"]
    assert "小雨: 短发，黄色雨衣" in captured["payload"]["prompt"]
    assert captured["headers"]["Authorization"] == "Bearer test-key"
