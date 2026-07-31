"""Image candidate APIs for story-video scenes."""
from datetime import datetime
import os
import uuid

from flask import Blueprint, jsonify, request

from routes.helpers import _auto_snapshot, _history_summary, _sync_scenes_to_timeline, pm, sanitize_obj, template_engine
from services.image_generation import ImageGenerationError, image_job_manager, provider_meta
from services.story_video_schema import normalize_story_video_config, validate_story_video_patch


story_images_bp = Blueprint("story_images", __name__)


def _story_scene(project, scene_id):
    scenes = project.get("scenes", []) or []
    index = next((i for i, scene in enumerate(scenes) if scene.get("story_scene_id") == scene_id), -1)
    if index < 0:
        raise ValueError("Storyboard scene not found")
    return scenes, index


def _workflow_after_image_update(project, scenes):
    """Return the next durable workflow stage after an image selection."""
    story_scenes = [scene for scene in scenes if scene.get("story_scene_id")]
    if story_scenes and all(scene.get("image") and os.path.isfile(scene["image"]) for scene in story_scenes):
        return "render_preview"
    return "image_review"


@story_images_bp.route("/api/story-video/image-providers", methods=["GET"])
def image_providers():
    return jsonify({"ok": True, "providers": provider_meta()})


@story_images_bp.route("/api/projects/<project_id>/story-video/image-jobs", methods=["GET"])
def list_image_jobs(project_id):
    project = pm.get_project(project_id)
    if not project:
        return jsonify({"error": "Project not found"}), 404
    jobs = project.get("story_video", {}).get("jobs", []) or []
    return jsonify({"ok": True, "jobs": [item for item in jobs if item.get("type") == "image_generation"]})


@story_images_bp.route("/api/projects/<project_id>/story-video/image-jobs/<job_id>", methods=["GET"])
def get_image_job(project_id, job_id):
    project = pm.get_project(project_id)
    if not project:
        return jsonify({"error": "Project not found"}), 404
    job = next((item for item in project.get("story_video", {}).get("jobs", []) if item.get("id") == job_id and item.get("type") == "image_generation"), None)
    if not job:
        return jsonify({"error": "Image job not found"}), 404
    return jsonify({"ok": True, "job": job})


@story_images_bp.route("/api/projects/<project_id>/story-video/image-jobs", methods=["POST"])
def create_image_job(project_id):
    project = pm.get_project(project_id)
    if not project:
        return jsonify({"error": "Project not found"}), 404
    payload = sanitize_obj(request.get_json(silent=True) or {})
    all_scene_ids = [scene.get("story_scene_id") for scene in (project.get("scenes", []) or []) if scene.get("story_scene_id")]
    incoming_ids = payload.get("scene_ids", all_scene_ids)
    if not isinstance(incoming_ids, list):
        return jsonify({"error": "scene_ids must be an array"}), 400
    scene_ids = [str(item) for item in incoming_ids if str(item) in all_scene_ids]
    if not scene_ids:
        return jsonify({"error": "Please select at least one storyboard scene"}), 400
    try:
        candidate_count = int(payload.get("candidate_count", 2))
    except (TypeError, ValueError):
        candidate_count = 0
    if not 1 <= candidate_count <= 4:
        return jsonify({"error": "candidate_count must be between 1 and 4"}), 400
    provider = str(payload.get("provider", "demo_placeholder"))
    provider_config = payload.get("provider_config", {}) or {}
    if not isinstance(provider_config, dict):
        return jsonify({"error": "provider_config must be an object"}), 400
    try:
        _auto_snapshot(project_id, "image_generation_start")
        story_video = normalize_story_video_config(project.get("story_video"))
        story_video["workflow_stage"] = "image_generation"
        pm.update_project(project_id, {"story_video": validate_story_video_patch(story_video)})
        job = image_job_manager.start(pm, project_id, scene_ids, candidate_count, provider, provider_config)
    except ImageGenerationError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify({"ok": True, "job": job, "history": _history_summary(project_id)}), 202


@story_images_bp.route("/api/projects/<project_id>/story-video/scenes/<scene_id>/image/upload", methods=["POST"])
def upload_story_scene_image(project_id, scene_id):
    project = pm.get_project(project_id)
    if not project:
        return jsonify({"error": "Project not found"}), 404
    image_file = request.files.get("image")
    if not image_file or not image_file.filename:
        return jsonify({"error": "image file is required"}), 400
    try:
        scenes, scene_index = _story_scene(project, scene_id)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 404
    _auto_snapshot(project_id, "story_image_upload")
    path = pm.save_uploaded_image(project_id, image_file.filename, image_file)
    scene = scenes[scene_index]
    candidate = {
        "id": f"upload_{uuid.uuid4().hex[:10]}", "path": path, "provider": "upload", "kind": "upload",
        "status": "ready", "created_at": datetime.now().isoformat(), "prompt": scene.get("visual_prompt", ""),
    }
    scene["image_candidates"] = list(scene.get("image_candidates", []) or []) + [candidate]
    scene["image"] = path
    scene["fallback_image"] = path
    scene["image_selected_candidate"] = candidate["id"]
    scenes[scene_index] = scene
    story_video = normalize_story_video_config(project.get("story_video"))
    story_video["workflow_stage"] = _workflow_after_image_update(project, scenes)
    updated = pm.update_project(project_id, {"scenes": scenes, "story_video": validate_story_video_patch(story_video)})
    timeline_sync = _sync_scenes_to_timeline(project_id)
    return jsonify({"ok": True, "candidate": candidate, "scene": updated["scenes"][scene_index], "timeline_sync": timeline_sync, "history": _history_summary(project_id)}), 201


@story_images_bp.route("/api/projects/<project_id>/story-video/scenes/<scene_id>/image/select", methods=["POST"])
def select_story_scene_image(project_id, scene_id):
    project = pm.get_project(project_id)
    if not project:
        return jsonify({"error": "Project not found"}), 404
    payload = sanitize_obj(request.get_json(silent=True) or {})
    candidate_id = str(payload.get("candidate_id", "")).strip()
    try:
        scenes, scene_index = _story_scene(project, scene_id)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 404
    scene = scenes[scene_index]
    candidate = next((item for item in (scene.get("image_candidates", []) or []) if item.get("id") == candidate_id and item.get("status") == "ready"), None)
    if not candidate:
        return jsonify({"error": "Image candidate not found"}), 404
    if not os.path.isfile(candidate.get("path", "")):
        return jsonify({"error": "Image candidate file is missing"}), 409
    _auto_snapshot(project_id, "story_image_select")
    scene["image"] = candidate["path"]
    scene["fallback_image"] = candidate["path"]
    scene["image_selected_candidate"] = candidate_id
    scenes[scene_index] = scene
    story_video = normalize_story_video_config(project.get("story_video"))
    story_video["workflow_stage"] = _workflow_after_image_update(project, scenes)
    updated = pm.update_project(project_id, {"scenes": scenes, "story_video": validate_story_video_patch(story_video)})
    timeline_sync = _sync_scenes_to_timeline(project_id)
    return jsonify({"ok": True, "scene": updated["scenes"][scene_index], "candidate": candidate, "timeline_sync": timeline_sync, "history": _history_summary(project_id)})
