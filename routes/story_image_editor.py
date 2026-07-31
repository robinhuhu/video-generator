"""Non-destructive image editing APIs for story-video scenes."""
from flask import Blueprint, jsonify, request

from routes.helpers import _auto_snapshot, _history_summary, _sync_scenes_to_timeline, pm, sanitize_obj, template_engine
from services.image_transform import normalize_image_transform, validate_image_transform


story_image_editor_bp = Blueprint("story_image_editor", __name__)


def _find_scene(project, scene_id):
    scenes = project.get("scenes", []) or []
    index = next((i for i, scene in enumerate(scenes) if scene.get("story_scene_id") == scene_id), -1)
    if index < 0:
        raise ValueError("Storyboard scene not found")
    return scenes, index


@story_image_editor_bp.route("/api/projects/<project_id>/story-video/scenes/<scene_id>/image-transform", methods=["GET"])
def get_image_transform(project_id, scene_id):
    project = pm.get_project(project_id)
    if not project:
        return jsonify({"error": "Project not found"}), 404
    try:
        scenes, index = _find_scene(project, scene_id)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 404
    scene = scenes[index]
    return jsonify({"ok": True, "scene_id": scene_id, "image": scene.get("image", ""), "image_transform": normalize_image_transform(scene.get("image_transform"))})


@story_image_editor_bp.route("/api/projects/<project_id>/story-video/scenes/<scene_id>/image-transform", methods=["PUT"])
def update_image_transform(project_id, scene_id):
    project = pm.get_project(project_id)
    if not project:
        return jsonify({"error": "Project not found"}), 404
    payload = sanitize_obj(request.get_json(silent=True) or {})
    patch = payload.get("image_transform", payload)
    try:
        scenes, index = _find_scene(project, scene_id)
        current = normalize_image_transform(scenes[index].get("image_transform"))
        current.update(patch)
        image_transform = validate_image_transform(current)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    _auto_snapshot(project_id, "story_image_transform")
    scenes[index]["image_transform"] = image_transform
    updated = pm.update_project(project_id, {"scenes": scenes})
    timeline_sync = _sync_scenes_to_timeline(project_id)
    return jsonify({"ok": True, "scene": updated["scenes"][index], "image_transform": image_transform, "timeline_sync": timeline_sync, "history": _history_summary(project_id)})
