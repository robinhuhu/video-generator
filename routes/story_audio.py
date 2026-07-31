"""Full-length uploaded voiceover support for story-video projects."""
import os
import mimetypes

from flask import Blueprint, jsonify, request, send_file
from werkzeug.utils import secure_filename

# template_engine is imported for the shared route test fixture convention.
from routes.helpers import _auto_snapshot, _history_summary, _sync_scenes_to_timeline, pm, sanitize_obj, template_engine
from services.ffmpeg_utils import get_duration
from services.story_video_schema import normalize_story_video_config, validate_story_video_patch


story_audio_bp = Blueprint("story_audio", __name__)
_AUDIO_EXTENSIONS = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac", ".mp4", ".webm"}


def _story_audio(project):
    return normalize_story_video_config(project.get("story_video")).get("audio", {})


def _effective_duration(scenes):
    total = sum(float(scene.get("duration", 5) or 5) for scene in scenes)
    total -= sum(float(scene.get("transition_duration", 0.8) or 0.8) for scene in scenes[:-1])
    return max(0.0, total)


def _voiceover_edit_duration(audio):
    total = float(audio.get("voiceover_duration_sec", 0) or 0)
    start = float(audio.get("voiceover_trim_start_sec", 0) or 0)
    end = float(audio.get("voiceover_trim_end_sec", 0) or 0) or total
    return round(max(0.0, end - start), 2)


@story_audio_bp.route("/api/projects/<project_id>/story-video/audio", methods=["GET"])
def get_story_audio(project_id):
    project = pm.get_project(project_id)
    if not project:
        return jsonify({"error": "Project not found"}), 404
    audio = _story_audio(project)
    audio["uploaded"] = bool(audio.get("voiceover_path") and os.path.isfile(audio["voiceover_path"]))
    audio["voiceover_effective_duration_sec"] = _voiceover_edit_duration(audio)
    audio["timeline_duration_sec"] = round(_effective_duration([s for s in project.get("scenes", []) if s.get("story_scene_id")]), 2)
    return jsonify({"ok": True, "audio": audio})


@story_audio_bp.route("/api/projects/<project_id>/story-video/audio/voiceover/stream", methods=["GET"])
def stream_story_voiceover(project_id):
    project = pm.get_project(project_id)
    if not project:
        return jsonify({"error": "Project not found"}), 404
    path = _story_audio(project).get("voiceover_path", "")
    if not path or not os.path.isfile(path):
        return jsonify({"error": "配音文件不存在"}), 404
    mimetype = mimetypes.guess_type(path)[0] or "application/octet-stream"
    return send_file(path, mimetype=mimetype, conditional=True)


@story_audio_bp.route("/api/projects/<project_id>/story-video/audio/voiceover", methods=["POST"])
def upload_story_voiceover(project_id):
    project = pm.get_project(project_id)
    if not project:
        return jsonify({"error": "Project not found"}), 404
    upload = request.files.get("voiceover")
    if not upload or not upload.filename:
        return jsonify({"error": "请选择配音文件"}), 400
    filename = secure_filename(upload.filename)
    ext = os.path.splitext(filename)[1].lower()
    if not filename or ext not in _AUDIO_EXTENSIONS:
        return jsonify({"error": "仅支持 MP3、WAV、M4A、AAC、OGG、FLAC、MP4 或 WebM 配音文件"}), 400

    path = pm.save_uploaded_voiceover(project_id, filename, upload)
    duration = round(max(0.0, float(get_duration(path))), 2)
    story_video = normalize_story_video_config(project.get("story_video"))
    story_video["audio"].update({
        "voiceover_path": path,
        "voiceover_name": filename,
        "voiceover_duration_sec": duration,
        "voiceover_trim_start_sec": 0,
        "voiceover_trim_end_sec": 0,
        "voiceover_fade_in_sec": 0,
        "voiceover_fade_out_sec": 0,
    })
    story_video["render"]["voiceover_mode"] = "uploaded"
    _auto_snapshot(project_id, "story_voiceover_upload")
    updated = pm.update_project(project_id, {"story_video": validate_story_video_patch(story_video)})
    return jsonify({"ok": True, "audio": updated["story_video"]["audio"], "history": _history_summary(project_id)})


@story_audio_bp.route("/api/projects/<project_id>/story-video/audio", methods=["PUT"])
def update_story_audio(project_id):
    project = pm.get_project(project_id)
    if not project:
        return jsonify({"error": "Project not found"}), 404
    payload = sanitize_obj(request.get_json(silent=True) or {})
    allowed = {
        "fit_mode", "voiceover_offset_sec", "voiceover_volume", "voiceover_trim_start_sec",
        "voiceover_trim_end_sec", "voiceover_fade_in_sec", "voiceover_fade_out_sec",
    }
    story_video = normalize_story_video_config(project.get("story_video"))
    story_video["audio"].update({key: payload[key] for key in allowed if key in payload})
    try:
        story_video = validate_story_video_patch(story_video)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    _auto_snapshot(project_id, "story_voiceover_settings")
    updated = pm.update_project(project_id, {"story_video": story_video})
    return jsonify({"ok": True, "audio": updated["story_video"]["audio"], "history": _history_summary(project_id)})


@story_audio_bp.route("/api/projects/<project_id>/story-video/audio/fit", methods=["POST"])
def fit_story_to_voiceover(project_id):
    project = pm.get_project(project_id)
    if not project:
        return jsonify({"error": "Project not found"}), 404
    story_scenes = [scene for scene in project.get("scenes", []) if scene.get("story_scene_id")]
    audio = _story_audio(project)
    duration = _voiceover_edit_duration(audio)
    if not story_scenes or duration <= 0 or not os.path.isfile(audio.get("voiceover_path", "")):
        return jsonify({"error": "请先上传可用的整段配音，并确认分镜"}), 400
    transitions = sum(float(scene.get("transition_duration", 0.8) or 0.8) for scene in story_scenes[:-1])
    raw_total = sum(float(scene.get("duration", 5) or 5) for scene in story_scenes)
    target_raw = max(len(story_scenes) * 1.5, duration + transitions)
    if raw_total <= 0:
        return jsonify({"error": "分镜时长无效"}), 400
    scale = target_raw / raw_total
    adjusted = []
    for index, scene in enumerate(project.get("scenes", [])):
        if not scene.get("story_scene_id"):
            adjusted.append(scene)
            continue
        item = dict(scene)
        item["duration"] = round(max(1.5, float(item.get("duration", 5) or 5) * scale), 2)
        adjusted.append(item)
    # Correct rounding residue on the final story scene so the visible timeline
    # matches the uploaded narration rather than merely approximating it.
    actual = _effective_duration([s for s in adjusted if s.get("story_scene_id")])
    for item in reversed(adjusted):
        if item.get("story_scene_id"):
            item["duration"] = round(max(1.5, float(item["duration"]) + duration - actual), 2)
            break
    story_video = normalize_story_video_config(project.get("story_video"))
    story_video["audio"]["fit_mode"] = "fit_to_voiceover"
    _auto_snapshot(project_id, "story_voiceover_fit")
    updated = pm.update_project(project_id, {"scenes": adjusted, "story_video": validate_story_video_patch(story_video)})
    timeline_sync = _sync_scenes_to_timeline(project_id)
    return jsonify({"ok": True, "scenes": updated["scenes"], "timeline_sync": timeline_sync, "timeline_duration_sec": round(_effective_duration([s for s in adjusted if s.get("story_scene_id")]), 2), "history": _history_summary(project_id)})
