from flask import Blueprint, request, jsonify, send_file
import os, json, threading, uuid, copy
from datetime import datetime
from routes.helpers import *
from services.jianying_draft import export_jianying_draft, JIANYING_AVAILABLE
import subprocess

projects_bp = Blueprint("projects", __name__)

PROJECT_PRESETS = {
    "wechat_explainer": {
        "id": "wechat_explainer",
        "name": "公众号讲解",
        "description": "信息密度优先，字幕稳重，语速中等",
        "patch": {
            "render_profile": "publish",
            "subtitle_style": "default",
            "subtitle_font": "yahei",
            "font_size": 54,
            "margin_l": 44,
            "margin_v": 190,
            "tts_rate": "+0%",
            "bgm_volume": 0.10,
            "ducking_config": {
                "enabled": True,
                "ducking_db": -14.0,
                "attack_ms": 120,
                "release_ms": 260,
                "threshold_db": -30.0,
                "ratio": 6.0,
            },
        },
    },
    "douyin_voiceover": {
        "id": "douyin_voiceover",
        "name": "抖音口播",
        "description": "节奏更快，字幕冲击，BGM 更克制",
        "patch": {
            "render_profile": "draft",
            "subtitle_style": "impact",
            "subtitle_font": "deng",
            "font_size": 58,
            "margin_l": 36,
            "margin_v": 170,
            "tts_rate": "+8%",
            "bgm_volume": 0.08,
            "ducking_config": {
                "enabled": True,
                "ducking_db": -16.0,
                "attack_ms": 80,
                "release_ms": 220,
                "threshold_db": -30.0,
                "ratio": 7.0,
            },
        },
    },
    "product_demo": {
        "id": "product_demo",
        "name": "产品演示",
        "description": "画面稳定、讲解清晰、字幕克制",
        "patch": {
            "render_profile": "publish",
            "subtitle_style": "clean",
            "subtitle_font": "yahei",
            "font_size": 50,
            "margin_l": 52,
            "margin_v": 210,
            "tts_rate": "-2%",
            "bgm_volume": 0.12,
            "ducking_config": {
                "enabled": True,
                "ducking_db": -12.0,
                "attack_ms": 120,
                "release_ms": 260,
                "threshold_db": -28.0,
                "ratio": 5.0,
            },
        },
    },
}

# ===================== 椤圭洰绠＄悊 API =====================

@projects_bp.route("/api/projects", methods=["GET"])
def list_projects():
    return jsonify(pm.list_projects())


@projects_bp.route("/api/projects", methods=["POST"])
def create_project():
    data = request.get_json() or {}
    config = pm.create_project(data.get("name", ""))
    return jsonify(config)


@projects_bp.route("/api/projects/<project_id>", methods=["GET"])
def get_project(project_id):
    config = pm.get_project(project_id)
    if not config:
        return jsonify({"error": "Project not found"}), 404
    return jsonify(config)


@projects_bp.route("/api/projects/<project_id>", methods=["PUT"])
def update_project(project_id):
    data = sanitize_obj(request.get_json(silent=True) or {})
    issues = collect_text_issues(data)
    if issues:
        return jsonify({
            "error": "文本健康检查失败：检测到疑似乱码",
            "issues": issues,
        }), 400
    try:
        config = pm.update_project(project_id, data)
        return jsonify(config)
    except ValueError as e:
        return jsonify({"error": str(e)}), 404


@projects_bp.route("/api/projects/<project_id>", methods=["DELETE"])
def delete_project(project_id):
    if pm.delete_project(project_id):
        return jsonify({"ok": True})
    return jsonify({"error": "Project not found"}), 404


# ===================== Asset + Timeline API =====================

@projects_bp.route("/api/projects/<project_id>/assets", methods=["GET"])
def list_assets(project_id):
    try:
        assets = pm.list_assets(project_id)
    except ValueError:
        return jsonify({"error": "Project not found"}), 404
    return jsonify({"assets": assets, "count": len(assets)})


@projects_bp.route("/api/projects/<project_id>/assets", methods=["POST"])
def register_asset(project_id):
    if not pm.get_project(project_id):
        return jsonify({"error": "Project not found"}), 404

    data = sanitize_obj(request.get_json(silent=True) or {})
    if not isinstance(data.get("type"), str) or not data.get("type", "").strip():
        return jsonify({"error": "asset.type is required"}), 400
    if not isinstance(data.get("path"), str) or not data.get("path", "").strip():
        return jsonify({"error": "asset.path is required"}), 400

    try:
        _auto_snapshot(project_id, "asset_register")
        asset = pm.register_asset(project_id, data)
        return jsonify({"ok": True, "asset": asset, "history": _history_summary(project_id)}), 201
    except ValueError:
        return jsonify({"error": "Project not found"}), 404


@projects_bp.route("/api/projects/<project_id>/assets/<asset_id>", methods=["DELETE"])
def delete_asset(project_id, asset_id):
    remove_file = str(request.args.get("remove_file", "0")).strip().lower() in {"1", "true", "yes"}
    try:
        _auto_snapshot(project_id, "asset_delete")
        ok = pm.delete_asset(project_id, asset_id, remove_file=remove_file)
    except ValueError:
        return jsonify({"error": "Project not found"}), 404
    if not ok:
        return jsonify({"error": "Asset not found"}), 404
    return jsonify({"ok": True, "history": _history_summary(project_id)})


@projects_bp.route("/api/projects/<project_id>/timeline", methods=["GET"])
def get_timeline(project_id):
    try:
        timeline = pm.get_timeline(project_id)
    except ValueError:
        return jsonify({"error": "Project not found"}), 404
    return jsonify({"timeline": timeline})


@projects_bp.route("/api/projects/<project_id>/timeline", methods=["PUT"])
def update_timeline(project_id):
    if not pm.get_project(project_id):
        return jsonify({"error": "Project not found"}), 404
    data = sanitize_obj(request.get_json(silent=True) or {})
    timeline = data.get("timeline", data)
    if not isinstance(timeline, dict):
        return jsonify({"error": "timeline must be an object"}), 400
    try:
        _auto_snapshot(project_id, "timeline_update")
        updated = pm.update_timeline(project_id, timeline)
    except ValueError:
        return jsonify({"error": "Project not found"}), 404
    return jsonify({"ok": True, "timeline": updated, "history": _history_summary(project_id)})


@projects_bp.route("/api/projects/<project_id>/timeline/render-plan", methods=["GET"])
def timeline_render_plan(project_id):
    config = pm.get_project(project_id)
    if not config:
        return jsonify({"error": "Project not found"}), 404

    timeline_scenes = _build_scenes_from_timeline(config, project_id)
    source_mode = "timeline" if timeline_scenes else "scenes"
    scenes = timeline_scenes or [ensure_i2v_defaults(s) for s in (config.get("scenes", []) or [])]
    scenes, timeline_bgm = _apply_timeline_audio_to_scenes(config, project_id, scenes)
    subtitle_events = _timeline_subtitle_events(config)

    return jsonify(
        {
            "ok": True,
            "source_mode": source_mode,
            "scene_count": len(scenes),
            "bgm_path": timeline_bgm or config.get("bgm_path", ""),
            "timeline_subtitle_count": len(subtitle_events),
            "scenes": scenes,
        }
    )


@projects_bp.route("/api/projects/<project_id>/manifest", methods=["GET"])
def export_project_manifest(project_id):
    try:
        manifest = pm.get_manifest(project_id)
    except ValueError:
        return jsonify({"error": "Project not found"}), 404
    return jsonify({"ok": True, "manifest": manifest})


@projects_bp.route("/api/projects/<project_id>/manifest/import", methods=["POST"])
def import_project_manifest(project_id):
    if not pm.get_project(project_id):
        return jsonify({"error": "Project not found"}), 404
    data = sanitize_obj(request.get_json(silent=True) or {})
    manifest = data.get("manifest", data)
    if not isinstance(manifest, dict):
        return jsonify({"error": "manifest must be an object"}), 400
    try:
        _auto_snapshot(project_id, "manifest_import")
        updated = pm.import_manifest(project_id, manifest)
    except ValueError:
        return jsonify({"error": "Project not found"}), 404
    return jsonify({"ok": True, "project": updated, "history": _history_summary(project_id)})


@projects_bp.route("/api/projects/<project_id>/manifest/share", methods=["POST"])
def share_project_manifest(project_id):
    config = pm.get_project(project_id)
    if not config:
        return jsonify({"error": "Project not found"}), 404
    data = sanitize_obj(request.get_json(silent=True) or {})
    tag = sanitize_text(data.get("tag", "")).strip() or datetime.now().strftime("%Y%m%d_%H%M%S")
    note = sanitize_text(data.get("note", ""))
    manifest = pm.get_manifest(project_id)
    manifest["share_tag"] = tag
    manifest["share_note"] = note
    manifest["shared_at"] = datetime.now().isoformat()

    output_dir = os.path.join(pm.projects_dir, project_id, "output")
    os.makedirs(output_dir, exist_ok=True)
    share_filename = f"manifest_share_{tag}.json"
    share_path = os.path.join(output_dir, share_filename)
    with open(share_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    return jsonify(
        {
            "ok": True,
            "tag": tag,
            "note": note,
            "share_path": share_path,
            "download_url": f"/api/file?path={share_path}",
        }
    )


@projects_bp.route("/api/projects/<project_id>/versions", methods=["GET"])
def list_project_versions(project_id):
    config = pm.get_project(project_id)
    if not config:
        return jsonify({"error": "Project not found"}), 404
    versions = config.get("project_versions", []) or []
    return jsonify({"ok": True, "versions": versions, "count": len(versions)})


@projects_bp.route("/api/projects/<project_id>/versions", methods=["POST"])
def create_project_version(project_id):
    config = pm.get_project(project_id)
    if not config:
        return jsonify({"error": "Project not found"}), 404
    data = sanitize_obj(request.get_json(silent=True) or {})
    label = sanitize_text(data.get("label", "")).strip() or f"v{datetime.now().strftime('%m%d_%H%M')}"
    note = sanitize_text(data.get("note", ""))
    version_id = f"ver_{uuid.uuid4().hex[:8]}"
    manifest = pm.get_manifest(project_id)
    versions = config.get("project_versions", []) or []
    project_patch_keys = [
        "video_title",
        "video_title_font",
        "video_title_x_pct",
        "video_title_y_pct",
        "video_title_font_size",
        "video_title_width_pct",
        "video_title_padding",
        "creator_username",
        "tts_voice",
        "tts_rate",
        "tts_volume",
        "tts_pitch",
        "tts_fallback_enabled",
        "tts_fallback_voices",
        "i2v_fallback_to_static",
        "bgm_path",
        "bgm_volume",
        "audio_config",
        "render_profile",
        "subtitle_char_limit",
        "subtitle_style",
        "subtitle_font",
        "enable_subtitles",
        "font_size",
        "margin_l",
        "margin_v",
        "ducking_config",
        "asr_config",
        "subtitle_diff_state",
        "template_refs",
        "template_overrides",
        "resolved_templates",
    ]
    project_patch = {k: copy.deepcopy(config.get(k)) for k in project_patch_keys if k in config}

    versions.append(
        {
            "id": version_id,
            "label": label,
            "note": note,
            "created_at": datetime.now().isoformat(),
            "manifest": manifest,
            "project_patch": project_patch,
        }
    )
    versions = versions[-50:]
    _auto_snapshot(project_id, "version_tag")
    updated = pm.update_project(project_id, {"project_versions": versions})
    return jsonify({"ok": True, "version": updated.get("project_versions", [])[-1], "history": _history_summary(project_id)}), 201


@projects_bp.route("/api/projects/<project_id>/versions/<version_id>", methods=["PUT"])
def update_project_version(project_id, version_id):
    config = pm.get_project(project_id)
    if not config:
        return jsonify({"error": "Project not found"}), 404
    data = sanitize_obj(request.get_json(silent=True) or {})
    versions = config.get("project_versions", []) or []
    hit = None
    for item in versions:
        if sanitize_text(item.get("id", "")) == sanitize_text(version_id):
            hit = item
            break
    if not hit:
        return jsonify({"error": "Version not found"}), 404
    if "label" in data:
        hit["label"] = sanitize_text(data.get("label", "")).strip() or hit.get("label", "")
    if "note" in data:
        hit["note"] = sanitize_text(data.get("note", ""))
    hit["updated_at"] = datetime.now().isoformat()
    _auto_snapshot(project_id, "version_update")
    updated = pm.update_project(project_id, {"project_versions": versions})
    return jsonify({"ok": True, "version": hit, "history": _history_summary(project_id), "versions": updated.get("project_versions", [])})


@projects_bp.route("/api/projects/<project_id>/versions/<version_id>/rollback", methods=["POST"])
def rollback_project_version(project_id, version_id):
    config = pm.get_project(project_id)
    if not config:
        return jsonify({"error": "Project not found"}), 404
    versions = config.get("project_versions", []) or []
    target = None
    for item in versions:
        if sanitize_text(item.get("id", "")) == sanitize_text(version_id):
            target = item
            break
    if not target:
        return jsonify({"error": "Version not found"}), 404

    manifest = sanitize_obj(target.get("manifest", {}) or {})
    patch = sanitize_obj(target.get("project_patch", {}) or {})
    _auto_snapshot(project_id, f"rollback_{sanitize_text(target.get('label', 'version'))}")
    merged = {}
    merged.update(patch)
    if isinstance(manifest.get("assets"), dict):
        merged["assets"] = manifest.get("assets", {})
    if isinstance(manifest.get("timeline"), dict):
        merged["timeline"] = manifest.get("timeline", {})
    if isinstance(manifest.get("scene_groups"), list):
        merged["scene_groups"] = manifest.get("scene_groups", [])
    if isinstance(manifest.get("scenes"), list):
        merged["scenes"] = manifest.get("scenes", [])
    updated = pm.update_project(project_id, merged)
    return jsonify({"ok": True, "rolled_back_to": target, "project": updated, "history": _history_summary(project_id)})


@projects_bp.route("/api/presets/projects", methods=["GET"])
def list_project_presets():
    return jsonify({"ok": True, "presets": list(PROJECT_PRESETS.values())})


@projects_bp.route("/api/projects/<project_id>/presets/apply", methods=["POST"])
def apply_project_preset(project_id):
    config = pm.get_project(project_id)
    if not config:
        return jsonify({"error": "Project not found"}), 404
    data = sanitize_obj(request.get_json(silent=True) or {})
    preset_id = sanitize_text(data.get("preset_id", "")).strip()
    if preset_id not in PROJECT_PRESETS:
        return jsonify({"error": "Preset not found"}), 404
    preset = PROJECT_PRESETS[preset_id]
    patch = sanitize_obj(preset.get("patch", {}) or {})
    _auto_snapshot(project_id, f"preset_{preset_id}")
    updated = pm.update_project(project_id, patch)
    return jsonify({"ok": True, "preset": preset, "project": updated, "history": _history_summary(project_id)})


@projects_bp.route("/api/projects/<project_id>/draft/export", methods=["POST"])
def export_jianying_project_draft(project_id):
    config = pm.get_project(project_id)
    if not config:
        return jsonify({"error": "Project not found"}), 404
    if not JIANYING_AVAILABLE:
        return jsonify({"error": "Jianying draft export dependency is not installed"}), 503

    timeline_scenes = _build_scenes_from_timeline(config, project_id)
    scenes = timeline_scenes or [ensure_i2v_defaults(sanitize_obj(s)) for s in (config.get("scenes", []) or [])]
    scenes, timeline_bgm = _apply_timeline_audio_to_scenes(config, project_id, scenes)
    if not scenes:
        return jsonify({"error": "Please add scenes before exporting draft"}), 400

    payload = sanitize_obj(request.get_json(silent=True) or {})
    selected_only = bool(payload.get("selected_only", False))
    selected_scene_indices = payload.get("selected_scene_indices", []) or []
    subtitle_events = _timeline_subtitle_events(config)
    if selected_only:
        if not isinstance(selected_scene_indices, list):
            return jsonify({"error": "selected_scene_indices must be an array"}), 400
        selected_scene_indices = sorted(
            {
                int(idx)
                for idx in selected_scene_indices
                if isinstance(idx, int) or (isinstance(idx, str) and str(idx).strip().isdigit())
            }
        )
        if not selected_scene_indices:
            return jsonify({"error": "Please choose at least one scene"}), 400
        filtered = []
        filtered_subtitles = []
        base_offset_ms = 0
        for idx in selected_scene_indices:
            if 0 <= idx < len(scenes):
                scene = copy.deepcopy(scenes[idx])
                scene["source_scene_index"] = idx
                filtered.append(scene)
                scene_start_ms = int(round(float(scene.get("source_timeline_start", 0.0) or 0.0) * 1000))
                scene_end_ms = scene_start_ms + int(round(float(scene.get("duration", 0.0) or 0.0) * 1000))
                matched = [
                    evt for evt in subtitle_events
                    if int(evt.get("start_ms", 0)) < scene_end_ms and int(evt.get("end_ms", 0)) > scene_start_ms
                ]
                for evt in matched:
                    start_ms = max(scene_start_ms, int(evt.get("start_ms", 0))) - scene_start_ms + base_offset_ms
                    end_ms = min(scene_end_ms, int(evt.get("end_ms", 0))) - scene_start_ms + base_offset_ms
                    if end_ms > start_ms:
                        filtered_subtitles.append(
                            {
                                "start_ms": start_ms,
                                "end_ms": end_ms,
                                "text": evt.get("text", ""),
                            }
                        )
                base_offset_ms += int(round(float(scene.get("duration", 0.0) or 0.0) * 1000))
        scenes = filtered
        if not scenes:
            return jsonify({"error": "Selected scenes are invalid"}), 400
        subtitle_events = filtered_subtitles
    bgm_path = sanitize_text(payload.get("bgm_path", timeline_bgm or config.get("bgm_path", "")))
    output_dir = os.path.dirname(pm.get_output_path(project_id))
    auto_tts = payload.get("auto_tts", True) is not False
    generated_audio = 0

    if auto_tts:
        voice = sanitize_text(config.get("tts_voice", "zh-CN-YunxiNeural"))
        rate = sanitize_text(config.get("tts_rate", "+0%"))
        volume = sanitize_text(config.get("tts_volume", "+0%"))
        pitch = sanitize_text(config.get("tts_pitch", "+0Hz"))
        if voice in CHINESE_VOICES:
            voice = CHINESE_VOICES[voice]
        audio_dir = pm.get_audio_dir(project_id)

        for idx, scene in enumerate(scenes):
            existing_audio = sanitize_text(scene.get("audio", ""))
            if existing_audio and os.path.isfile(existing_audio):
                continue
            script = sanitize_text(scene.get("script", ""))
            dialogues = sanitize_obj(scene.get("dialogues", []))
            if not script and not dialogues:
                continue
            audio_path = os.path.join(audio_dir, f"draft_scene_{idx + 1:03d}.mp3")
            try:
                if dialogues and len(dialogues) > 0:
                    synthesize_multi_role_speech(dialogues, audio_path)
                else:
                    synthesize_speech(script, audio_path, voice, rate, volume, pitch)
                scene["audio"] = audio_path
                generated_audio += 1
            except Exception:
                pass

        if not timeline_scenes and generated_audio > 0:
            pm.update_project(project_id, {"scenes": scenes})

    try:
        result = export_jianying_draft(
            project_id=project_id,
            project_name=sanitize_text(config.get("name", project_id)) or project_id,
            project_output_dir=output_dir,
            scenes=scenes,
            subtitle_events=subtitle_events,
            config=config,
            bgm_path=bgm_path,
        )
    except Exception as exc:
        return jsonify({"error": f"Draft export failed: {str(exc)}"}), 500

    result["download_url"] = f"/api/file?path={result['zip_path']}"
    result["selected_only"] = selected_only
    result["selected_scene_indices"] = selected_scene_indices
    result["generated_audio_count"] = generated_audio
    return jsonify(result)


@projects_bp.route("/api/projects/<project_id>/draft/open-folder", methods=["POST"])
def open_jianying_draft_folder(project_id):
    config = pm.get_project(project_id)
    if not config:
        return jsonify({"error": "Project not found"}), 404
    output_dir = os.path.dirname(pm.get_output_path(project_id))
    drafts_root = os.path.join(output_dir, "jianying_drafts")
    if not os.path.isdir(drafts_root):
        return jsonify({"error": "Draft folder not found"}), 404
    try:
        if os.name == "nt":
            os.startfile(drafts_root)
        elif os.name == "posix":
            subprocess.Popen(["xdg-open", drafts_root])
        else:
            return jsonify({"error": "Open folder is not supported on this platform"}), 400
    except Exception as exc:
        return jsonify({"error": f"Open folder failed: {str(exc)}"}), 500
    return jsonify({"ok": True, "drafts_root": drafts_root})


@projects_bp.route("/api/projects/<project_id>/versions/<version_id>/restore", methods=["POST"])
def restore_project_version(project_id, version_id):
    config = pm.get_project(project_id)
    if not config:
        return jsonify({"error": "Project not found"}), 404
    versions = config.get("project_versions", []) or []
    target = next((x for x in versions if sanitize_text(x.get("id", "")) == version_id), None)
    if not target:
        return jsonify({"error": "version not found"}), 404
    manifest = target.get("manifest", {}) or {}
    project_patch = target.get("project_patch", {}) or {}
    _auto_snapshot(project_id, "version_restore")
    updated = pm.import_manifest(project_id, manifest)
    patch_updates = {"project_versions": versions}
    patch_updates.update(project_patch)
    updated = pm.update_project(project_id, patch_updates)
    sync_result = _sync_scenes_to_timeline(project_id)
    return jsonify(
        {
            "ok": True,
            "project": updated,
            "restored_version_id": version_id,
            "timeline_sync": sync_result,
            "history": _history_summary(project_id),
            "operation": {"action": "version_restored", "version_id": version_id},
        }
    )


