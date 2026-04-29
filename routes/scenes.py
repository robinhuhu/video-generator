from flask import Blueprint, request, jsonify, send_file
import os, json, threading
from routes.helpers import *

scenes_bp = Blueprint("scenes", __name__)

# ===================== 鍥剧墖涓婁紶 API =====================

@scenes_bp.route("/api/projects/<project_id>/images", methods=["POST"])
def upload_images(project_id):
    if not pm.get_project(project_id):
        return jsonify({"error": "Project not found"}), 404

    files = request.files.getlist("images")
    if not files:
        return jsonify({"error": "Please upload at least one image"}), 400

    paths = []
    for f in files:
        if f.filename:
            path = pm.save_uploaded_image(project_id, f.filename, f)
            paths.append(path)

    return jsonify({"paths": paths, "count": len(paths)})


# ===================== BGM 涓婁紶 API =====================

@scenes_bp.route("/api/projects/<project_id>/bgm", methods=["POST"])
def upload_bgm(project_id):
    if not pm.get_project(project_id):
        return jsonify({"error": "Project not found"}), 404

    f = request.files.get("bgm")
    if not f or not f.filename:
        return jsonify({"error": "Please upload an audio file"}), 400

    path = pm.save_uploaded_bgm(project_id, f.filename, f)

    # 鏇存柊椤圭洰閰嶇疆
    pm.update_project(project_id, {"bgm_path": path})

    return jsonify({"path": path})


@scenes_bp.route("/api/projects/<project_id>/bgm/select", methods=["POST"])
def select_bgm_from_library(project_id):
    if not pm.get_project(project_id):
        return jsonify({"error": "Project not found"}), 404

    data = sanitize_obj(request.get_json(silent=True) or {})
    song_id = sanitize_text(data.get("song_id", "")).strip()
    raw_path = sanitize_text(data.get("path", "")).strip()
    volume = data.get("bgm_volume", None)

    selected = None
    if song_id:
        songs = list_music_library()
        selected = next((x for x in songs if sanitize_text(x.get("id", "")) == song_id), None)
    elif raw_path:
        if os.path.isfile(raw_path):
            selected = {"id": "manual", "name": os.path.basename(raw_path), "path": raw_path}
    else:
        songs = list_music_library()
        if songs:
            selected = songs[0]

    if not selected:
        return jsonify({"error": "Song not found. Please check resource/songs"}), 404

    updates = {"bgm_path": selected.get("path", "")}
    if isinstance(volume, (int, float)):
        updates["bgm_volume"] = max(0.0, min(float(volume), 1.0))

    _auto_snapshot(project_id, "bgm_select_library")
    updated = pm.update_project(project_id, updates)
    return jsonify(
        {
            "ok": True,
            "song": selected,
            "bgm_path": updated.get("bgm_path", ""),
            "bgm_volume": updated.get("bgm_volume", 0.15),
            "history": _history_summary(project_id),
        }
    )


@scenes_bp.route("/api/projects/<project_id>/subtitle-font/select", methods=["POST"])
def select_subtitle_font(project_id):
    config = pm.get_project(project_id)
    if not config:
        return jsonify({"error": "Project not found"}), 404

    data = sanitize_obj(request.get_json(silent=True) or {})
    font_id = sanitize_text(data.get("font_id", "")).strip().lower()
    apply_to_title = bool(data.get("apply_to_title", False))
    if not font_id:
        return jsonify({"error": "font_id is required"}), 400

    refresh_resource_libraries()
    if font_id not in FONT_PRESETS:
        return jsonify({"error": "font not found"}), 404

    updates = {"subtitle_font": font_id}
    if apply_to_title:
        updates["video_title_font"] = font_id

    _auto_snapshot(project_id, "subtitle_font_select")
    updated = pm.update_project(project_id, updates)
    return jsonify(
        {
            "ok": True,
            "subtitle_font": updated.get("subtitle_font", ""),
            "video_title_font": updated.get("video_title_font", ""),
            "font": FONT_PRESETS.get(font_id, {}),
            "history": _history_summary(project_id),
        }
    )


# ===================== I2V API =====================

@scenes_bp.route("/api/projects/<project_id>/scenes/<int:scene_index>/i2v/generate", methods=["POST"])
def generate_scene_i2v(project_id, scene_index):
    config = pm.get_project(project_id)
    if not config:
        return jsonify({"error": "Project not found"}), 404

    scenes = config.get("scenes", [])
    if scene_index < 0 or scene_index >= len(scenes):
        return jsonify({"error": "Scene not found"}), 404

    data = request.get_json(silent=True) or {}
    scene = ensure_i2v_defaults(scenes[scene_index])
    scene["fallback_image"] = scene.get("fallback_image") or scene.get("image", "")
    scene["i2v_prompt"] = sanitize_text(data.get("prompt", scene.get("i2v_prompt", "")))
    incoming_motion = sanitize_text(data.get("motion_preset", scene.get("i2v_motion_preset", "slow_push")))
    auto_route = data.get("auto_route", scene.get("i2v_auto_route", True))
    scene["i2v_auto_route"] = bool(auto_route)
    scene["i2v_motion_preset"] = incoming_motion
    scene = apply_i2v_route(scene, force=bool(scene.get("i2v_auto_route", True)))
    candidate_count = int(data.get("candidate_count", 3) or 3)

    try:
        clear_scene_candidates(scene)
        candidates = generate_i2v_candidates(
            project_dir=os.path.join(pm.projects_dir, project_id),
            scene_index=scene_index,
            image_path=scene.get("image", ""),
            duration=float(scene.get("duration", 5) or 5),
            motion_preset=scene["i2v_motion_preset"],
            prompt=scene["i2v_prompt"],
            provider_hint=scene.get("i2v_provider_hint", "local_mvp"),
            candidate_count=max(1, min(4, candidate_count)),
        )
        scene["i2v_candidates"] = candidates
        scene["i2v_selected"] = candidates[0]["id"] if candidates else ""
        scene["i2v_status"] = "done" if candidates else "failed"
        scene["visual_mode"] = "i2v" if candidates else "static"
        scenes[scene_index] = scene
        updated = pm.update_project(project_id, {"scenes": scenes})
        return jsonify(
            {
                "ok": True,
                "scene": updated["scenes"][scene_index],
                "candidates": updated["scenes"][scene_index].get("i2v_candidates", []),
                "selected": updated["scenes"][scene_index].get("i2v_selected", ""),
                "route": {
                    "scene_type": updated["scenes"][scene_index].get("i2v_scene_type", "general"),
                    "provider_hint": updated["scenes"][scene_index].get("i2v_provider_hint", "local_mvp"),
                    "motion_preset": updated["scenes"][scene_index].get("i2v_motion_preset", "slow_push"),
                    "reason": updated["scenes"][scene_index].get("i2v_route_reason", ""),
                },
            }
        )
    except Exception as e:
        scene["i2v_status"] = "failed"
        scene["visual_mode"] = "static"
        scenes[scene_index] = scene
        pm.update_project(project_id, {"scenes": scenes})
        return jsonify(
            {
                "error": f"动态图生成失败，已回退静态模式: {str(e)}",
                "scene": scene,
                "fallback": True,
            }
        ), 500


@scenes_bp.route("/api/projects/<project_id>/scenes/<int:scene_index>/i2v/select", methods=["POST"])
def select_scene_i2v(project_id, scene_index):
    config = pm.get_project(project_id)
    if not config:
        return jsonify({"error": "Project not found"}), 404

    scenes = config.get("scenes", [])
    if scene_index < 0 or scene_index >= len(scenes):
        return jsonify({"error": "Scene not found"}), 404

    data = request.get_json(silent=True) or {}
    candidate_id = sanitize_text(data.get("candidate_id", ""))
    scene = ensure_i2v_defaults(scenes[scene_index])
    candidates = scene.get("i2v_candidates", []) or []
    selected = next((c for c in candidates if c.get("id") == candidate_id), None)
    if not selected:
        return jsonify({"error": "Candidate not found"}), 404

    scene["i2v_selected"] = candidate_id
    scene["visual_mode"] = "i2v"
    scene["i2v_status"] = "done"
    scenes[scene_index] = scene
    updated = pm.update_project(project_id, {"scenes": scenes})
    return jsonify({"ok": True, "scene": updated["scenes"][scene_index]})


@scenes_bp.route("/api/projects/<project_id>/scenes/<int:scene_index>/i2v/regenerate", methods=["POST"])
def regenerate_scene_i2v(project_id, scene_index):
    return generate_scene_i2v(project_id, scene_index)


@scenes_bp.route("/api/projects/<project_id>/scenes/<int:scene_index>/i2v/route", methods=["POST"])
def route_scene_i2v(project_id, scene_index):
    config = pm.get_project(project_id)
    if not config:
        return jsonify({"error": "Project not found"}), 404
    scenes = config.get("scenes", [])
    if scene_index < 0 or scene_index >= len(scenes):
        return jsonify({"error": "Scene not found"}), 404

    data = sanitize_obj(request.get_json(silent=True) or {})
    force = bool(data.get("force", True))
    scene = ensure_i2v_defaults(scenes[scene_index])
    scene["i2v_prompt"] = sanitize_text(data.get("prompt", scene.get("i2v_prompt", "")))
    scene["i2v_auto_route"] = bool(data.get("auto_route", scene.get("i2v_auto_route", True)))
    scene = apply_i2v_route(scene, force=force or bool(scene.get("i2v_auto_route", True)))
    scenes[scene_index] = scene
    updated = pm.update_project(project_id, {"scenes": scenes})
    final_scene = updated["scenes"][scene_index]
    return jsonify(
        {
            "ok": True,
            "scene": final_scene,
            "route": {
                "scene_type": final_scene.get("i2v_scene_type", "general"),
                "provider_hint": final_scene.get("i2v_provider_hint", "local_mvp"),
                "motion_preset": final_scene.get("i2v_motion_preset", "slow_push"),
                "reason": final_scene.get("i2v_route_reason", ""),
            },
        }
    )


@scenes_bp.route("/api/projects/<project_id>/scenes/<int:scene_index>/i2v/attach", methods=["POST"])
def attach_scene_i2v_to_timeline(project_id, scene_index):
    config = pm.get_project(project_id)
    if not config:
        return jsonify({"error": "Project not found"}), 404

    scenes = config.get("scenes", [])
    if scene_index < 0 or scene_index >= len(scenes):
        return jsonify({"error": "Scene not found"}), 404

    data = sanitize_obj(request.get_json(silent=True) or {})
    scene = ensure_i2v_defaults(scenes[scene_index])
    candidate_id = sanitize_text(data.get("candidate_id", scene.get("i2v_selected", "")))
    candidates = scene.get("i2v_candidates", []) or []
    selected = next((c for c in candidates if c.get("id") == candidate_id), None)
    if not selected:
        return jsonify({"error": "Candidate not found"}), 404

    _auto_snapshot(project_id, "i2v_attach")
    try:
        asset = pm.register_asset(
            project_id,
            {
                "type": "video",
                "path": selected.get("path", ""),
                "cover": selected.get("cover", ""),
                "duration": float(selected.get("duration", scene.get("duration", 5.0)) or 5.0),
                "source_scene_index": scene_index,
                "provider": selected.get("source", "local_mvp"),
                "metadata": {
                    "motion_preset": selected.get("motion_preset", ""),
                    "motion_variant": selected.get("motion_variant", ""),
                    "prompt": selected.get("prompt", ""),
                },
            },
        )
    except ValueError:
        return jsonify({"error": "Project not found"}), 404

    latest = pm.get_project(project_id) or {}
    timeline = latest.get("timeline", {}) or {}
    track_id = sanitize_text(data.get("track_id", ""))
    duration = float(data.get("duration", selected.get("duration", scene.get("duration", 5.0))) or 5.0)
    start = data.get("start")
    if start is None:
        start = _compute_video_track_end(timeline, track_id=track_id)
    start = float(start or 0.0)

    clip = {
        "asset_id": asset["id"],
        "source_scene_index": scene_index,
        "start": round(start, 3),
        "duration": round(max(0.1, duration), 3),
        "source_in": 0.0,
        "source_out": round(max(0.1, duration), 3),
        "transition_out": {
            "type": sanitize_text(scene.get("transition", "fade")) or "fade",
            "duration": float(scene.get("transition_duration", 0.8) or 0.8),
        },
    }
    created = _append_timeline_item(timeline, "video", clip, track_id=track_id)
    updated_timeline = pm.update_timeline(project_id, timeline)
    return jsonify(
        {
            "ok": True,
            "asset": asset,
            "clip": created,
            "timeline": updated_timeline,
            "history": _history_summary(project_id),
            "operation": {
                "action": "i2v_attached",
                "track_type": "video",
                "clip_id": created.get("id", ""),
                "asset_id": asset.get("id", ""),
                "source_scene_index": scene_index,
            },
        }
    ), 201



# ===================== Focus Follow API =====================

@scenes_bp.route('/api/projects/<project_id>/scenes/<int:scene_index>/focus-points', methods=['PUT'])
def set_focus_points(project_id, scene_index):
    from services.focus_engine import validate_focus_points, resolve_focus_preset

    config = pm.get_project(project_id)
    if not config:
        return jsonify({'error': 'Project not found'}), 404

    scenes = config.get('scenes', [])
    if scene_index < 0 or scene_index >= len(scenes):
        return jsonify({'error': 'Scene not found'}), 404

    data = sanitize_obj(request.get_json(silent=True) or {})
    focus_points = data.get('focus_points', [])
    duration = float(scenes[scene_index].get('duration', 5.0) or 5.0)

    focus_preset = sanitize_text(data.get('focus_preset', ''))
    if focus_preset and not focus_points:
        focus_points = resolve_focus_preset(focus_preset, duration)
        if not focus_points:
            return jsonify({'error': f'Unknown focus preset: {focus_preset}'}), 400

    try:
        validated = validate_focus_points(focus_points, duration)
    except ValueError as e:
        return jsonify({'error': str(e)}), 400

    _auto_snapshot(project_id, 'focus_points_update')
    scenes[scene_index]['focus_points'] = validated
    scenes[scene_index]['ken_burns'] = 'focus_follow'
    if focus_preset:
        scenes[scene_index]['focus_preset'] = focus_preset
    updated = pm.update_project(project_id, {'scenes': scenes})
    return jsonify({
        'ok': True,
        'scene': updated['scenes'][scene_index],
        'history': _history_summary(project_id),
    })


@scenes_bp.route('/api/projects/<project_id>/scenes/<int:scene_index>/focus-preview', methods=['GET'])
def preview_focus_expressions(project_id, scene_index):
    from services.focus_engine import compile_focus_expressions

    config = pm.get_project(project_id)
    if not config:
        return jsonify({'error': 'Project not found'}), 404

    scenes = config.get('scenes', [])
    if scene_index < 0 or scene_index >= len(scenes):
        return jsonify({'error': 'Scene not found'}), 404

    scene = scenes[scene_index]
    focus_points = scene.get('focus_points', [])
    if not focus_points:
        return jsonify({'error': 'No focus points configured'}), 400

    duration = float(scene.get('duration', 5.0) or 5.0)
    try:
        exprs = compile_focus_expressions(focus_points, duration, fps=30)
    except ValueError as e:
        return jsonify({'error': str(e)}), 400

    return jsonify({
        'ok': True,
        'expressions': exprs,
        'focus_points': focus_points,
        'duration': duration,
    })


@scenes_bp.route('/api/focus-presets', methods=['GET'])
def list_focus_presets():
    from services.focus_engine import get_focus_presets
    presets = get_focus_presets()
    return jsonify({
        'ok': True,
        'presets': {
            name: {'point_count': len(points), 'points': points}
            for name, points in presets.items()
        },
        'count': len(presets),
    })
