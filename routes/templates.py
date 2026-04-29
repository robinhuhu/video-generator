from flask import Blueprint, request, jsonify, send_file
import os, json, threading
from routes.helpers import *

templates_bp = Blueprint("templates", __name__)

# ===================== 閰嶇疆閫夐」 API =====================

@templates_bp.route("/api/options", methods=["GET"])
def get_options():
    refresh_resource_libraries()
    return jsonify({
        "voices": {k: v for k, v in CHINESE_VOICES.items()},
        "transitions": get_available_transitions(),
        "ken_burns": get_available_ken_burns(),
        "render_profiles": list(RENDER_PROFILES.keys()),
        "subtitle_styles": list(SUBTITLE_STYLE_PRESETS.keys()),
        "subtitle_fonts": [
            {"id": key, "label": payload.get("label", key), "font_name": payload.get("font_name", "")}
            for key, payload in FONT_PRESETS.items()
        ],
        "library_song_count": len(list_music_library()),
        "library_font_count": len(list_font_library()),
        "i2v_motion_presets": get_motion_presets(),
    })


@templates_bp.route("/api/library/songs", methods=["GET"])
def list_song_library_api():
    songs = list_music_library()
    return jsonify({"songs": songs, "count": len(songs)})


@templates_bp.route("/api/library/fonts", methods=["GET"])
def list_font_library_api():
    fonts = list_font_library()
    return jsonify({"fonts": fonts, "count": len(fonts)})

# ===================== 妯℃澘绯荤粺 API =====================

@templates_bp.route("/api/templates", methods=["GET"])
def list_templates_api():
    template_type = (request.args.get("type", "") or "").strip() or None
    try:
        items = template_engine.list_templates(template_type)
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    return jsonify({"templates": items, "count": len(items)})


@templates_bp.route("/api/templates", methods=["POST"])
def create_template_api():
    data = request.get_json(silent=True) or {}
    try:
        validate_template_payload(data, partial=False)
        created = template_engine.create_template(data)
        return jsonify(created), 201
    except ValueError as e:
        return jsonify({"error": str(e)}), 400


@templates_bp.route("/api/templates/<template_id>", methods=["PUT"])
def update_template_api(template_id):
    data = request.get_json(silent=True) or {}
    try:
        validate_template_payload(data, partial=True)
        updated = template_engine.update_template(template_id, data)
        if not updated:
            return jsonify({"error": "Template not found"}), 404
        return jsonify(updated)
    except ValueError as e:
        return jsonify({"error": str(e)}), 400


@templates_bp.route("/api/projects/<project_id>/apply-templates", methods=["POST"])
def apply_templates(project_id):
    config = pm.get_project(project_id)
    if not config:
        return jsonify({"error": "Project not found"}), 404

    data = request.get_json(silent=True) or {}
    refs = data.get("template_refs", {}) or {}
    overrides = data.get("overrides", {}) or {}

    try:
        validate_template_refs_payload({"template_refs": refs, "overrides": overrides})
        resolved = template_engine.resolve_template_configs(refs, overrides)
    except ValueError as e:
        return jsonify({"error": str(e)}), 400

    updates = {
        "template_refs": resolved["template_refs"],
        "template_overrides": overrides,
        "resolved_templates": resolved["resolved_templates"],
    }
    intro_outro = updates["resolved_templates"].get("intro_outro")
    if isinstance(intro_outro, dict):
        intro_outro.setdefault("variables", {})
        title = sanitize_text(intro_outro["variables"].get("title", ""))
        intro_outro["variables"]["title"] = title or sanitize_text(config.get("name", "")) or "未命名视频"
    new_config = pm.update_project(project_id, updates)

    return jsonify({
        "ok": True,
        "template_refs": new_config.get("template_refs", {}),
        "template_overrides": new_config.get("template_overrides", {}),
        "resolved_templates": new_config.get("resolved_templates", {}),
    })


@templates_bp.route("/api/style-packs", methods=["GET"])
def list_style_packs():
    items = []
    for key, payload in STYLE_PACKS.items():
        items.append(
            {
                "id": key,
                "name": payload.get("name", key),
                "description": payload.get("description", ""),
                "template_refs": payload.get("template_refs", {}),
            }
        )
    return jsonify({"packs": items, "count": len(items)})


@templates_bp.route("/api/projects/<project_id>/style-pack/apply", methods=["POST"])
def apply_style_pack(project_id):
    config = pm.get_project(project_id)
    if not config:
        return jsonify({"error": "Project not found"}), 404
    data = sanitize_obj(request.get_json(silent=True) or {})
    pack_id = sanitize_text(data.get("pack_id", "")).strip()
    pack = STYLE_PACKS.get(pack_id)
    if not pack:
        return jsonify({"error": "style pack not found"}), 404

    refs = pack.get("template_refs", {}) or {}
    try:
        resolved = template_engine.resolve_template_configs(refs, {})
    except ValueError as e:
        return jsonify({"error": str(e)}), 400

    scenes = [ensure_i2v_defaults(sanitize_obj(s)) for s in (config.get("scenes", []) or [])]
    scene_defaults = pack.get("scene_defaults", {}) or {}
    for scene in scenes:
        for k, v in scene_defaults.items():
            if k in {"transition", "transition_duration", "ken_burns"}:
                scene[k] = v

    updates = {
        "template_refs": resolved["template_refs"],
        "template_overrides": {},
        "resolved_templates": resolved["resolved_templates"],
        "scenes": scenes,
    }
    updates.update(pack.get("project_defaults", {}) or {})
    _auto_snapshot(project_id, f"style_pack_{pack_id}")
    updated = pm.update_project(project_id, updates)
    sync_result = _sync_scenes_to_timeline(project_id)
    return jsonify(
        {
            "ok": True,
            "pack_id": pack_id,
            "project": updated,
            "timeline_sync": sync_result,
            "history": _history_summary(project_id),
            "operation": {"action": "style_pack_applied", "pack_id": pack_id},
        }
    )


@templates_bp.route("/api/projects/<project_id>/effects/short-video/apply", methods=["POST"])
def apply_short_video_effects(project_id):
    config = pm.get_project(project_id)
    if not config:
        return jsonify({"error": "Project not found"}), 404

    scenes = [ensure_i2v_defaults(sanitize_obj(s)) for s in (config.get("scenes", []) or [])]
    if not scenes:
        return jsonify({"error": "Please add at least one scene"}), 400

    data = sanitize_obj(request.get_json(silent=True) or {})
    intensity = sanitize_text(data.get("intensity", "aggressive")).strip().lower() or "aggressive"
    preset = SHORT_VIDEO_EFFECT_PRESETS.get(intensity, SHORT_VIDEO_EFFECT_PRESETS["aggressive"])

    tr_cycle = preset.get("transition_cycle", ["fade"])
    tr_dur_cycle = preset.get("transition_duration_cycle", [0.35])
    kb_cycle = preset.get("ken_burns_cycle", ["zoom_in_center"])
    i2v_cycle = preset.get("i2v_motion_cycle", ["slow_push"])

    updated_scenes = []
    for idx, scene in enumerate(scenes):
        next_scene = dict(scene)
        next_scene["transition"] = tr_cycle[idx % len(tr_cycle)]
        next_scene["transition_duration"] = float(tr_dur_cycle[idx % len(tr_dur_cycle)])

        if sanitize_text(next_scene.get("visual_mode", "static")).strip().lower() == "i2v":
            next_scene["i2v_motion_preset"] = i2v_cycle[idx % len(i2v_cycle)]
        else:
            next_scene["ken_burns"] = kb_cycle[idx % len(kb_cycle)]
        updated_scenes.append(next_scene)

    _auto_snapshot(project_id, f"short_video_effects_{intensity}")
    updated = pm.update_project(project_id, {"scenes": updated_scenes})
    sync_result = _sync_scenes_to_timeline(project_id)
    return jsonify(
        {
            "ok": True,
            "intensity": intensity,
            "scene_count": len(updated_scenes),
            "scenes": updated.get("scenes", updated_scenes),
            "timeline_sync": sync_result,
            "history": _history_summary(project_id),
            "operation": {
                "action": "short_video_effects_applied",
                "intensity": intensity,
                "scene_count": len(updated_scenes),
            },
        }
    )

