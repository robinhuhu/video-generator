import importlib

import pytest
import os


@pytest.fixture()
def client_with_isolated_storage(tmp_path, monkeypatch):
    app_module = importlib.import_module("app")
    helpers_module = importlib.import_module("routes.helpers")

    from services.project_manager import ProjectManager
    from services.template_engine import TemplateEngine

    project_root = tmp_path / "projects"
    template_root = tmp_path / "template_presets"

    new_pm = ProjectManager(str(project_root))
    new_te = TemplateEngine(str(template_root))

    # Patch helpers (the canonical source) and app (re-export)
    monkeypatch.setattr(helpers_module, "pm", new_pm)
    monkeypatch.setattr(helpers_module, "template_engine", new_te)
    monkeypatch.setattr(app_module, "pm", new_pm)
    monkeypatch.setattr(app_module, "template_engine", new_te)

    # Also patch all route modules that copied pm/template_engine via wildcard import
    for mod_name in [
        "routes.projects",
        "routes.scenes",
        "routes.generation",
        "routes.timeline",
        "routes.templates",
        "routes.utils",
        "routes.story_video",
        "routes.story_images",
        "routes.story_image_editor",
        "routes.story_render",
        "routes.story_audio",
        "routes.story_publish",
    ]:
        mod = importlib.import_module(mod_name)
        monkeypatch.setattr(mod, "pm", new_pm)
        monkeypatch.setattr(mod, "template_engine", new_te)

    app_module.app.config["TESTING"] = True

    return app_module.app.test_client(), app_module


def _create_project(client):
    resp = client.post("/api/projects", json={"name": "phase3-test"})
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["id"]
    return data["id"]


def test_templates_list_and_apply(client_with_isolated_storage):
    client, _ = client_with_isolated_storage

    resp = client.get("/api/templates?type=pacing")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["count"] >= 1

    project_id = _create_project(client)

    apply_resp = client.post(
        f"/api/projects/{project_id}/apply-templates",
        json={
            "template_refs": {
                "pacing": "pacing_balanced_v1",
                "subtitle": "subtitle_cn_karaoke_v1",
            },
            "overrides": {
                "pacing": {"speech_factor": 1.2}
            },
        },
    )
    assert apply_resp.status_code == 200
    apply_data = apply_resp.get_json()
    assert apply_data["ok"] is True
    assert apply_data["template_refs"]["pacing"] == "pacing_balanced_v1"
    assert apply_data["resolved_templates"]["pacing"]["speech_factor"] == 1.2


def test_pacing_preview_and_apply_partial(client_with_isolated_storage):
    client, _ = client_with_isolated_storage
    project_id = _create_project(client)

    scenes = [
        {
            "image": "img1.png",
            "script": "这是第一句。请注意关键结论！",
            "duration": 5,
            "ken_burns": "zoom_in_center",
            "transition": "fade",
            "transition_duration": 0.8,
        },
        {
            "image": "img2.png",
            "dialogues": [
                {"text": "A: 你好"},
                {"text": "B: 你好，我们继续。"},
            ],
            "script": "",
            "duration": 4,
            "ken_burns": "zoom_in_center",
            "transition": "fade",
            "transition_duration": 0.8,
        },
    ]

    put_resp = client.put(f"/api/projects/{project_id}", json={"scenes": scenes})
    assert put_resp.status_code == 200

    preview_resp = client.post(
        f"/api/projects/{project_id}/pacing/preview",
        json={"pacing": {"mode": "balanced", "target_total_duration_sec": 12}},
    )
    assert preview_resp.status_code == 200
    preview_data = preview_resp.get_json()

    recs = preview_data["scene_recommendations"]
    assert len(recs) == 2
    assert preview_data["estimated_total_duration"] == pytest.approx(12.0, abs=0.02)

    apply_resp = client.post(
        f"/api/projects/{project_id}/pacing/apply",
        json={
            "scene_recommendations": recs,
            "apply_indices": [0],
        },
    )
    assert apply_resp.status_code == 200
    apply_data = apply_resp.get_json()

    updated_scenes = apply_data["scenes"]
    assert len(updated_scenes) == 2
    assert updated_scenes[0]["duration"] == recs[0]["recommended_duration"]
    assert updated_scenes[1]["duration"] == 4


def test_pacing_preview_requires_scenes(client_with_isolated_storage):
    client, _ = client_with_isolated_storage
    project_id = _create_project(client)

    resp = client.post(f"/api/projects/{project_id}/pacing/preview", json={})
    assert resp.status_code == 400
    data = resp.get_json()
    assert "scene" in data["error"].lower()


def test_ducking_preview_and_apply(client_with_isolated_storage):
    client, _ = client_with_isolated_storage
    project_id = _create_project(client)

    scenes = [
        {
            "image": "img1.png",
            "script": "这是一段带旁白的内容。",
            "duration": 4.5,
            "transition_duration": 0.8,
        },
        {
            "image": "img2.png",
            "script": "",
            "duration": 3.0,
            "transition_duration": 0.8,
        },
    ]
    put_resp = client.put(f"/api/projects/{project_id}", json={"scenes": scenes})
    assert put_resp.status_code == 200

    preview_resp = client.post(
        f"/api/projects/{project_id}/ducking/preview",
        json={"ducking": {"enabled": True, "ducking_db": -10, "attack_ms": 150}},
    )
    assert preview_resp.status_code == 200
    preview_data = preview_resp.get_json()
    assert preview_data["ducking_config"]["enabled"] is True
    assert preview_data["ducking_config"]["ducking_db"] == -10.0
    assert preview_data["segment_count"] >= 1

    apply_resp = client.post(
        f"/api/projects/{project_id}/ducking/apply",
        json={"ducking": {"enabled": True, "ducking_db": -14, "release_ms": 320}},
    )
    assert apply_resp.status_code == 200
    apply_data = apply_resp.get_json()
    assert apply_data["ok"] is True
    assert apply_data["ducking_config"]["enabled"] is True
    assert apply_data["ducking_config"]["ducking_db"] == -14.0
    assert apply_data["ducking_config"]["release_ms"] == 320


def test_ducking_validation_error(client_with_isolated_storage):
    client, _ = client_with_isolated_storage
    project_id = _create_project(client)

    resp = client.post(
        f"/api/projects/{project_id}/ducking/apply",
        json={"ducking": {"ducking_db": 5}},
    )
    assert resp.status_code == 400
    data = resp.get_json()
    assert "ducking_db" in data["error"]


def test_project_defaults_include_assets_and_timeline(client_with_isolated_storage):
    client, _ = client_with_isolated_storage
    project_id = _create_project(client)

    resp = client.get(f"/api/projects/{project_id}")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["assets"] == {}
    assert "timeline" in data
    assert len(data["timeline"]["video_tracks"]) >= 1
    assert len(data["timeline"]["audio_tracks"]) >= 1
    assert len(data["timeline"]["subtitle_tracks"]) >= 1


def test_assets_and_timeline_clip_crud(client_with_isolated_storage):
    client, _ = client_with_isolated_storage
    project_id = _create_project(client)

    reg = client.post(
        f"/api/projects/{project_id}/assets",
        json={"type": "image", "path": "/tmp/cover.png", "metadata": {"role": "cover"}},
    )
    assert reg.status_code == 201
    asset = reg.get_json()["asset"]
    assert asset["id"].startswith("asset_")

    assets_resp = client.get(f"/api/projects/{project_id}/assets")
    assert assets_resp.status_code == 200
    assets = assets_resp.get_json()["assets"]
    assert asset["id"] in assets

    clip_create = client.post(
        f"/api/projects/{project_id}/timeline/clips",
        json={
            "track_type": "video",
            "clip": {"asset_id": asset["id"], "start": 0, "duration": 3.5, "source_scene_index": 0},
        },
    )
    assert clip_create.status_code == 201
    clip_create_payload = clip_create.get_json()
    clip = clip_create_payload["clip"]
    assert clip["id"].startswith("clip_")
    assert clip_create_payload["operation"]["action"] == "clip_created"
    assert clip_create_payload["operation"]["clip_id"] == clip["id"]
    assert clip_create_payload["operation"]["source_scene_index"] == 0

    clip_update = client.put(
        f"/api/projects/{project_id}/timeline/clips/{clip['id']}",
        json={"clip": {"duration": 4.2}},
    )
    assert clip_update.status_code == 200
    clip_update_payload = clip_update.get_json()
    assert clip_update_payload["clip"]["duration"] == 4.2
    assert clip_update_payload["operation"]["action"] == "clip_updated"
    assert "duration" in clip_update_payload["operation"]["changed_fields"]
    assert clip_update_payload["operation"]["source_scene_index"] == 0

    clip_delete = client.delete(f"/api/projects/{project_id}/timeline/clips/{clip['id']}")
    assert clip_delete.status_code == 200
    clip_delete_payload = clip_delete.get_json()
    assert clip_delete_payload["operation"]["action"] == "clip_deleted"
    assert clip_delete_payload["operation"]["source_scene_index"] == 0

    asset_delete = client.delete(f"/api/projects/{project_id}/assets/{asset['id']}")
    assert asset_delete.status_code == 200


def test_attach_i2v_candidate_to_timeline(client_with_isolated_storage):
    client, _ = client_with_isolated_storage
    project_id = _create_project(client)

    scenes = [
        {
            "image": "img1.png",
            "script": "test",
            "duration": 4,
            "transition": "fade",
            "transition_duration": 0.6,
            "i2v_selected": "cand_a",
            "i2v_candidates": [
                {
                    "id": "cand_a",
                    "path": "/tmp/cand_a.mp4",
                    "cover": "/tmp/cand_a.jpg",
                    "duration": 4.0,
                    "source": "local_mvp",
                    "motion_preset": "slow_push",
                    "motion_variant": "zoom_in_center",
                    "prompt": "demo",
                }
            ],
        }
    ]
    put_resp = client.put(f"/api/projects/{project_id}", json={"scenes": scenes})
    assert put_resp.status_code == 200

    attach = client.post(f"/api/projects/{project_id}/scenes/0/i2v/attach", json={})
    assert attach.status_code == 201
    attach_data = attach.get_json()
    assert attach_data["ok"] is True
    assert attach_data["asset"]["type"] == "video"
    assert attach_data["clip"]["asset_id"] == attach_data["asset"]["id"]
    assert attach_data["operation"]["action"] == "i2v_attached"
    assert attach_data["operation"]["clip_id"] == attach_data["clip"]["id"]


def test_build_scenes_from_timeline_prefers_video_asset(client_with_isolated_storage):
    client, app_module = client_with_isolated_storage
    project_id = _create_project(client)

    asset_resp = client.post(
        f"/api/projects/{project_id}/assets",
        json={
            "id": "asset_vid_1",
            "type": "video",
            "path": "/tmp/demo.mp4",
            "cover": "/tmp/demo.jpg",
            "duration": 3.3,
        },
    )
    assert asset_resp.status_code == 201

    timeline_resp = client.put(
        f"/api/projects/{project_id}/timeline",
        json={
            "timeline": {
                "video_tracks": [
                    {
                        "id": "v1",
                        "clips": [
                            {
                                "id": "clip_1",
                                "asset_id": "asset_vid_1",
                                "start": 0,
                                "duration": 3.5,
                                "transition_out": {"type": "fade", "duration": 0.5},
                            }
                        ],
                    }
                ],
                "audio_tracks": [{"id": "a1", "kind": "narration", "clips": []}],
                "subtitle_tracks": [{"id": "s1", "kind": "karaoke", "items": []}],
            }
        },
    )
    assert timeline_resp.status_code == 200

    cfg = app_module.pm.get_project(project_id)
    scenes = app_module._build_scenes_from_timeline(cfg, project_id)
    assert len(scenes) == 1
    assert scenes[0]["visual_mode"] == "i2v"
    assert scenes[0]["i2v_selected"].startswith("timeline_")
    assert len(scenes[0]["i2v_candidates"]) == 1
    assert scenes[0]["duration"] == 3.5


def test_apply_timeline_audio_to_scenes_binds_narration_and_bgm(client_with_isolated_storage):
    client, app_module = client_with_isolated_storage
    project_id = _create_project(client)

    client.post(
        f"/api/projects/{project_id}/assets",
        json={"id": "asset_vid", "type": "video", "path": "/tmp/v.mp4", "cover": "/tmp/v.jpg", "duration": 4.0},
    )
    client.post(
        f"/api/projects/{project_id}/assets",
        json={"id": "asset_nar", "type": "audio", "path": "/tmp/narration.mp3", "duration": 3.0},
    )
    client.post(
        f"/api/projects/{project_id}/assets",
        json={"id": "asset_bgm", "type": "audio", "path": "/tmp/bgm.mp3", "duration": 10.0},
    )
    put_resp = client.put(
        f"/api/projects/{project_id}/timeline",
        json={
            "timeline": {
                "video_tracks": [
                    {"id": "v1", "clips": [{"id": "clip_v1", "asset_id": "asset_vid", "start": 0, "duration": 4.0}]}
                ],
                "audio_tracks": [
                    {
                        "id": "a1",
                        "kind": "narration",
                        "clips": [{"id": "clip_a1", "asset_id": "asset_nar", "bind_clip_id": "clip_v1", "start": 0}],
                    },
                    {
                        "id": "a2",
                        "kind": "bgm",
                        "clips": [{"id": "clip_b1", "asset_id": "asset_bgm", "start": 0}],
                    },
                ],
                "subtitle_tracks": [{"id": "s1", "kind": "karaoke", "items": []}],
            }
        },
    )
    assert put_resp.status_code == 200

    cfg = app_module.pm.get_project(project_id)
    scenes = app_module._build_scenes_from_timeline(cfg, project_id)
    scenes, bgm_path = app_module._apply_timeline_audio_to_scenes(cfg, project_id, scenes)

    assert len(scenes) == 1
    assert scenes[0]["audio"] == "/tmp/narration.mp3"
    assert scenes[0]["timeline_audio_bound"] is True
    assert bgm_path == "/tmp/bgm.mp3"


def test_timeline_render_plan_endpoint(client_with_isolated_storage):
    client, _ = client_with_isolated_storage
    project_id = _create_project(client)

    client.post(
        f"/api/projects/{project_id}/assets",
        json={"id": "asset_vid", "type": "video", "path": "/tmp/v.mp4", "cover": "/tmp/v.jpg", "duration": 4.0},
    )
    client.put(
        f"/api/projects/{project_id}/timeline",
        json={
            "timeline": {
                "video_tracks": [{"id": "v1", "clips": [{"id": "clip_v1", "asset_id": "asset_vid", "start": 0, "duration": 4.0}]}],
                "audio_tracks": [{"id": "a1", "kind": "narration", "clips": []}],
                "subtitle_tracks": [{"id": "s1", "kind": "karaoke", "items": []}],
            }
        },
    )

    resp = client.get(f"/api/projects/{project_id}/timeline/render-plan")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["ok"] is True
    assert data["source_mode"] == "timeline"
    assert data["scene_count"] == 1
    assert data["timeline_subtitle_count"] == 0


def test_timeline_subtitle_events_extraction(client_with_isolated_storage):
    client, app_module = client_with_isolated_storage
    project_id = _create_project(client)

    put_resp = client.put(
        f"/api/projects/{project_id}/timeline",
        json={
            "timeline": {
                "video_tracks": [{"id": "v1", "clips": []}],
                "audio_tracks": [{"id": "a1", "kind": "narration", "clips": []}],
                "subtitle_tracks": [
                    {
                        "id": "s1",
                        "kind": "manual",
                        "items": [
                            {"id": "sub1", "start": 1.0, "duration": 2.0, "text": "第一句"},
                            {"id": "sub2", "start": 3.5, "end": 4.0, "caption": "第二句"},
                        ],
                    }
                ],
            }
        },
    )
    assert put_resp.status_code == 200

    cfg = app_module.pm.get_project(project_id)
    events = app_module._timeline_subtitle_events(cfg)
    assert len(events) == 2
    assert events[0]["start_ms"] == 1000
    assert events[0]["end_ms"] == 3000
    assert events[0]["text"] == "第一句"
    assert events[1]["start_ms"] == 3500
    assert events[1]["end_ms"] == 4000


def test_manifest_export_and_import(client_with_isolated_storage):
    client, _ = client_with_isolated_storage
    project_id = _create_project(client)

    put_resp = client.put(
        f"/api/projects/{project_id}/timeline",
        json={
            "timeline": {
                "video_tracks": [{"id": "v1", "clips": [{"id": "c1", "asset_id": "a1", "start": 0, "duration": 3}]}],
                "audio_tracks": [{"id": "a1", "kind": "narration", "clips": []}],
                "subtitle_tracks": [{"id": "s1", "kind": "karaoke", "items": []}],
            }
        },
    )
    assert put_resp.status_code == 200
    client.post(f"/api/projects/{project_id}/assets", json={"id": "a1", "type": "image", "path": "/tmp/img.png"})

    export_resp = client.get(f"/api/projects/{project_id}/manifest")
    assert export_resp.status_code == 200
    manifest = export_resp.get_json()["manifest"]
    assert manifest["schema_version"] == 1
    assert "timeline" in manifest
    assert "assets" in manifest

    import_resp = client.post(
        f"/api/projects/{project_id}/manifest/import",
        json={
            "manifest": {
                "assets": {"a2": {"id": "a2", "type": "image", "path": "/tmp/new.png"}},
                "timeline": {
                    "video_tracks": [{"id": "v1", "clips": [{"id": "c2", "asset_id": "a2", "start": 0, "duration": 2}]}],
                    "audio_tracks": [{"id": "a1", "kind": "narration", "clips": []}],
                    "subtitle_tracks": [{"id": "s1", "kind": "karaoke", "items": []}],
                },
            }
        },
    )
    assert import_resp.status_code == 200
    project = import_resp.get_json()["project"]
    assert "a2" in project["assets"]
    assert project["timeline"]["video_tracks"][0]["clips"][0]["id"] == "c2"


def test_history_snapshot_undo_redo(client_with_isolated_storage):
    client, _ = client_with_isolated_storage
    project_id = _create_project(client)

    put1 = client.put(f"/api/projects/{project_id}", json={"bgm_volume": 0.2})
    assert put1.status_code == 200

    snap = client.post(f"/api/projects/{project_id}/history/snapshot", json={"label": "before-change"})
    assert snap.status_code == 201
    assert snap.get_json()["snapshot"]["label"] == "before-change"

    put2 = client.put(f"/api/projects/{project_id}", json={"bgm_volume": 0.8})
    assert put2.status_code == 200

    undo = client.post(f"/api/projects/{project_id}/history/undo", json={})
    assert undo.status_code == 200
    assert undo.get_json()["project"]["bgm_volume"] == 0.2

    redo = client.post(f"/api/projects/{project_id}/history/redo", json={})
    assert redo.status_code == 200
    assert redo.get_json()["project"]["bgm_volume"] == 0.8


def test_auto_snapshot_on_timeline_edit(client_with_isolated_storage):
    client, _ = client_with_isolated_storage
    project_id = _create_project(client)

    client.post(
        f"/api/projects/{project_id}/assets",
        json={"id": "asset_img", "type": "image", "path": "/tmp/a.png"},
    )

    base_history = client.get(f"/api/projects/{project_id}/history")
    assert base_history.status_code == 200
    undo_before = base_history.get_json()["history"]["undo_count"]

    create_clip = client.post(
        f"/api/projects/{project_id}/timeline/clips",
        json={
            "track_type": "video",
            "clip": {"id": "clip_x", "asset_id": "asset_img", "start": 0, "duration": 2},
        },
    )
    assert create_clip.status_code == 201
    create_payload = create_clip.get_json()
    assert "history" in create_payload
    assert create_payload["history"]["undo_count"] >= 1

    after_history = client.get(f"/api/projects/{project_id}/history")
    assert after_history.status_code == 200
    undo_after = after_history.get_json()["history"]["undo_count"]
    assert undo_after == undo_before + 1

    undo_resp = client.post(f"/api/projects/{project_id}/history/undo", json={})
    assert undo_resp.status_code == 200
    project = undo_resp.get_json()["project"]
    clips = project["timeline"]["video_tracks"][0]["clips"]
    assert all(c.get("id") != "clip_x" for c in clips)


def test_sync_timeline_from_scenes_endpoint(client_with_isolated_storage):
    client, _ = client_with_isolated_storage
    project_id = _create_project(client)

    scenes = [
        {
            "image": "/tmp/a.png",
            "script": "第一段",
            "duration": 3.0,
            "ken_burns": "zoom_in_center",
            "transition": "fade",
            "transition_duration": 0.8,
        },
        {
            "image": "/tmp/b.png",
            "script": "第二段",
            "duration": 4.0,
            "ken_burns": "zoom_in_center",
            "transition": "fade",
            "transition_duration": 0.8,
        },
    ]
    put_resp = client.put(f"/api/projects/{project_id}", json={"scenes": scenes})
    assert put_resp.status_code == 200

    sync_resp = client.post(f"/api/projects/{project_id}/timeline/sync-from-scenes", json={})
    assert sync_resp.status_code == 200
    payload = sync_resp.get_json()
    assert payload["ok"] is True
    assert payload["operation"]["action"] == "timeline_synced_from_scenes"
    assert payload["result"]["scene_count"] == 2
    assert payload["result"]["video_clip_count"] == 2
    assert len(payload["result"]["timeline"]["video_tracks"][0]["clips"]) == 2


def test_batch_import_returns_history_operation_and_timeline_sync(client_with_isolated_storage):
    client, _ = client_with_isolated_storage
    project_id = _create_project(client)

    base_history = client.get(f"/api/projects/{project_id}/history")
    assert base_history.status_code == 200
    undo_before = base_history.get_json()["history"]["undo_count"]

    storyboard = "\n".join(
        [
            "0-3s 图1  第一段脚本",
            "3-6s 图2",
        ]
    )
    resp = client.post(
        f"/api/projects/{project_id}/batch-import",
        json={
            "storyboard": storyboard,
            "image_dirs": [],
        },
    )
    assert resp.status_code == 200
    payload = resp.get_json()

    assert payload["count"] == 2
    assert "issues" in payload
    assert payload["issues_count"] == len(payload["issues"])
    assert "timeline_sync" in payload
    assert payload["timeline_sync"]["scene_count"] == 2

    assert "history" in payload
    assert payload["history"]["undo_count"] >= undo_before + 1

    assert "operation" in payload
    assert payload["operation"]["action"] == "batch_imported"
    assert payload["operation"]["scene_count"] == 2
    assert payload["operation"]["issues_count"] == payload["issues_count"]


def test_import_issues_resolve_and_undo(client_with_isolated_storage):
    client, _ = client_with_isolated_storage
    project_id = _create_project(client)

    storyboard = "\n".join(
        [
            "0-3s 图1  第一段脚本",
            "3-6s 图2",
        ]
    )
    imp = client.post(
        f"/api/projects/{project_id}/batch-import",
        json={
            "storyboard": storyboard,
            "image_dirs": [],
        },
    )
    assert imp.status_code == 200
    payload = imp.get_json()
    assert payload["issues_count"] >= 1
    issue_id = payload["issues"][0]["id"]

    unresolved_before = client.get(f"/api/projects/{project_id}/import-issues?include_resolved=0")
    assert unresolved_before.status_code == 200
    unresolved_count_before = unresolved_before.get_json()["count"]
    assert unresolved_count_before >= 1

    resolve = client.post(
        f"/api/projects/{project_id}/import-issues/resolve",
        json={"issue_id": issue_id, "note": "handled in test"},
    )
    assert resolve.status_code == 200
    resolved_payload = resolve.get_json()
    assert resolved_payload["resolved_count"] == 1
    assert resolved_payload["operation"]["action"] == "import_issues_resolved"
    resolved_issue = next(x for x in resolved_payload["issues"] if x["id"] == issue_id)
    assert resolved_issue["resolved"] is True
    assert resolved_issue["resolved_note"] == "handled in test"

    unresolved_after = client.get(f"/api/projects/{project_id}/import-issues?include_resolved=0")
    assert unresolved_after.status_code == 200
    assert unresolved_after.get_json()["count"] == unresolved_count_before - 1

    undo = client.post(f"/api/projects/{project_id}/history/undo", json={})
    assert undo.status_code == 200
    project_after_undo = undo.get_json()["project"]
    undo_issue = next(x for x in project_after_undo["import_issues"] if x["id"] == issue_id)
    assert undo_issue["resolved"] is False


def test_import_issue_filters_reopen_and_apply_suggestion(client_with_isolated_storage):
    client, _ = client_with_isolated_storage
    project_id = _create_project(client)

    storyboard = "\n".join(
        [
            "0-3s 图1",
            "3-6s 图2  第二段脚本",
        ]
    )
    imp = client.post(
        f"/api/projects/{project_id}/batch-import",
        json={"storyboard": storyboard, "image_dirs": []},
    )
    assert imp.status_code == 200
    payload = imp.get_json()
    assert payload["issues_count"] >= 1

    list_empty = client.get(f"/api/projects/{project_id}/import-issues?code=empty_script&include_resolved=1")
    assert list_empty.status_code == 200
    empty_items = list_empty.get_json()["issues"]
    assert len(empty_items) >= 1
    target = empty_items[0]
    assert target["code"] == "empty_script"

    apply_fix = client.post(
        f"/api/projects/{project_id}/import-issues/apply",
        json={"issue_id": target["id"], "action": "fill_script_template"},
    )
    assert apply_fix.status_code == 200
    fixed_payload = apply_fix.get_json()
    assert fixed_payload["operation"]["action"] == "import_issue_suggestion_applied"
    assert fixed_payload["scene"]["script"]

    reopen = client.post(
        f"/api/projects/{project_id}/import-issues/reopen",
        json={"issue_id": target["id"]},
    )
    assert reopen.status_code == 200
    reopened = next(x for x in reopen.get_json()["issues"] if x["id"] == target["id"])
    assert reopened["resolved"] is False


def test_preflight_check_and_fix_actions(client_with_isolated_storage):
    client, app_module = client_with_isolated_storage
    project_id = _create_project(client)

    image_path = os.path.join(app_module.pm.projects_dir, project_id, "images", "scene_a.png")
    with open(image_path, "wb") as f:
        f.write(b"fake-image")
    scenes = [
        {
            "image": image_path,
            "script": "这是一段特别特别长的字幕文本用于触发超长检查",
            "duration": 30.0,
            "transition_duration": 0.8,
        }
    ]
    put = client.put(
        f"/api/projects/{project_id}",
        json={"scenes": scenes, "subtitle_char_limit": 10, "bgm_volume": 0.5},
    )
    assert put.status_code == 200

    check = client.get(f"/api/projects/{project_id}/preflight/check")
    assert check.status_code == 200
    preflight = check.get_json()["preflight"]
    codes = {x.get("code") for x in preflight["errors"]}
    assert "subtitle_overflow" in codes
    assert "duration_abnormal" in codes
    assert "bgm_too_loud" in codes
    actions = {x.get("action") for x in preflight.get("fix_actions", [])}
    assert "trim_subtitle" in actions
    assert "normalize_duration" in actions
    assert "lower_bgm" in actions

    fx1 = client.post(f"/api/projects/{project_id}/preflight/fix", json={"action": "trim_subtitle"})
    assert fx1.status_code == 200
    fx2 = client.post(f"/api/projects/{project_id}/preflight/fix", json={"action": "normalize_duration"})
    assert fx2.status_code == 200
    fx3 = client.post(f"/api/projects/{project_id}/preflight/fix", json={"action": "lower_bgm"})
    assert fx3.status_code == 200

    check_after = client.get(f"/api/projects/{project_id}/preflight/check")
    assert check_after.status_code == 200
    after_codes = {x.get("code") for x in check_after.get_json()["preflight"]["errors"]}
    assert "subtitle_overflow" not in after_codes
    assert "duration_abnormal" not in after_codes
    assert "bgm_too_loud" not in after_codes


def test_style_pack_apply_and_quality_score(client_with_isolated_storage):
    client, _ = client_with_isolated_storage
    project_id = _create_project(client)

    list_resp = client.get("/api/style-packs")
    assert list_resp.status_code == 200
    packs = list_resp.get_json()["packs"]
    assert any(x["id"] == "cinematic_story" for x in packs)

    scenes = [
        {
            "image": "/tmp/a.png",
            "script": "第一段叙述",
            "duration": 5.0,
            "transition": "fade",
            "transition_duration": 0.8,
        }
    ]
    put = client.put(f"/api/projects/{project_id}", json={"scenes": scenes})
    assert put.status_code == 200

    apply_pack = client.post(
        f"/api/projects/{project_id}/style-pack/apply",
        json={"pack_id": "cinematic_story"},
    )
    assert apply_pack.status_code == 200
    payload = apply_pack.get_json()
    assert payload["operation"]["action"] == "style_pack_applied"
    assert payload["project"]["template_refs"]["transition"] == "transition_smooth_story_v1"

    score = client.get(f"/api/projects/{project_id}/quality-score")
    assert score.status_code == 200
    score_payload = score.get_json()
    assert score_payload["ok"] is True
    assert "quality_score" in score_payload
    assert "score" in score_payload["quality_score"]


def test_version_tag_restore_and_manifest_share(client_with_isolated_storage):
    client, _ = client_with_isolated_storage
    project_id = _create_project(client)

    put_a = client.put(f"/api/projects/{project_id}", json={"video_title": "A"})
    assert put_a.status_code == 200

    ver = client.post(
        f"/api/projects/{project_id}/versions",
        json={"label": "baseline", "note": "first milestone"},
    )
    assert ver.status_code == 201
    version_id = ver.get_json()["version"]["id"]

    put_b = client.put(f"/api/projects/{project_id}", json={"video_title": "B"})
    assert put_b.status_code == 200

    restore = client.post(f"/api/projects/{project_id}/versions/{version_id}/restore", json={})
    assert restore.status_code == 200
    assert restore.get_json()["project"]["video_title"] == "A"

    list_versions = client.get(f"/api/projects/{project_id}/versions")
    assert list_versions.status_code == 200
    assert list_versions.get_json()["count"] >= 1

    share = client.post(
        f"/api/projects/{project_id}/manifest/share",
        json={"tag": "review_1", "note": "share for review"},
    )
    assert share.status_code == 200
    share_payload = share.get_json()
    assert share_payload["ok"] is True
    assert "share_path" in share_payload
