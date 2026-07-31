"""Story-video render presets built on the shared generation queue."""
import os
from urllib.parse import quote

from flask import Blueprint, jsonify, request, send_file

from routes.generation import generate_video, generation_status
from routes.helpers import pm, sanitize_obj, sanitize_text, template_engine
from services.story_video_schema import normalize_story_video_config, validate_story_video_patch


story_render_bp = Blueprint("story_render", __name__)


def _story_outputs(project_id):
    preview = pm.get_story_preview_output_path(project_id)
    final = pm.get_story_final_output_path(project_id)
    return {
        "preview": {
            "path": preview,
            "exists": os.path.isfile(preview),
            "resolution": [720, 1280],
            "url": f"/api/video-file?path={quote(preview)}" if os.path.isfile(preview) else "",
        },
        "final": {
            "path": final,
            "exists": os.path.isfile(final),
            "resolution": [1080, 1920],
            "url": f"/api/video-file?path={quote(final)}" if os.path.isfile(final) else "",
        },
    }


@story_render_bp.route("/api/projects/<project_id>/story-video/render", methods=["POST"])
def render_story_video(project_id):
    project = pm.get_project(project_id)
    if not project:
        return jsonify({"error": "Project not found"}), 404
    payload = sanitize_obj(request.get_json(silent=True) or {})
    mode = sanitize_text(payload.get("mode", "preview")).strip().lower()
    if mode not in {"preview", "final"}:
        return jsonify({"error": "mode must be preview or final"}), 400
    story_scenes = [scene for scene in (project.get("scenes", []) or []) if scene.get("story_scene_id")]
    if not story_scenes:
        return jsonify({"error": "请先确认文案分镜"}), 400
    missing = [index + 1 for index, scene in enumerate(story_scenes) if not scene.get("image") or not os.path.isfile(scene.get("image", ""))]
    if missing:
        return jsonify({"error": f"请先为分镜选择图片：{', '.join(map(str, missing))}", "missing_scene_numbers": missing}), 400

    include_voiceover = bool(payload.get("include_voiceover", False))
    include_captions = bool(payload.get("include_captions", False))
    story_audio = project.get("story_video", {}).get("audio", {}) or {}
    has_uploaded_voiceover = bool(story_audio.get("voiceover_path") and os.path.isfile(story_audio["voiceover_path"]))
    # A full upload replaces TTS.  Captions must still request the subtitle
    # pass, otherwise an uploaded-voiceover render would silently reuse a
    # stale subtitle file or emit none at all.
    rerender_scope = "full" if include_voiceover and not has_uploaded_voiceover else (
        "subtitles_only" if include_captions else "visual_only"
    )
    story_video = normalize_story_video_config(project.get("story_video"))
    previous_stage = story_video["workflow_stage"]
    story_video["workflow_stage"] = "render_final" if mode == "final" else "render_preview"
    pm.update_project(project_id, {"story_video": validate_story_video_patch(story_video)})
    options = {
        "output_variant": "story_preview" if mode == "preview" else "story_final",
        "render_profile": "draft" if mode == "preview" else "publish",
        "enable_subtitles": include_captions,
        "rerender_scope": rerender_scope,
        "include_uploaded_voiceover": include_voiceover,
        "partial_render_mode": "force_full",
        "partial_render_selected_only": False,
        "video_title": project.get("story_video", {}).get("source", {}).get("title", project.get("video_title", "")),
        "subtitle_style": project.get("subtitle_style", "default"),
        "subtitle_font": project.get("subtitle_font", "yahei"),
        "font_size": project.get("font_size", 56),
        "margin_l": project.get("margin_l", 40),
        "margin_v": project.get("margin_v", 180),
    }
    response = generate_video(project_id, req=options)
    if isinstance(response, tuple):
        # Preflight/queue rejection did not start a story render; keep the
        # previous durable state instead of presenting a false render stage.
        story_video["workflow_stage"] = previous_stage
        pm.update_project(project_id, {"story_video": validate_story_video_patch(story_video)})
        return response
    response.status_code = 202 if response.status_code == 200 else response.status_code
    return response


@story_render_bp.route("/api/projects/<project_id>/story-video/render/status", methods=["GET"])
def story_render_status(project_id):
    if not pm.get_project(project_id):
        return jsonify({"error": "Project not found"}), 404
    status = generation_status.get(project_id, {})
    return jsonify({"ok": True, "status": status, "outputs": _story_outputs(project_id)})


@story_render_bp.route("/api/projects/<project_id>/story-video/render/<mode>/download", methods=["GET"])
def download_story_render(project_id, mode):
    if mode not in {"preview", "final"}:
        return jsonify({"error": "mode must be preview or final"}), 400
    output = pm.get_story_preview_output_path(project_id) if mode == "preview" else pm.get_story_final_output_path(project_id)
    if not os.path.isfile(output):
        return jsonify({"error": "Video not generated yet"}), 404
    return send_file(output, mimetype="video/mp4", as_attachment=True, download_name=f"story_{mode}_{project_id}.mp4")
