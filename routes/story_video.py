"""APIs for the copy-to-story-video workflow."""
from datetime import datetime

from flask import Blueprint, jsonify, request

# template_engine is imported for the shared route test fixture convention.
from routes.helpers import _auto_snapshot, _history_summary, _sync_scenes_to_timeline, pm, sanitize_obj, template_engine
from services.storyboard_planner import plan_storyboard
from services.story_video_schema import (
    STORY_VIDEO_SCHEMA_VERSION,
    STYLE_PRESETS,
    SUPPORTED_PLATFORMS,
    SUPPORTED_RATIOS,
    SUPPORTED_WORKFLOW_STAGES,
    normalize_story_video_config,
    validate_story_video_patch,
)


story_video_bp = Blueprint("story_video", __name__)


def _style_name(style_id):
    style = next((item for item in STYLE_PRESETS if item["id"] == style_id), None)
    return style["name"] if style else "手绘日记漫画"


def _merge_nested(base, patch):
    result = dict(base or {})
    for key, value in (patch or {}).items():
        result[key] = _merge_nested(result.get(key), value) if isinstance(value, dict) and isinstance(result.get(key), dict) else value
    return result


def _validate_storyboard_scenes(value):
    if not isinstance(value, list) or not value:
        raise ValueError("storyboard.scenes must be a non-empty array")
    if len(value) > 30:
        raise ValueError("storyboard.scenes cannot exceed 30 items")
    scenes, seen_ids = [], set()
    for index, item in enumerate(value, start=1):
        if not isinstance(item, dict):
            raise ValueError("each storyboard scene must be an object")
        scene_id = str(item.get("id", "")).strip()
        caption = str(item.get("caption", "")).strip()
        narration = str(item.get("narration", "")).strip()
        if not scene_id or scene_id in seen_ids:
            raise ValueError("each storyboard scene requires a unique id")
        if not caption or not narration:
            raise ValueError("each storyboard scene requires caption and narration")
        try:
            duration = float(item.get("duration", 0))
        except (TypeError, ValueError):
            duration = 0
        if not 1.5 <= duration <= 20:
            raise ValueError("scene duration must be between 1.5 and 20 seconds")
        seen_ids.add(scene_id)
        scenes.append({
            "id": scene_id, "order": index,
            "source_text": str(item.get("source_text", narration)).strip(),
            "caption": caption, "narration": narration,
            "visual_prompt": str(item.get("visual_prompt", "")).strip(),
            "visual_hint": str(item.get("visual_hint", "")).strip(),
            "duration": round(duration, 2),
            "shot": str(item.get("shot", "story_beat")).strip() or "story_beat",
        })
    return scenes


def _apply_storyboard(project_id, project, patch, storyboard_scenes):
    story_video = validate_story_video_patch(_merge_nested(normalize_story_video_config(project.get("story_video")), patch))
    previous_by_story_id = {str(item.get("story_scene_id", "")): item for item in (project.get("scenes", []) or []) if item.get("story_scene_id")}
    legacy_scenes = [item for item in (project.get("scenes", []) or []) if not item.get("story_scene_id")]
    generated_scenes = []
    for item in storyboard_scenes:
        previous = previous_by_story_id.get(item["id"], {})
        generated_scenes.append({
            "story_scene_id": item["id"], "story_source_text": item["source_text"],
            # ``script`` remains the compatibility field used by the shared
            # TTS pipeline.  It must contain narration, not the (usually
            # shorter) on-screen caption.
            "caption": item["caption"], "script": item["narration"], "narration": item["narration"],
            "visual_prompt": item["visual_prompt"], "visual_hint": item["visual_hint"], "shot": item["shot"],
            "duration": item["duration"], "image": previous.get("image", ""),
            "fallback_image": previous.get("fallback_image", previous.get("image", "")),
            "ken_burns": previous.get("ken_burns", "zoom_in_center"),
            "transition": previous.get("transition", "fade"), "transition_duration": previous.get("transition_duration", 0.8),
            "visual_mode": previous.get("visual_mode", "static"), "i2v_status": previous.get("i2v_status", "idle"),
            "i2v_candidates": previous.get("i2v_candidates", []), "i2v_selected": previous.get("i2v_selected", ""),
        })
    storyboard = story_video["storyboard"]
    storyboard["version"] = int(storyboard.get("version", 0)) + 1
    storyboard["scene_ids"] = [item["id"] for item in storyboard_scenes]
    storyboard["generated_at"] = datetime.now().isoformat()
    storyboard["confirmed_at"] = datetime.now().isoformat()
    story_video["workflow_stage"] = "storyboard"
    _auto_snapshot(project_id, "storyboard_apply")
    updated = pm.update_project(
        project_id,
        {
            "story_video": story_video,
            "scenes": legacy_scenes + generated_scenes,
            "video_title": story_video["source"].get("title", ""),
        },
    )
    return updated, _sync_scenes_to_timeline(project_id)


@story_video_bp.route("/api/story-video/meta", methods=["GET"])
def story_video_meta():
    return jsonify(
        {
            "schema_version": STORY_VIDEO_SCHEMA_VERSION,
            "styles": STYLE_PRESETS,
            "platforms": sorted(SUPPORTED_PLATFORMS),
            "ratios": sorted(SUPPORTED_RATIOS),
            "workflow_stages": sorted(SUPPORTED_WORKFLOW_STAGES),
            "capabilities": {
                "storyboard_generation": True,
                "image_generation": True,
                "image_editor": True,
                "video_render": True,
                "uploaded_voiceover": True,
                "publish_package": True,
            },
        }
    )


@story_video_bp.route("/api/projects/<project_id>/story-video", methods=["GET"])
def get_story_video_config(project_id):
    project = pm.get_project(project_id)
    if not project:
        return jsonify({"error": "Project not found"}), 404
    return jsonify({"ok": True, "story_video": normalize_story_video_config(project.get("story_video"))})


@story_video_bp.route("/api/projects/<project_id>/story-video", methods=["PUT"])
def update_story_video_config(project_id):
    project = pm.get_project(project_id)
    if not project:
        return jsonify({"error": "Project not found"}), 404
    payload = sanitize_obj(request.get_json(silent=True) or {})
    patch = payload.get("story_video", payload)
    try:
        merged = normalize_story_video_config(project.get("story_video"))
        for key, value in patch.items():
            if isinstance(value, dict) and isinstance(merged.get(key), dict):
                merged[key].update(value)
            else:
                merged[key] = value
        story_video = validate_story_video_patch(merged)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    _auto_snapshot(project_id, "story_video_config_update")
    updated = pm.update_project(project_id, {"story_video": story_video})
    return jsonify(
        {
            "ok": True,
            "story_video": updated["story_video"],
            "history": _history_summary(project_id),
        }
    )


@story_video_bp.route("/api/projects/<project_id>/story-video/storyboard/plan", methods=["POST"])
def create_storyboard_plan(project_id):
    project = pm.get_project(project_id)
    if not project:
        return jsonify({"error": "Project not found"}), 404
    payload = sanitize_obj(request.get_json(silent=True) or {})
    try:
        story_video = validate_story_video_patch(_merge_nested(normalize_story_video_config(project.get("story_video")), payload.get("story_video", payload)))
        source = story_video["source"]
        plan = plan_storyboard(source["copy"], source["title"], _style_name(story_video["visual"]["style_preset_id"]), source["target_duration_sec"])
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify({"ok": True, "story_video": story_video, "storyboard": plan})


@story_video_bp.route("/api/projects/<project_id>/story-video/storyboard/apply", methods=["POST"])
def apply_storyboard(project_id):
    project = pm.get_project(project_id)
    if not project:
        return jsonify({"error": "Project not found"}), 404
    payload = sanitize_obj(request.get_json(silent=True) or {})
    try:
        storyboard_scenes = _validate_storyboard_scenes(payload.get("scenes"))
        updated, timeline_sync = _apply_storyboard(project_id, project, payload.get("story_video", {}), storyboard_scenes)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify({"ok": True, "project": updated, "scene_count": len(storyboard_scenes), "timeline_sync": timeline_sync, "history": _history_summary(project_id)})


@story_video_bp.route("/api/projects/<project_id>/story-video/storyboard", methods=["GET"])
def export_storyboard(project_id):
    project = pm.get_project(project_id)
    if not project:
        return jsonify({"error": "Project not found"}), 404
    scenes = []
    for scene in project.get("scenes", []) or []:
        if scene.get("story_scene_id"):
            scenes.append({
                "id": scene["story_scene_id"], "source_text": scene.get("story_source_text", ""),
                "caption": scene.get("caption", scene.get("script", "")), "narration": scene.get("narration", scene.get("script", "")),
                "visual_prompt": scene.get("visual_prompt", ""), "visual_hint": scene.get("visual_hint", ""),
                "duration": scene.get("duration", 5), "shot": scene.get("shot", "story_beat"),
            })
    return jsonify({"ok": True, "schema_version": 1, "story_video": project["story_video"], "scenes": scenes})


@story_video_bp.route("/api/projects/<project_id>/story-video/storyboard/import", methods=["POST"])
def import_storyboard(project_id):
    project = pm.get_project(project_id)
    if not project:
        return jsonify({"error": "Project not found"}), 404
    payload = sanitize_obj(request.get_json(silent=True) or {})
    try:
        storyboard_scenes = _validate_storyboard_scenes(payload.get("scenes"))
        updated, timeline_sync = _apply_storyboard(project_id, project, payload.get("story_video", {}), storyboard_scenes)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify({"ok": True, "project": updated, "timeline_sync": timeline_sync, "history": _history_summary(project_id)})
