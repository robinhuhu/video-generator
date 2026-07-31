"""
Shared state, constants, and helper functions for route handlers.
Extracted from the original monolithic app.py.
"""

__all__ = [
    # Shared instances
    "pm", "template_engine", "generation_status",
    # Constants
    "SUBTITLE_STYLE_PRESETS", "FONT_PRESETS", "STYLE_PACKS", "SHORT_VIDEO_EFFECT_PRESETS",
    "refresh_resource_libraries", "list_music_library", "list_font_library",
    # Service re-exports (used directly in route handlers)
    "sanitize_text", "sanitize_obj", "looks_mojibake", "collect_text_issues",
    "ensure_i2v_defaults", "generate_i2v_candidates", "clear_scene_candidates", "get_motion_presets",
    "infer_i2v_route", "apply_i2v_route",
    "get_available_transitions", "get_available_ken_burns", "compose_video",
    "synthesize_speech", "synthesize_multi_role_speech", "probe_speech_duration_ms", "get_available_voices", "CHINESE_VOICES",
    "generate_multi_scene_ass", "get_ass_header",
    "validate_template_payload", "validate_template_refs_payload",
    "recommend_scene_durations", "apply_recommended_durations",
    "validate_ducking_config", "resolve_ducking_config", "estimate_speech_segments",
    "normalize_render_profile", "RENDER_PROFILES",
    "run_preflight_checks", "run_post_generation_checks",
    "generate_text_card",
    # Helper functions
    "_resolve_font_preset",
    "_normalize_intro_outro_vars",
    "_quality_report_path",
    "_resolve_subtitle_style",
    "_auto_snapshot",
    "_history_summary",
    "_compute_scene_render_signatures",
    "_compute_changed_scene_indices",
    "_quality_score_from_checks",
    "_make_generation_stages",
    "_set_generation_stage",
    "_init_generation_queues",
    "_update_generation_queue",
    "_changed_fields",
    "_timeline_track_key",
    "_timeline_item_key",
    "_append_timeline_item",
    "_find_timeline_item",
    "_compute_video_track_end",
    "_resolve_scene_selected_video",
    "_ensure_scene_i2v_ready",
    "_sync_scenes_to_timeline",
    "_resolve_asset_path",
    "_build_scenes_from_timeline",
    "_scene_time_overlap",
    "_apply_timeline_audio_to_scenes",
    "_timeline_subtitle_events",
    "_ms_to_ass_time_local",
    "_generate_timeline_subtitle_ass",
    "_parse_storyboard",
    "_split_storyboard_part",
    "_extract_storyboard_options",
    "_looks_like_storyboard_image_ref",
    "_is_text_card_ref",
    "_scan_image_dirs",
    "_match_image",
    "_suggest_image_candidates",
    "_default_script_for_scene",
    "_generate_video_worker",
]
import os
import re
import glob
import json
import hashlib
import shutil
import copy
import threading
import uuid
import difflib
from pathlib import Path
from datetime import datetime

from services.text_card import generate_text_card

from services.project_manager import ProjectManager
from services.tts_engine import (
    synthesize_speech,
    synthesize_multi_role_speech,
    probe_speech_duration_ms,
    get_available_voices,
    CHINESE_VOICES,
)
from services.subtitle_engine import generate_multi_scene_ass, get_ass_header
from services.video_engine import (
    compose_video,
    get_available_transitions,
    get_available_ken_burns,
)
from services.template_engine import TemplateEngine
from services.config_schema import validate_template_payload, validate_template_refs_payload
from services.pacing_engine import recommend_scene_durations, apply_recommended_durations
from services.audio_ducking import (
    validate_ducking_config,
    resolve_ducking_config,
    estimate_speech_segments,
)
from services.text_sanitizer import sanitize_text, sanitize_obj, looks_mojibake, collect_text_issues
from services.render_profiles import normalize_render_profile, RENDER_PROFILES
from services.ffmpeg_utils import find_ffmpeg, run_ffmpeg
from services.quality_gate import run_preflight_checks, run_post_generation_checks
from services.story_video_schema import normalize_story_video_config, validate_story_video_patch
from services.i2v_engine import (
    ensure_i2v_defaults,
    generate_candidates as generate_i2v_candidates,
    clear_scene_candidates,
    get_motion_presets,
    infer_i2v_route,
    apply_i2v_route,
)

# ===================== Shared instances =====================
pm = ProjectManager()
template_engine = TemplateEngine()
generation_status = {}

SUBTITLE_STYLE_PRESETS = {
    "default": {
        "font_name": "Microsoft YaHei",
        "primary_color": "FFFFFF",
        "highlight_color": "00D4FF",
        "outline_size": 3,
        "shadow_size": 1,
    },
    "lively": {
        "font_name": "YouYuan",
        "primary_color": "FFFFFF",
        "highlight_color": "00A5FF",
        "outline_size": 4,
        "shadow_size": 2,
    },
    "clean": {
        "font_name": "Microsoft YaHei",
        "primary_color": "FFFFFF",
        "highlight_color": "66CCFF",
        "outline_size": 2,
        "shadow_size": 0,
    },
    "impact": {
        "font_name": "Microsoft YaHei",
        "primary_color": "FFFFFF",
        "highlight_color": "00A5FF",
        "outline_size": 5,
        "shadow_size": 2,
    },
}

FONT_PRESETS = {
    "yahei": {
        "label": "微软雅黑",
        "font_name": "Microsoft YaHei",
        "font_path": r"C:\Windows\Fonts\msyh.ttc",
    },
    "deng": {
        "label": "等线",
        "font_name": "DengXian",
        "font_path": r"C:\Windows\Fonts\Deng.ttf",
    },
    "hei": {
        "label": "黑体",
        "font_name": "SimHei",
        "font_path": r"C:\Windows\Fonts\simhei.ttf",
    },
    "song": {
        "label": "宋体",
        "font_name": "SimSun",
        "font_path": r"C:\Windows\Fonts\simsun.ttc",
    },
}

STYLE_PACKS = {
    "cinematic_story": {
        "name": "Cinematic Story",
        "description": "平滑转场、叙事字幕、适中节奏",
        "template_refs": {
            "subtitle": "subtitle_cn_karaoke_v1",
            "transition": "transition_smooth_story_v1",
            "pacing": "pacing_balanced_v1",
        },
        "scene_defaults": {
            "transition": "fade",
            "transition_duration": 0.8,
            "ken_burns": "zoom_in_center",
        },
        "project_defaults": {
            "render_profile": "publish",
            "subtitle_style": "default",
            "subtitle_font": "yahei",
            "bgm_volume": 0.15,
        },
    },
    "social_snappy": {
        "name": "Social Snappy",
        "description": "节奏更快，转场更活跃，适合短视频分发",
        "template_refs": {
            "subtitle": "subtitle_cn_karaoke_v1",
            "transition": "transition_smooth_story_v1",
            "pacing": "pacing_balanced_v1",
        },
        "scene_defaults": {
            "transition": "slideup",
            "transition_duration": 0.5,
            "ken_burns": "zoom_in_center",
        },
        "project_defaults": {
            "render_profile": "draft",
            "subtitle_style": "lively",
            "subtitle_font": "deng",
            "bgm_volume": 0.12,
        },
    },
    "douyin_impact": {
        "name": "Douyin Impact",
        "description": "抖音风节奏：更快镜头切换、强字幕对比、更明显的人声优先",
        "template_refs": {
            "subtitle": "subtitle_cn_karaoke_v1",
            "transition": "transition_smooth_story_v1",
            "pacing": "pacing_balanced_v1",
        },
        "scene_defaults": {
            "transition": "smoothup",
            "transition_duration": 0.4,
            "ken_burns": "zoom_in_center",
        },
        "project_defaults": {
            "render_profile": "draft",
            "subtitle_style": "impact",
            "subtitle_font": "deng",
            "bgm_volume": 0.12,
            "subtitle_char_limit": 44,
            "ducking_config": {
                "enabled": True,
                "ducking_db": -16.0,
                "threshold_db": -30.0,
                "attack_ms": 80,
                "release_ms": 220,
                "ratio": 7.0,
            },
        },
    },
    "news_report": {
        "name": "News Report",
        "description": "资讯解说风：焦点跟随、章节标记、新闻页眉",
        "template_refs": {
            "subtitle": "subtitle_cn_karaoke_v1",
            "transition": "transition_smooth_story_v1",
            "pacing": "pacing_balanced_v1",
        },
        "scene_defaults": {
            "transition": "dissolve",
            "transition_duration": 0.5,
            "ken_burns": "focus_follow",
        },
        "project_defaults": {
            "render_profile": "publish",
            "subtitle_style": "clean",
            "subtitle_font": "yahei",
            "bgm_volume": 0.10,
            "overlays": [
                {"type": "news_header", "brand": "AI Daily", "show_date": True},
            ],
        },
    },
}

SHORT_VIDEO_EFFECT_PRESETS = {
    "medium": {
        "transition_cycle": ["fade", "dissolve", "smoothup", "slideup", "radial", "wipeup"],
        "transition_duration_cycle": [0.45, 0.4, 0.35, 0.4, 0.35, 0.45],
        "ken_burns_cycle": ["zoom_in_center", "pan_left_to_right", "zoom_out_center", "pan_right_to_left", "pan_up_to_down"],
        "i2v_motion_cycle": ["slow_push", "subject_breathing", "ambient_flow", "dramatic_parallax", "pan_left", "pan_right"],
    },
    "aggressive": {
        "transition_cycle": ["dissolve", "smoothup", "slideup", "radial", "wipeup", "circleopen"],
        "transition_duration_cycle": [0.32, 0.28, 0.25, 0.3, 0.26, 0.3],
        "ken_burns_cycle": ["pan_left_to_right", "zoom_in_center", "pan_right_to_left", "zoom_out_center", "pan_up_to_down"],
        "i2v_motion_cycle": ["dramatic_parallax", "ambient_flow", "subject_breathing", "slow_push", "pan_left", "pan_right"],
    },
}

GENERATION_STAGE_META = [
    {"key": "prepare", "label": "准备"},
    {"key": "tts", "label": "配音"},
    {"key": "subtitles", "label": "字幕"},
    {"key": "compose", "label": "合成"},
    {"key": "quality", "label": "质检"},
    {"key": "done", "label": "完成"},
]


def _make_generation_stages(active_key: str = "prepare", state: str = "running"):
    stages = []
    reached_active = False
    for item in GENERATION_STAGE_META:
        key = item["key"]
        stage_state = "pending"
        if state == "error":
            if key == active_key:
                stage_state = "error"
                reached_active = True
            elif not reached_active:
                stage_state = "done"
            else:
                stage_state = "pending"
        else:
            if key == active_key:
                stage_state = "done" if state == "done" else "active"
                reached_active = True
            elif not reached_active:
                stage_state = "done"
            else:
                stage_state = "pending"
        stages.append({"key": key, "label": item["label"], "state": stage_state})
    return stages


def _set_generation_stage(status: dict, stage_key: str, progress: int, message: str):
    status["progress"] = max(0, min(100, int(progress)))
    status["message"] = message
    status["stage"] = stage_key
    status["stages"] = _make_generation_stages(stage_key, "running")
    logs = status.setdefault("logs", [])
    if not logs or logs[-1].get("message") != message:
        logs.append({
            "stage": stage_key,
            "message": message,
        })
        if len(logs) > 12:
            del logs[:-12]


def _init_generation_queues(status: dict, queues: list):
    status["queues"] = [
        {
            "key": str(item.get("key", "")),
            "label": str(item.get("label", "")),
            "total": max(0, int(item.get("total", 0) or 0)),
            "done": 0,
            "active": "",
            "state": "pending",
        }
        for item in (queues or [])
    ]


def _update_generation_queue(status: dict, queue_key: str, *, done=None, active=None, state=None):
    queues = status.setdefault("queues", [])
    for item in queues:
        if item.get("key") != queue_key:
            continue
        if done is not None:
            item["done"] = max(0, min(int(done), int(item.get("total", 0) or 0)))
        if active is not None:
            item["active"] = str(active or "")
        if state is not None:
            item["state"] = str(state)
        return item
    return None

RESOURCE_ROOT = Path(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))) / "resource"
SONG_LIBRARY_DIR = RESOURCE_ROOT / "songs"
FONT_LIBRARY_DIR = RESOURCE_ROOT / "fonts"
MUSIC_LIBRARY = []
FONT_LIBRARY = []


def _library_key(prefix: str, file_path: Path) -> str:
    stem = re.sub(r"[^a-z0-9]+", "_", file_path.stem.lower()).strip("_") or "asset"
    return f"{prefix}_{stem}"


def refresh_resource_libraries() -> dict:
    global MUSIC_LIBRARY, FONT_LIBRARY
    SONG_LIBRARY_DIR.mkdir(parents=True, exist_ok=True)
    FONT_LIBRARY_DIR.mkdir(parents=True, exist_ok=True)

    music_exts = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac"}
    songs = []
    for p in SONG_LIBRARY_DIR.rglob("*"):
        if not p.is_file() or p.suffix.lower() not in music_exts:
            continue
        songs.append(
            {
                "id": _library_key("song", p),
                "name": p.name,
                "path": str(p.resolve()),
                "size_bytes": int(p.stat().st_size),
            }
        )
    songs.sort(key=lambda x: x["name"].lower())
    MUSIC_LIBRARY = songs

    font_exts = {".ttf", ".otf", ".ttc", ".otc"}
    fonts = []
    for p in FONT_LIBRARY_DIR.rglob("*"):
        if not p.is_file() or p.suffix.lower() not in font_exts:
            continue
        font_id = _library_key("font", p)
        preset_key = f"lib_{font_id}"
        FONT_PRESETS[preset_key] = {
            "label": f"库字体 · {p.stem}",
            "font_name": p.stem,
            "font_path": str(p.resolve()),
        }
        fonts.append(
            {
                "id": preset_key,
                "name": p.stem,
                "filename": p.name,
                "path": str(p.resolve()),
            }
        )
    fonts.sort(key=lambda x: x["name"].lower())
    FONT_LIBRARY = fonts

    return {"songs": len(MUSIC_LIBRARY), "fonts": len(FONT_LIBRARY)}


def list_music_library() -> list:
    refresh_resource_libraries()
    return copy.deepcopy(MUSIC_LIBRARY)


def list_font_library() -> list:
    refresh_resource_libraries()
    return copy.deepcopy(FONT_LIBRARY)


def _resolve_font_preset(font_key: str) -> dict:
    refresh_resource_libraries()
    key = (font_key or "yahei").strip().lower()
    if key in FONT_PRESETS:
        return FONT_PRESETS[key]
    if os.path.isfile(font_key or ""):
        path = str(Path(font_key).resolve())
        return {"label": os.path.basename(path), "font_name": Path(path).stem, "font_path": path}
    return FONT_PRESETS.get("yahei", next(iter(FONT_PRESETS.values())))


def _normalize_intro_outro_vars(config: dict) -> dict:
    resolved = (config.get("resolved_templates", {}) or {}).get("intro_outro", {}) or {}
    variables = resolved.get("variables", {}) or {}
    title = sanitize_text(variables.get("title", ""))
    if not title:
        title = sanitize_text(config.get("name", "")) or "未命名视频"
    variables["title"] = title
    resolved["variables"] = variables
    return resolved


def _quality_report_path(project_id: str) -> str:
    return os.path.join(pm.projects_dir, project_id, "output", "quality_report.json")


def _resolve_subtitle_style(style_key: str) -> dict:
    key = (style_key or "default").strip().lower()
    return SUBTITLE_STYLE_PRESETS.get(key, SUBTITLE_STYLE_PRESETS["default"])


def _auto_snapshot(project_id: str, label: str):
    try:
        pm.create_snapshot(project_id, label=label)
    except Exception:
        # Snapshot is best-effort and should not block user actions.
        return


def _history_summary(project_id: str) -> dict:
    try:
        info = pm.list_snapshots(project_id)
        return {
            "undo_count": info.get("undo_count", 0),
            "redo_count": info.get("redo_count", 0),
        }
    except Exception:
        return {"undo_count": 0, "redo_count": 0}


def _scene_render_signature_payload(scene: dict, config: dict) -> dict:
    scene = ensure_i2v_defaults(sanitize_obj(scene or {}))
    selected = _resolve_scene_selected_video(scene) or {}
    dialogues = scene.get("dialogues", [])
    has_narration = bool(sanitize_text(scene.get("narration", "")) or sanitize_text(scene.get("script", ""))) or (isinstance(dialogues, list) and len(dialogues) > 0)
    return {
        "image": sanitize_text(scene.get("image", "")),
        "fallback_image": sanitize_text(scene.get("fallback_image", "")),
        "duration": round(float(scene.get("duration", 5.0) or 5.0), 3),
        "ken_burns": sanitize_text(scene.get("ken_burns", "")),
        "transition": sanitize_text(scene.get("transition", "")),
        "transition_duration": round(float(scene.get("transition_duration", 0.8) or 0.8), 3),
        "visual_mode": sanitize_text(scene.get("visual_mode", "static")),
        "script": sanitize_text(scene.get("script", "")),
        "dialogues": sanitize_obj(dialogues if isinstance(dialogues, list) else []),
        "audio": sanitize_text(scene.get("audio", "")),
        "i2v_selected": sanitize_text(scene.get("i2v_selected", "")),
        "i2v_selected_path": sanitize_text(selected.get("path", "")),
        "i2v_motion_preset": sanitize_text(scene.get("i2v_motion_preset", "")),
        "i2v_prompt": sanitize_text(scene.get("i2v_prompt", "")),
        "tts": {
            "voice": sanitize_text(config.get("tts_voice", "")) if has_narration else "",
            "rate": sanitize_text(config.get("tts_rate", "")) if has_narration else "",
            "volume": sanitize_text(config.get("tts_volume", "")) if has_narration else "",
            "pitch": sanitize_text(config.get("tts_pitch", "")) if has_narration else "",
        },
    }


def _compute_scene_render_signatures(config: dict) -> list:
    config = sanitize_obj(config or {})
    scenes = [ensure_i2v_defaults(sanitize_obj(scene)) for scene in (config.get("scenes", []) or [])]
    signatures = []
    for scene in scenes:
        payload = _scene_render_signature_payload(scene, config)
        digest = hashlib.sha1(
            json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        signatures.append(digest)
    return signatures


def _compute_changed_scene_indices(config: dict) -> dict:
    config = sanitize_obj(config or {})
    baseline = config.get("last_render_scene_signatures", []) or []
    if not isinstance(baseline, list):
        baseline = []
    current = _compute_scene_render_signatures(config)
    has_baseline = len(baseline) > 0
    changed = []
    if has_baseline:
        upper = max(len(current), len(baseline))
        for idx in range(upper):
            before = baseline[idx] if idx < len(baseline) else None
            now = current[idx] if idx < len(current) else None
            if before != now:
                changed.append(idx)
    return {
        "has_baseline": has_baseline,
        "total_scene_count": len(current),
        "changed_scene_indices": changed,
        "changed_count": len(changed),
        "reused_count_estimate": max(0, len(current) - len(changed)) if has_baseline else 0,
        "current_signatures": current,
        "baseline_signatures": baseline,
        "last_rendered_at": sanitize_text(config.get("last_rendered_at", "")),
    }


def _quality_score_from_checks(preflight: dict, quality_report: dict = None) -> dict:
    preflight = preflight or {}
    quality_report = quality_report or {}
    errors = preflight.get("errors", []) or []
    warnings = preflight.get("warnings", []) or []
    checks = quality_report.get("checks", {}) or {}
    metrics = quality_report.get("metrics", {}) or {}

    score = 100.0
    score -= min(55.0, len(errors) * 12.0)
    score -= min(20.0, len(warnings) * 2.5)
    if checks:
        if checks.get("duration_ok") is False:
            score -= 10.0
        if checks.get("black_frame_ok") is False:
            score -= 8.0
        if checks.get("silence_ok") is False:
            score -= 8.0
        if checks.get("subtitle_coverage_ok") is False:
            score -= 6.0
    subtitle_cov = float(metrics.get("subtitle_coverage_ratio", 0.0) or 0.0)
    if subtitle_cov > 0 and subtitle_cov < 0.2:
        score -= 4.0

    final = max(0, min(100, int(round(score))))
    if final >= 90:
        grade = "A"
    elif final >= 75:
        grade = "B"
    elif final >= 60:
        grade = "C"
    else:
        grade = "D"
    return {
        "score": final,
        "grade": grade,
        "inputs": {
            "preflight_error_count": len(errors),
            "preflight_warning_count": len(warnings),
            "post_checks": checks,
        },
    }


def _changed_fields(before: dict, after: dict) -> list:
    before = before or {}
    after = after or {}
    keys = set(before.keys()) | set(after.keys())
    changed = []
    for key in keys:
        if before.get(key) != after.get(key):
            changed.append(key)
    return sorted(changed)


def _timeline_track_key(track_type: str) -> str:
    normalized = (track_type or "video").strip().lower()
    if normalized == "audio":
        return "audio_tracks"
    if normalized == "subtitle":
        return "subtitle_tracks"
    return "video_tracks"


def _timeline_item_key(track_type: str) -> str:
    return "items" if (track_type or "").strip().lower() == "subtitle" else "clips"


def _append_timeline_item(timeline: dict, track_type: str, item: dict, track_id: str = "") -> dict:
    key = _timeline_track_key(track_type)
    item_key = _timeline_item_key(track_type)
    tracks = timeline.get(key, []) or []
    if not tracks:
        default_id = f"{track_type[:1] or 't'}1"
        tracks = [{"id": default_id, item_key: []}]
        timeline[key] = tracks

    target = None
    if track_id:
        target = next((t for t in tracks if t.get("id") == track_id), None)
    if not target:
        target = tracks[0]

    target.setdefault(item_key, [])
    normalized = sanitize_obj(item or {})
    normalized.setdefault("id", f"clip_{uuid.uuid4().hex[:8]}")
    normalized.setdefault("created_at", datetime.now().isoformat())
    if item_key == "clips":
        duration = float(normalized.get("duration", 0) or 0)
        normalized.setdefault("source_in", 0.0)
        normalized.setdefault("source_out", max(0.0, duration))
    target[item_key].append(normalized)
    return normalized


def _find_timeline_item(timeline: dict, clip_id: str):
    for track_type in ("video", "audio", "subtitle"):
        key = _timeline_track_key(track_type)
        item_key = _timeline_item_key(track_type)
        for track in timeline.get(key, []) or []:
            items = track.get(item_key, []) or []
            for idx, item in enumerate(items):
                if item.get("id") == clip_id:
                    return track_type, track, item_key, idx, item
    return None, None, None, -1, None


def _compute_video_track_end(timeline: dict, track_id: str = "") -> float:
    tracks = timeline.get("video_tracks", []) or []
    target = None
    if track_id:
        target = next((t for t in tracks if t.get("id") == track_id), None)
    if not target and tracks:
        target = tracks[0]
    if not target:
        return 0.0

    end_time = 0.0
    for clip in target.get("clips", []) or []:
        start = float(clip.get("start", 0) or 0)
        duration = float(clip.get("duration", 0) or 0)
        end_time = max(end_time, start + duration)
    return round(end_time, 3)


def _resolve_scene_selected_video(scene: dict) -> str:
    if sanitize_text(scene.get("visual_mode", "")).lower() != "i2v":
        return ""
    selected_id = sanitize_text(scene.get("i2v_selected", ""))
    for candidate in scene.get("i2v_candidates", []) or []:
        if sanitize_text(candidate.get("id", "")) == selected_id:
            path = sanitize_text(candidate.get("path", ""))
            if path and os.path.isfile(path):
                return path
    return ""


def _ensure_scene_i2v_ready(project_id: str, scene_index: int, scene: dict) -> dict:
    scene = ensure_i2v_defaults(sanitize_obj(scene))
    if sanitize_text(scene.get("visual_mode", "")).lower() != "i2v":
        return scene

    selected_video = _resolve_scene_selected_video(scene)
    if selected_video:
        scene["i2v_status"] = "done"
        return scene

    image_path = sanitize_text(scene.get("image", ""))
    if not image_path or not os.path.isfile(image_path):
        scene["i2v_status"] = "failed"
        scene["visual_mode"] = "static"
        return scene

    scene = apply_i2v_route(scene, force=bool(scene.get("i2v_auto_route", True)))
    clear_scene_candidates(scene)
    candidates = generate_i2v_candidates(
        project_dir=os.path.join(pm.projects_dir, project_id),
        scene_index=scene_index,
        image_path=image_path,
        duration=float(scene.get("duration", 5.0) or 5.0),
        motion_preset=sanitize_text(scene.get("i2v_motion_preset", "slow_push")) or "slow_push",
        prompt=sanitize_text(scene.get("i2v_prompt", "")),
        provider_hint=sanitize_text(scene.get("i2v_provider_hint", "local_mvp")) or "local_mvp",
        candidate_count=3,
    )
    scene["i2v_candidates"] = candidates
    scene["i2v_selected"] = candidates[0]["id"] if candidates else ""
    scene["i2v_status"] = "done" if candidates else "failed"
    scene["visual_mode"] = "i2v" if candidates else "static"
    return scene


def _sync_scenes_to_timeline(project_id: str) -> dict:
    config = pm.get_project(project_id)
    if not config:
        raise ValueError("Project not found")

    scenes = [ensure_i2v_defaults(sanitize_obj(s)) for s in (config.get("scenes", []) or [])]
    old_assets = config.get("assets", {}) or {}
    old_timeline = config.get("timeline", {}) or {}
    old_audio_tracks = old_timeline.get("audio_tracks", []) or []
    existing_bgm_clips = []
    for track in old_audio_tracks:
        if sanitize_text(track.get("kind", "")).lower() == "bgm":
            existing_bgm_clips = track.get("clips", []) or []
            break
    new_assets = {}
    video_clips = []
    narration_clips = []
    subtitle_items = []
    cursor = 0.0

    for i, scene in enumerate(scenes):
        duration = float(scene.get("duration", 5.0) or 5.0)
        transition = sanitize_text(scene.get("transition", "fade")) or "fade"
        transition_duration = float(scene.get("transition_duration", 0.8) or 0.8)
        visual_asset_id = f"scene_{i + 1:03d}_visual"
        audio_asset_id = f"scene_{i + 1:03d}_audio"
        narration = sanitize_text(scene.get("narration", "")) or sanitize_text(scene.get("script", ""))
        script = narration or sanitize_text(scene.get("script", ""))
        caption = sanitize_text(scene.get("caption", ""))

        selected_video = _resolve_scene_selected_video(scene)
        if selected_video:
            cover = sanitize_text(scene.get("fallback_image", scene.get("image", "")))
            new_assets[visual_asset_id] = {
                "id": visual_asset_id,
                "type": "video",
                "path": selected_video,
                "cover": cover,
                "duration": duration,
                "source_scene_index": i,
                "metadata": {"source": "scene_sync", "image_transform": sanitize_obj(scene.get("image_transform", {}))},
            }
        else:
            image_path = sanitize_text(scene.get("image", ""))
            new_assets[visual_asset_id] = {
                "id": visual_asset_id,
                "type": "image",
                "path": image_path,
                "duration": duration,
                "source_scene_index": i,
                "metadata": {"source": "scene_sync", "image_transform": sanitize_obj(scene.get("image_transform", {}))},
            }

        video_clips.append(
            {
                "id": f"clip_scene_{i + 1:03d}",
                "asset_id": visual_asset_id,
                "start": round(cursor, 3),
                "duration": round(max(0.1, duration), 3),
                "source_in": 0.0,
                "source_out": round(max(0.1, duration), 3),
                "transition_out": {"type": transition, "duration": transition_duration},
                "script": script,
                "source_scene_index": i,
                "image_transform": sanitize_obj(scene.get("image_transform", {})),
                "story_scene_id": sanitize_text(scene.get("story_scene_id", "")),
                "story_source_text": sanitize_text(scene.get("story_source_text", "")),
                "caption": sanitize_text(scene.get("caption", "")),
                "narration": sanitize_text(scene.get("narration", "")),
                "visual_prompt": sanitize_text(scene.get("visual_prompt", "")),
                "visual_hint": sanitize_text(scene.get("visual_hint", "")),
                "image_candidates": sanitize_obj(scene.get("image_candidates", [])),
                "image_selected_candidate": sanitize_text(scene.get("image_selected_candidate", "")),
            }
        )

        audio_path = sanitize_text(scene.get("audio", ""))
        if audio_path and os.path.isfile(audio_path):
            new_assets[audio_asset_id] = {
                "id": audio_asset_id,
                "type": "audio",
                "path": audio_path,
                "duration": duration,
                "source_scene_index": i,
                "metadata": {"source": "scene_sync"},
            }
            narration_clips.append(
                {
                    "id": f"clip_audio_{i + 1:03d}",
                    "asset_id": audio_asset_id,
                    "start": round(cursor, 3),
                    "duration": round(max(0.1, duration), 3),
                    "bind_clip_id": f"clip_scene_{i + 1:03d}",
                    "source_scene_index": i,
                }
            )

        # Timed subtitle items deliberately use the on-screen caption.  This
        # keeps subtitles concise even when the voiceover is more expressive.
        if caption or script:
            subtitle_items.append(
                {
                    "id": f"sub_scene_{i + 1:03d}",
                    "start": round(cursor, 3),
                    "duration": round(max(0.2, duration), 3),
                    "text": caption or script,
                    "source_scene_index": i,
                }
            )

        cursor += duration
        # The renderer overlaps adjacent clips for transitions.  Keep the
        # timeline (and therefore subtitle timings) on that same clock.
        if i < len(scenes) - 1:
            cursor -= min(max(0.0, transition_duration), max(0.0, duration - 0.1))

    merged_assets = dict(old_assets)
    for key, value in new_assets.items():
        merged_assets[key] = value

    timeline = {
        "video_tracks": [{"id": "v1", "clips": video_clips}],
        "audio_tracks": [
            {"id": "a1", "kind": "narration", "clips": narration_clips},
            {"id": "a2", "kind": "bgm", "clips": existing_bgm_clips},
        ],
        "subtitle_tracks": [{"id": "s1", "kind": "script", "items": subtitle_items}],
    }

    updated = pm.update_project(project_id, {"assets": merged_assets, "timeline": timeline})
    return {
        "assets_count": len(updated.get("assets", {})),
        "scene_count": len(scenes),
        "video_clip_count": len(video_clips),
        "audio_clip_count": len(narration_clips),
        "subtitle_item_count": len(subtitle_items),
        "timeline": updated.get("timeline", {}),
    }



def _parse_storyboard(text):
    lines = [sanitize_text(l) for l in text.strip().split("\n") if sanitize_text(l)]
    time_pattern = re.compile(r'(\d+)\s*[-~]\s*(\d+)\s*s')
    time_groups = {}

    for line in lines:
        if any(h in line for h in ['时间', '画面', '字幕/屏显']):
            continue
        m = time_pattern.search(line)
        if not m:
            continue
        start, end = int(m.group(1)), int(m.group(2))
        rest = sanitize_text(line[m.end():].strip())
        if start not in time_groups:
            time_groups[start] = {"start": start, "end": end, "duration": end - start, "parts": []}
        time_groups[start]["parts"].append(rest)

    parsed = []
    for key in sorted(time_groups.keys()):
        group = time_groups[key]
        image_ref, display_text, script, is_text_card = "", "", "", False
        scene_options = {
            "visual_mode": "static",
            "i2v_motion_preset": "slow_push",
            "i2v_prompt": "",
            "ken_burns": "",
            "transition": "",
            "transition_duration": None,
        }

        for part in group["parts"]:
            parsed_part = _split_storyboard_part(part)
            if parsed_part["image_ref"] and not image_ref:
                image_ref = parsed_part["image_ref"]
                display_text = parsed_part["display_text"]
                is_text_card = parsed_part["is_text_card"]
                if parsed_part["script"]:
                    script = parsed_part["script"]
                for opt_key in scene_options:
                    if parsed_part.get(opt_key) not in ("", None):
                        scene_options[opt_key] = parsed_part.get(opt_key)
            else:
                script = sanitize_text(part.strip())

        if not script and display_text:
            script = sanitize_text(display_text)

        parsed.append({
            "start": group["start"], "end": group["end"], "duration": group["duration"],
            "image_ref": sanitize_text(image_ref),
            "display_text": sanitize_text(display_text or image_ref),
            "script": sanitize_text(script),
            "is_text_card": is_text_card,
            "visual_mode": scene_options["visual_mode"],
            "i2v_motion_preset": scene_options["i2v_motion_preset"],
            "i2v_prompt": scene_options["i2v_prompt"],
            "ken_burns": scene_options["ken_burns"],
            "transition": scene_options["transition"],
            "transition_duration": scene_options["transition_duration"],
        })
    return parsed


def _split_storyboard_part(part: str) -> dict:
    raw = sanitize_text(part)
    segments = [sanitize_text(x) for x in re.split(r'\t+|\s{2,}', raw) if sanitize_text(x)]

    if len(segments) >= 2:
        image_candidate = segments[0].strip()
        option_values = _extract_storyboard_options(segments[1:])
        text_parts = option_values.pop("_text_parts", segments[1:])
        text_candidate = sanitize_text(" ".join(text_parts).strip().strip('\"\u201c\u201d\u300c\u300d'))
        if _looks_like_storyboard_image_ref(image_candidate):
            result = {
                "image_ref": image_candidate,
                "display_text": text_candidate,
                "script": text_candidate,
                "is_text_card": _is_text_card_ref(image_candidate),
            }
            result.update(option_values)
            return result

    if re.search(r'(图\s*\d+|卡片|封面|结尾|text[_\-\s]*card|cover|ending|title[_\-\s]*card)', raw, re.IGNORECASE):
        image_candidate = segments[0].strip() if segments else raw.strip()
        option_values = _extract_storyboard_options(segments[1:]) if len(segments) > 1 else {}
        text_parts = option_values.pop("_text_parts", segments[1:] if len(segments) > 1 else [])
        text_candidate = sanitize_text(" ".join(text_parts).strip().strip('\"\u201c\u201d\u300c\u300d')) if text_parts else ""
        result = {
            "image_ref": image_candidate,
            "display_text": text_candidate,
            "script": text_candidate,
            "is_text_card": _is_text_card_ref(image_candidate),
        }
        result.update(option_values)
        return result

    return {
        "image_ref": "",
        "display_text": "",
        "script": "",
        "is_text_card": False,
    }


def _extract_storyboard_options(segments):
    options = {
        "_text_parts": [],
        "visual_mode": "static",
        "i2v_motion_preset": "slow_push",
        "i2v_prompt": "",
        "ken_burns": "",
        "transition": "",
        "transition_duration": None,
    }
    key_aliases = {
        "mode": "visual_mode",
        "visual_mode": "visual_mode",
        "visual": "visual_mode",
        "motion": "i2v_motion_preset",
        "preset": "i2v_motion_preset",
        "i2v_motion": "i2v_motion_preset",
        "prompt": "i2v_prompt",
        "i2v_prompt": "i2v_prompt",
        "kb": "ken_burns",
        "ken_burns": "ken_burns",
        "transition": "transition",
        "tr": "transition",
        "transition_duration": "transition_duration",
        "td": "transition_duration",
    }
    motion_aliases = {
        "缓慢推进": "slow_push",
        "缓慢拉远": "slow_pull",
        "镜头左移": "pan_left",
        "镜头右移": "pan_right",
        "主体微动": "subject_breathing",
        "背景流动": "ambient_flow",
        "视差层次": "dramatic_parallax",
    }
    mode_aliases = {
        "静态图": "static",
        "静态": "static",
        "static": "static",
        "动态": "i2v",
        "动态图": "i2v",
        "ai动态镜头": "i2v",
        "i2v": "i2v",
    }

    for segment in segments:
        token = sanitize_text(segment).strip()
        if not token:
            continue
        if "=" not in token:
            options["_text_parts"].append(token)
            continue
        raw_key, raw_value = token.split("=", 1)
        key = sanitize_text(raw_key).strip().lower()
        value = sanitize_text(raw_value).strip().strip('"\u201c\u201d\u300c\u300d')
        target_key = key_aliases.get(key)
        if not target_key:
            options["_text_parts"].append(token)
            continue
        if target_key == "visual_mode":
            options[target_key] = mode_aliases.get(value.strip().lower(), mode_aliases.get(value, value.strip().lower()))
        elif target_key == "i2v_motion_preset":
            normalized = motion_aliases.get(value, value.strip().lower())
            if normalized in get_motion_presets():
                options[target_key] = normalized
        elif target_key == "transition_duration":
            try:
                options[target_key] = float(value)
            except ValueError:
                pass
        else:
            options[target_key] = value
    return options


def _looks_like_storyboard_image_ref(value: str) -> bool:
    candidate = sanitize_text(value).strip().lower()
    if not candidate:
        return False
    if re.search(r'(图\s*\d+|卡片|封面|结尾|text[_\-\s]*card|cover|ending|title[_\-\s]*card)', candidate, re.IGNORECASE):
        return True
    if re.match(r'^[a-z0-9][a-z0-9_\-\.]{3,}$', candidate):
        return True
    return False


def _is_text_card_ref(value: str) -> bool:
    candidate = sanitize_text(value).strip()
    return bool(re.search(r'(大字|卡片|封面|结尾|text[_\-\s]*card|cover|ending|title[_\-\s]*card)', candidate, re.IGNORECASE))


def _scan_image_dirs(dirs):
    images = {}
    for d in dirs:
        if not os.path.isdir(d):
            continue
        for ext in ('*.png', '*.jpg', '*.jpeg', '*.webp'):
            for f in glob.glob(os.path.join(d, '**', ext), recursive=True):
                name = os.path.basename(f).lower()
                images[name] = f
                images[os.path.splitext(name)[0]] = f
    return images


def _match_image(ref, available):
    if not ref:
        return ""

    ref_text = sanitize_text(ref).strip().lower()
    ref_base = os.path.basename(ref_text)
    ref_stem = os.path.splitext(ref_base)[0]

    # 1. Exact match on filename or stem.
    for candidate in (ref_text, ref_base, ref_stem):
        if candidate in available:
            return available[candidate]

    # 2. Fuzzy prefix/contain match for descriptive names like chaos_01_cover_v2_xxx.
    compact_ref = re.sub(r'[^a-z0-9]+', '', ref_stem)
    if compact_ref:
        for key, path in available.items():
            compact_key = re.sub(r'[^a-z0-9]+', '', key)
            if compact_key == compact_ref:
                return path
        for key, path in available.items():
            compact_key = re.sub(r'[^a-z0-9]+', '', key)
            if compact_key.startswith(compact_ref) or compact_ref.startswith(compact_key):
                return path
        for key, path in available.items():
            compact_key = re.sub(r'[^a-z0-9]+', '', key)
            if compact_ref in compact_key:
                return path

    # 3. Numeric fallback for refs that only contain sequence numbers.
    num_match = re.search(r'(\d+)', ref_stem)
    if num_match:
        num = num_match.group(1).lstrip("0") or "0"
        for key, path in available.items():
            numbers = re.findall(r'\d+', key)
            if any((n.lstrip("0") or "0") == num for n in numbers):
                return path
    return ""


def _suggest_image_candidates(ref: str, available: dict, limit: int = 5) -> list:
    ref_text = sanitize_text(ref or "").strip().lower()
    if not ref_text:
        return []
    ref_base = os.path.basename(ref_text)
    ref_stem = os.path.splitext(ref_base)[0]
    compact_ref = re.sub(r'[^a-z0-9]+', '', ref_stem)

    candidates = []
    seen_paths = set()
    for key, path in (available or {}).items():
        if not path or path in seen_paths:
            continue
        seen_paths.add(path)
        key_text = sanitize_text(key or "").strip().lower()
        compact_key = re.sub(r'[^a-z0-9]+', '', key_text)
        ratio = difflib.SequenceMatcher(None, compact_ref or ref_stem, compact_key or key_text).ratio()
        if (compact_ref and compact_ref in compact_key) or (compact_key and compact_key in compact_ref):
            ratio += 0.18
        if ratio < 0.35:
            continue
        candidates.append(
            {
                "path": path,
                "name": os.path.basename(path),
                "score": round(float(min(1.0, ratio)), 4),
            }
        )
    candidates.sort(key=lambda x: x.get("score", 0), reverse=True)
    return candidates[: max(1, min(int(limit or 5), 10))]


def _default_script_for_scene(scene_index: int, image_ref: str = "") -> str:
    hint = sanitize_text(image_ref or "").strip()
    if hint:
        return f"第{scene_index + 1}幕，围绕“{hint}”补充关键事实、结论与行动建议。"
    return f"第{scene_index + 1}幕，请补充该画面的关键信息与一句明确结论。"


def _resolve_asset_path(project_id: str, raw_path: str) -> str:
    path = sanitize_text(raw_path or "").strip()
    if not path:
        return ""
    if os.path.isabs(path):
        return path

    candidates = [
        os.path.join(pm.projects_dir, project_id, path),
        os.path.join(os.path.dirname(pm.projects_dir), path),
        os.path.join(os.getcwd(), path),
    ]
    for candidate in candidates:
        if os.path.isfile(candidate):
            return candidate
    return path


def _build_scenes_from_timeline(config: dict, project_id: str) -> list:
    timeline = (config.get("timeline", {}) or {})
    assets = (config.get("assets", {}) or {})
    video_tracks = timeline.get("video_tracks", []) or []
    if not video_tracks:
        return []

    source_track = next((t for t in video_tracks if (t.get("clips", []) or [])), None)
    if not source_track:
        return []

    clips = sorted(source_track.get("clips", []) or [], key=lambda x: float(x.get("start", 0) or 0))
    scenes = []
    for clip in clips:
        asset_id = sanitize_text(clip.get("asset_id", ""))
        if not asset_id:
            continue
        asset = assets.get(asset_id, {})
        asset_type = sanitize_text(asset.get("type", "")).lower()
        if asset_type not in {"image", "video"}:
            continue

        duration = float(clip.get("duration", asset.get("duration", 5.0)) or 5.0)
        transition_out = clip.get("transition_out", {}) or {}
        transition = sanitize_text(transition_out.get("type", clip.get("transition", "fade"))) or "fade"
        transition_duration = float(transition_out.get("duration", clip.get("transition_duration", 0.8)) or 0.8)
        scene = {
            "duration": max(0.1, duration),
            "transition": transition,
            "transition_duration": max(0.0, transition_duration),
            "script": sanitize_text(clip.get("script", asset.get("script", ""))),
            "dialogues": sanitize_obj(clip.get("dialogues", [])),
            "source_clip_id": clip.get("id", ""),
            "source_asset_id": asset_id,
            "source_timeline_start": float(clip.get("start", 0) or 0),
            "ken_burns": sanitize_text(clip.get("ken_burns", "zoom_in_center")) or "zoom_in_center",
            "image_transform": sanitize_obj(clip.get("image_transform", (asset.get("metadata", {}) or {}).get("image_transform", {}))),
            "story_scene_id": sanitize_text(clip.get("story_scene_id", "")),
            "story_source_text": sanitize_text(clip.get("story_source_text", "")),
            "caption": sanitize_text(clip.get("caption", "")),
            "narration": sanitize_text(clip.get("narration", "")),
            "visual_prompt": sanitize_text(clip.get("visual_prompt", "")),
            "visual_hint": sanitize_text(clip.get("visual_hint", "")),
            "image_candidates": sanitize_obj(clip.get("image_candidates", [])),
            "image_selected_candidate": sanitize_text(clip.get("image_selected_candidate", "")),
        }

        if asset_type == "video":
            video_path = _resolve_asset_path(project_id, asset.get("path", ""))
            cover_path = _resolve_asset_path(project_id, asset.get("cover", ""))
            selected_id = f"timeline_{asset_id}"
            scene.update(
                {
                    "visual_mode": "i2v",
                    "image": cover_path or video_path,
                    "fallback_image": cover_path or video_path,
                    "i2v_selected": selected_id,
                    "i2v_status": "done",
                    "i2v_candidates": [
                        {
                            "id": selected_id,
                            "path": video_path,
                            "cover": cover_path or video_path,
                            "duration": max(0.1, duration),
                            "source": "timeline_asset",
                            "motion_preset": "timeline",
                            "motion_variant": "timeline",
                            "prompt": "",
                        }
                    ],
                }
            )
        else:
            scene.update(
                {
                    "visual_mode": "static",
                    "image": _resolve_asset_path(project_id, asset.get("path", "")),
                }
            )

        scenes.append(scene)
    return scenes


def _scene_time_overlap(scene: dict, clip_start: float, clip_duration: float) -> float:
    scene_start = float(scene.get("source_timeline_start", 0.0) or 0.0)
    scene_end = scene_start + float(scene.get("duration", 0.0) or 0.0)
    clip_end = clip_start + clip_duration
    return max(0.0, min(scene_end, clip_end) - max(scene_start, clip_start))


def _apply_timeline_audio_to_scenes(config: dict, project_id: str, scenes: list) -> tuple[list, str]:
    timeline = (config.get("timeline", {}) or {})
    assets = (config.get("assets", {}) or {})
    audio_tracks = timeline.get("audio_tracks", []) or []
    if not scenes or not audio_tracks:
        return scenes, ""

    scene_by_clip_id = {}
    for idx, scene in enumerate(scenes):
        clip_id = sanitize_text(scene.get("source_clip_id", ""))
        if clip_id:
            scene_by_clip_id[clip_id] = idx

    bgm_override = ""
    for track in audio_tracks:
        kind = sanitize_text(track.get("kind", "narration")).lower()
        clips = sorted(track.get("clips", []) or [], key=lambda c: float(c.get("start", 0) or 0))
        for clip in clips:
            asset_id = sanitize_text(clip.get("asset_id", ""))
            if not asset_id:
                continue
            asset = assets.get(asset_id, {})
            if sanitize_text(asset.get("type", "")).lower() != "audio":
                continue
            audio_path = _resolve_asset_path(project_id, asset.get("path", ""))
            if not audio_path:
                continue

            if kind == "bgm":
                if not bgm_override:
                    bgm_override = audio_path
                continue

            target_idx = None
            bind_clip_id = sanitize_text(clip.get("bind_clip_id", ""))
            if bind_clip_id and bind_clip_id in scene_by_clip_id:
                target_idx = scene_by_clip_id[bind_clip_id]

            if target_idx is None and isinstance(clip.get("source_scene_index"), int):
                idx = int(clip.get("source_scene_index"))
                if 0 <= idx < len(scenes):
                    target_idx = idx

            if target_idx is None:
                clip_start = float(clip.get("start", 0.0) or 0.0)
                clip_duration = float(clip.get("duration", asset.get("duration", 0.0)) or 0.0)
                best_idx = -1
                best_overlap = 0.0
                for idx, scene in enumerate(scenes):
                    overlap = _scene_time_overlap(scene, clip_start, clip_duration)
                    if overlap > best_overlap:
                        best_overlap = overlap
                        best_idx = idx
                if best_idx >= 0 and best_overlap > 0:
                    target_idx = best_idx

            if target_idx is not None:
                scenes[target_idx]["audio"] = audio_path
                scenes[target_idx]["timeline_audio_bound"] = True

    return scenes, bgm_override


def _timeline_subtitle_events(config: dict) -> list:
    timeline = (config.get("timeline", {}) or {})
    subtitle_tracks = timeline.get("subtitle_tracks", []) or []
    events = []
    for track in subtitle_tracks:
        items = track.get("items", []) or []
        for item in items:
            text = sanitize_text(item.get("text", item.get("content", item.get("caption", "")))).strip()
            if not text:
                continue
            start = float(item.get("start", 0.0) or 0.0)
            if "end" in item:
                end = float(item.get("end", 0.0) or 0.0)
            else:
                end = start + float(item.get("duration", 2.0) or 2.0)
            if end <= start:
                end = start + 0.2
            events.append(
                {
                    "start_ms": int(round(max(0.0, start) * 1000)),
                    "end_ms": int(round(max(0.0, end) * 1000)),
                    "text": text,
                }
            )
    events.sort(key=lambda x: x["start_ms"])
    return events


def _ms_to_ass_time_local(ms: int) -> str:
    total_seconds = ms / 1000.0
    hours = int(total_seconds // 3600)
    minutes = int((total_seconds % 3600) // 60)
    seconds = total_seconds % 60
    return f"{hours}:{minutes:02d}:{seconds:05.2f}"


def _generate_timeline_subtitle_ass(
    subtitle_events: list,
    output_path: str,
    font_size: int,
    margin_l: int,
    margin_r: int,
    margin_v: int,
    font_name: str,
    primary_color: str,
    highlight_color: str,
    outline_size: int,
    shadow_size: int,
) -> str:
    os.makedirs(os.path.dirname(output_path) if os.path.dirname(output_path) else ".", exist_ok=True)
    subtitle_y = max(font_size + 24, 1920 - margin_v - int(font_size * 1.9))
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(
            get_ass_header(
                font_size=font_size,
                margin_l=margin_l,
                margin_r=margin_r,
                margin_v=margin_v,
                font_name=font_name,
                primary_color=primary_color,
                highlight_color=highlight_color,
                outline_size=outline_size,
                shadow_size=shadow_size,
            )
        )
        for event in subtitle_events:
            safe_text = event["text"].replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}")
            start_time = _ms_to_ass_time_local(int(event["start_ms"]))
            end_time = _ms_to_ass_time_local(int(event["end_ms"]))
            text = f"{{\\q2\\an8\\pos(540,{subtitle_y})\\fsp0}}{safe_text}"
            line = f"Dialogue: 0,{start_time},{end_time},Default,,{margin_l},{margin_r},{margin_v},,{text}"
            f.write(line + "\n")
    return output_path


def _generate_video_worker(project_id: str, config: dict, render_options: dict = None):
    """瑙嗛鐢熸垚鍚庡彴浠诲姟"""
    try:
        status = generation_status[project_id]
        def _check_cancel():
            if status.get("cancel_requested"):
                status["running"] = False
                status["queued"] = False
                status["done"] = True
                status["error"] = "cancelled"
                status["message"] = "任务已取消"
                raise RuntimeError("Generation cancelled by user")
        _set_generation_stage(status, "prepare", 3, "正在准备生成任务...")
        render_options = sanitize_obj(render_options or {})
        force_render_indices = sorted(
            {
                int(idx)
                for idx in (render_options.get("selected_scene_indices", []) or [])
                if isinstance(idx, int) or (isinstance(idx, str) and str(idx).strip().isdigit())
            }
        )
        partial_render_mode = sanitize_text(render_options.get("partial_render_mode", "auto")).strip().lower()
        if partial_render_mode not in {"auto", "force_partial", "force_full"}:
            partial_render_mode = "auto"
        rerender_scope = sanitize_text(render_options.get("rerender_scope", "full")).strip().lower()
        if rerender_scope not in {"full", "audio_only", "subtitles_only", "visual_only"}:
            rerender_scope = "full"
        partial_render_fallback_reason = sanitize_text(render_options.get("partial_render_fallback_reason", ""))
        partial_render_selected_only = bool(render_options.get("partial_render_selected_only", False)) and len(force_render_indices) > 0
        i2v_fallback_to_static = bool(config.get("i2v_fallback_to_static", True))

        voice = config.get("tts_voice", "zh-CN-YunxiNeural")
        rate = config.get("tts_rate", "+0%")
        volume = config.get("tts_volume", "+0%")
        pitch = config.get("tts_pitch", "+0Hz")
        fallback_enabled = bool(config.get("tts_fallback_enabled", True))
        fallback_voices = config.get("tts_fallback_voices", []) or []
        if not isinstance(fallback_voices, list):
            fallback_voices = []
        fallback_voices = [sanitize_text(v) for v in fallback_voices if sanitize_text(v)]
        if not fallback_voices:
            fallback_voices = ["xiaoxiao", "yunxi"]

        def _synthesize_with_voice_fallback(text: str, audio_path: str):
            tried = []
            primary = sanitize_text(voice)
            candidates = [primary] + [v for v in fallback_voices if sanitize_text(v) and sanitize_text(v) != primary]
            last_err = None
            for cand in candidates:
                try:
                    result = synthesize_speech(text, audio_path, cand, rate, volume, pitch)
                    return result, cand
                except Exception as e:
                    tried.append(cand)
                    last_err = e
                    if not fallback_enabled:
                        break
            raise RuntimeError(f"TTS fallback exhausted: tried {tried}, last={last_err}")
        timeline_scenes = _build_scenes_from_timeline(config, project_id)
        scenes = timeline_scenes or config.get("scenes", [])
        if not scenes:
            raise ValueError("Please add scenes or timeline clips before generation")
        scenes = [ensure_i2v_defaults(scene) for scene in scenes]
        story_audio = (config.get("story_video", {}) or {}).get("audio", {}) or {}
        uploaded_voiceover_path = sanitize_text(story_audio.get("voiceover_path", ""))
        include_uploaded_voiceover = bool(render_options.get("include_uploaded_voiceover", True))
        use_uploaded_voiceover = include_uploaded_voiceover and bool(uploaded_voiceover_path and os.path.isfile(uploaded_voiceover_path))
        do_i2v = rerender_scope in {"full", "visual_only"}
        # A full-length uploaded narration replaces per-scene TTS.  It is added
        # only once during final audio mixing, preserving its natural cadence.
        do_tts = rerender_scope in {"full", "audio_only"} and not use_uploaded_voiceover
        do_subtitles = rerender_scope in {"full", "subtitles_only"}
        i2v_count = sum(1 for scene in scenes if (scene.get("visual_mode") or "static") == "i2v")
        static_count = max(0, len(scenes) - i2v_count)
        tts_count = sum(
            1
            for scene in scenes
            if sanitize_text(scene.get("script", "")) or (isinstance(scene.get("dialogues"), list) and len(scene.get("dialogues")) > 0)
        )
        _init_generation_queues(
            status,
            [
                {"key": "i2v", "label": "I2V 补全", "total": i2v_count if do_i2v else 0},
                {"key": "tts", "label": "配音合成", "total": tts_count if do_tts else 0},
                {"key": "compose", "label": "成片合成", "total": len(scenes)},
            ],
        )
        status["rerender_scope"] = rerender_scope
        if rerender_scope != "full":
            _set_generation_stage(status, "prepare", 4, f"已启用细粒度重渲：{rerender_scope}")
        if partial_render_selected_only:
            _set_generation_stage(status, "prepare", 4, f"局部重渲已启用：仅强制重渲 {len(force_render_indices)} 个已选分镜，其余复用缓存")
        if i2v_count > 0 and do_i2v:
            _set_generation_stage(status, "prepare", 4, f"本次共 {len(scenes)} 个分镜：静态图 {static_count}，I2V {i2v_count}")
        else:
            _set_generation_stage(status, "prepare", 4, f"本次共 {len(scenes)} 个分镜，全部按静态图渲染")
        if i2v_count > 0:
            i2v_done = 0
            for i, scene in enumerate(scenes):
                _check_cancel()
                if (scene.get("visual_mode") or "static") != "i2v":
                    continue
                selected = _resolve_scene_selected_video(scene)
                if selected:
                    i2v_done += 1
                    _update_generation_queue(status, "i2v", done=i2v_done, active=f"分镜 {i + 1}", state="active")
                    continue
                _update_generation_queue(status, "i2v", done=i2v_done, active=f"分镜 {i + 1}", state="active")
                _set_generation_stage(status, "prepare", 4, f"正在补全 I2V 分镜 {i + 1}/{len(scenes)}...")
                scenes[i] = _ensure_scene_i2v_ready(project_id, i, scene)
                if (scenes[i].get("visual_mode") or "static") == "i2v" and _resolve_scene_selected_video(scenes[i]):
                    i2v_done += 1
                    _update_generation_queue(status, "i2v", done=i2v_done, active=f"分镜 {i + 1}", state="active")
                    _set_generation_stage(
                        status,
                        "prepare",
                        4,
                        f"已补全 I2V 分镜 {i + 1}/{len(scenes)} · {scenes[i].get('i2v_provider_hint', 'local_mvp')}/{scenes[i].get('i2v_motion_preset', 'slow_push')}",
                    )
                else:
                    if not i2v_fallback_to_static:
                        raise RuntimeError(f"I2V scene {i + 1} failed and i2v_fallback_to_static is disabled")
                    _set_generation_stage(status, "prepare", 4, f"I2V 分镜 {i + 1}/{len(scenes)} 生成失败，已回退静态图")
            _update_generation_queue(status, "i2v", done=i2v_done, active="", state="done")
            pm.update_project(project_id, {"scenes": scenes})
        else:
            _update_generation_queue(status, "i2v", done=0, active="", state="done")
        scenes, timeline_bgm = _apply_timeline_audio_to_scenes(config, project_id, scenes)
        bgm_path = config.get("bgm_path", "")
        if timeline_bgm:
            bgm_path = timeline_bgm
        bgm_volume = config.get("bgm_volume", 0.15)
        ducking_config = resolve_ducking_config(config.get("ducking_config", {}), None)
        render_profile = normalize_render_profile(config.get("render_profile", "publish"))
        subtitle_style = _resolve_subtitle_style(config.get("subtitle_style", "default"))
        subtitle_font = _resolve_font_preset(config.get("subtitle_font", "yahei"))
        video_title = sanitize_text(config.get("video_title", ""))
        video_title_font = _resolve_font_preset(config.get("video_title_font", "yahei"))
        video_title_x_pct = int(config.get("video_title_x_pct", 50) or 50)
        video_title_y_pct = int(config.get("video_title_y_pct", 8) or 8)
        video_title_font_size = int(config.get("video_title_font_size", 44) or 44)
        video_title_width_pct = int(config.get("video_title_width_pct", 84) or 84)
        video_title_padding = int(config.get("video_title_padding", 14) or 14)
        creator_username = sanitize_text(config.get("creator_username", ""))

        audio_dir = pm.get_audio_dir(project_id)
        output_variant = sanitize_text(render_options.get("output_variant", "default")).strip().lower()
        if output_variant == "story_preview":
            output_path = pm.get_story_preview_output_path(project_id)
        elif output_variant == "story_final":
            output_path = pm.get_story_final_output_path(project_id)
        else:
            output_path = pm.get_output_path(project_id)
        status["output_variant"] = output_variant
        status["output_path"] = output_path
        previous_output_path = pm.get_previous_output_path(project_id)
        subtitle_path = pm.get_subtitle_path(project_id)
        if output_variant == "story_preview":
            quality_report_path = pm.get_story_preview_quality_report_path(project_id)
        elif output_variant == "story_final":
            quality_report_path = pm.get_story_final_quality_report_path(project_id)
        else:
            quality_report_path = _quality_report_path(project_id)
        previous_quality_report_path = pm.get_previous_quality_report_path(project_id)

        try:
            if os.path.isfile(output_path):
                shutil.copy2(output_path, previous_output_path)
                status["has_previous_output"] = True
            else:
                status["has_previous_output"] = bool(os.path.isfile(previous_output_path))
        except Exception:
            status["has_previous_output"] = bool(os.path.isfile(previous_output_path))
        try:
            if os.path.isfile(quality_report_path):
                shutil.copy2(quality_report_path, previous_quality_report_path)
                status["has_previous_quality_report"] = True
            else:
                status["has_previous_quality_report"] = bool(os.path.isfile(previous_quality_report_path))
        except Exception:
            status["has_previous_quality_report"] = bool(os.path.isfile(previous_quality_report_path))

        # Step 1: TTS synthesis
        _set_generation_stage(status, "tts", 5, "正在合成配音...")

        scenes_subtitle_data = []
        cumulative_offset = 0
        tts_done = 0

        for i, scene in enumerate(scenes):
            _check_cancel()
            script = sanitize_text(scene.get("narration", "")) or sanitize_text(scene.get("script", ""))
            dialogues = sanitize_obj(scene.get("dialogues", []))
            existing_audio = sanitize_text(scene.get("audio", ""))
            result = None
            needs_tts = bool(script or (dialogues and len(dialogues) > 0))
            if do_tts and needs_tts:
                _update_generation_queue(status, "tts", done=tts_done, active=f"分镜 {i + 1}", state="active")

            if not do_tts:
                if existing_audio and os.path.isfile(existing_audio):
                    scene["audio"] = existing_audio
                else:
                    scene["audio"] = None
                scenes_subtitle_data.append({"word_timestamps": [], "offset_ms": 0})
            else:
                if existing_audio and os.path.isfile(existing_audio):
                    scene["audio"] = existing_audio
                else:
                    audio_path = os.path.join(audio_dir, f"scene_{i + 1:03d}.mp3")
                    if dialogues and len(dialogues) > 0:
                        try:
                            result = synthesize_multi_role_speech(dialogues, audio_path)
                        except Exception:
                            merged_text = " ".join(
                                sanitize_text(item.get("text", ""))
                                for item in dialogues
                                if isinstance(item, dict)
                            ).strip()
                            if merged_text:
                                result, used_voice = _synthesize_with_voice_fallback(merged_text, audio_path)
                                logs = status.setdefault("logs", [])
                                logs.append({"stage": "tts", "message": f"分镜 {i + 1} 多角色配音失败，已降级单角色语音：{used_voice}"})
                                if len(logs) > 12:
                                    del logs[:-12]
                    elif script:
                        result, used_voice = _synthesize_with_voice_fallback(script, audio_path)
                        if sanitize_text(used_voice) != sanitize_text(voice):
                            logs = status.setdefault("logs", [])
                            logs.append({"stage": "tts", "message": f"分镜 {i + 1} 已切换备用音色：{used_voice}"})
                            if len(logs) > 12:
                                del logs[:-12]

                if result:
                    scene["audio"] = result.audio_path

                    # If TTS duration exceeds scene duration, auto-extend scene length.
                    tts_duration_sec = result.duration_ms / 1000.0
                    if tts_duration_sec > scene.get("duration", 5):
                        scene["duration"] = tts_duration_sec + 0.5

                    scenes_subtitle_data.append({
                        "word_timestamps": [w.to_dict() for w in result.word_timestamps],
                        "offset_ms": int(cumulative_offset * 1000),
                    })
                else:
                    if not (existing_audio and os.path.isfile(existing_audio)):
                        scene["audio"] = None
                    scenes_subtitle_data.append({"word_timestamps": [], "offset_ms": 0})

            # 鏇存柊鏃堕棿鍋忕Щ
            cumulative_offset += scene.get("duration", 5)
            trans_dur = scene.get("transition_duration", 0.8)
            if i < len(scenes) - 1:
                cumulative_offset -= trans_dur

            if do_tts and needs_tts:
                tts_done += 1
                _update_generation_queue(status, "tts", done=tts_done, active=f"分镜 {i + 1}", state="active")
            _set_generation_stage(status, "tts", 5 + int(20 * (i + 1) / len(scenes)), f"配音合成 {i + 1}/{len(scenes)}...")

        _update_generation_queue(status, "tts", done=tts_done, active="", state="done")

        # Step 2: Subtitle generation
        enable_subtitles = config.get("enable_subtitles", True)
        if enable_subtitles and do_subtitles:
            _set_generation_stage(status, "subtitles", 25, "正在生成字幕...")
            
            font_size = int(config.get("font_size", 56))
            margin_l = int(config.get("margin_l", 40))
            margin_v = int(config.get("margin_v", 180))
            
            # Estimate max chars per subtitle line for 1080px canvas.
            # Keep a small safety margin to avoid overflow on large font sizes.
            safe_font_size = max(1, font_size)
            # Use a stricter estimate to avoid player auto-wrapping into two lines.
            available_width = max(240, 1080 - 2 * margin_l)
            max_chars = max(6, min(12, int(available_width / max(22, safe_font_size * 1.22))))
            
            subtitle_events = _timeline_subtitle_events(config)
            if subtitle_events:
                _generate_timeline_subtitle_ass(
                    subtitle_events=subtitle_events,
                    output_path=subtitle_path,
                    font_size=font_size,
                    margin_l=margin_l,
                    margin_r=margin_l,
                    margin_v=margin_v,
                    font_name=subtitle_font["font_name"],
                    primary_color=subtitle_style["primary_color"],
                    highlight_color=subtitle_style["highlight_color"],
                    outline_size=int(subtitle_style["outline_size"]),
                    shadow_size=int(subtitle_style["shadow_size"]),
                )
                active_subtitle_path = subtitle_path
            elif not do_tts and os.path.isfile(subtitle_path):
                active_subtitle_path = subtitle_path
            else:
                generate_multi_scene_ass(
                    scenes_data=scenes_subtitle_data,
                    output_path=subtitle_path,
                    font_size=font_size,
                    margin_l=margin_l,
                    margin_r=margin_l,
                    margin_v=margin_v,
                    max_chars_per_line=max_chars,
                    font_name=subtitle_font["font_name"],
                    primary_color=subtitle_style["primary_color"],
                    highlight_color=subtitle_style["highlight_color"],
                    outline_size=int(subtitle_style["outline_size"]),
                    shadow_size=int(subtitle_style["shadow_size"]),
                )
                active_subtitle_path = subtitle_path
        else:
            if enable_subtitles and os.path.isfile(subtitle_path):
                active_subtitle_path = subtitle_path
            else:
                active_subtitle_path = None

        # Step 3: Video composition
        def progress_cb(pct, msg):
            _check_cancel()
            # 灏?video_engine 鐨?10-100% 鏄犲皠鍒版€昏繘搴︾殑 30-95%
            mapped = 30 + int((pct / 100.0) * 65)
            compose_done = 0
            active = ""
            if "渲染分镜" in msg:
                try:
                    after = msg.split("渲染分镜", 1)[1].strip()
                    part = after.split("·", 1)[0].strip()
                    left, right = part.split("/", 1)
                    compose_done = max(0, int(left) - 1)
                    active = f"分镜 {left}/{right}"
                except Exception:
                    active = msg
            elif "转场" in msg:
                compose_done = max(0, len(scenes) - 1)
                active = "转场"
            elif "混合" in msg:
                compose_done = max(0, len(scenes))
                active = "音频"
            elif "写入" in msg:
                compose_done = max(0, len(scenes))
                active = "封装"
            elif "清理" in msg:
                compose_done = max(0, len(scenes))
                active = "清理"
            _update_generation_queue(status, "compose", done=compose_done, active=active, state="active")
            _set_generation_stage(status, "compose", mapped, msg)

        _set_generation_stage(status, "compose", 30, "正在合成视频...")

        render_stats = {}
        compose_video(
            scenes=scenes,
            subtitle_path=active_subtitle_path,
            bgm_path=bgm_path if bgm_path else None,
            bgm_volume=bgm_volume,
            ducking_config=ducking_config,
            audio_config=config.get("audio_config", {}),
            voiceover_path=uploaded_voiceover_path if use_uploaded_voiceover else None,
            voiceover_offset_sec=story_audio.get("voiceover_offset_sec", 0),
            voiceover_volume=story_audio.get("voiceover_volume", 1.0),
            voiceover_trim_start_sec=story_audio.get("voiceover_trim_start_sec", 0),
            voiceover_trim_end_sec=story_audio.get("voiceover_trim_end_sec", 0),
            voiceover_fade_in_sec=story_audio.get("voiceover_fade_in_sec", 0),
            voiceover_fade_out_sec=story_audio.get("voiceover_fade_out_sec", 0),
            render_profile=render_profile,
            video_title=video_title,
            video_title_font_path=video_title_font["font_path"],
            video_title_x_pct=video_title_x_pct,
            video_title_y_pct=video_title_y_pct,
            video_title_font_size=video_title_font_size,
            video_title_width_pct=video_title_width_pct,
            video_title_padding=video_title_padding,
            creator_username=creator_username,
            output_path=output_path,
            force_render_indices=force_render_indices if partial_render_selected_only else None,
            render_stats=render_stats,
            progress_callback=progress_cb,
        )
        if output_variant == "story_preview":
            # Keep the preview output light enough for browser review while
            # preserving the same composition path as the final video.
            preview_path = output_path.replace(".mp4", "_scaled.mp4")
            run_ffmpeg([
                find_ffmpeg(), "-i", output_path, "-vf", "scale=720:1280:flags=lanczos",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "25", "-c:a", "aac", "-b:a", "96k",
                "-movflags", "+faststart", "-y", preview_path,
            ])
            os.replace(preview_path, output_path)
        render_stats.setdefault("requested_count", len(force_render_indices) if partial_render_selected_only else 0)
        render_stats.setdefault("total_scene_count", len(scenes))
        render_stats.setdefault("partial_render_mode", partial_render_mode)
        render_stats.setdefault("partial_render_fallback_reason", partial_render_fallback_reason)
        render_stats.setdefault(
            "estimated_saved_renders",
            max(0, int(render_stats.get("total_scene_count", len(scenes))) - int(render_stats.get("rendered_count", 0))),
        )
        status["partial_render_summary"] = render_stats
        if partial_render_selected_only:
            _set_generation_stage(
                status,
                "compose",
                95,
                (
                    f"局部重渲摘要：强制分镜 {render_stats.get('forced_hit_count', 0)}/"
                    f"{len(force_render_indices)}，新渲染 {render_stats.get('rendered_count', 0)}，"
                    f"复用缓存 {render_stats.get('cache_reused_count', 0)}"
                ),
            )

        _update_generation_queue(status, "compose", done=len(scenes), active="质检前收尾", state="done")
        _set_generation_stage(status, "quality", 96, "正在执行成片质检...")
        quality_report = run_post_generation_checks(
            output_path=output_path,
            scenes_subtitle_data=scenes_subtitle_data,
            report_path=quality_report_path,
        )
        status["quality_report"] = quality_report

        try:
            latest_cfg = pm.get_project(project_id) or config
            signatures = _compute_scene_render_signatures(latest_cfg)
            pm.update_project(
                project_id,
                {
                    "last_render_scene_signatures": signatures,
                    "last_rendered_at": datetime.now().isoformat(),
                },
            )
            if output_variant in {"story_preview", "story_final"}:
                latest_cfg = pm.get_project(project_id) or config
                story_video = normalize_story_video_config(latest_cfg.get("story_video"))
                story_video["workflow_stage"] = "completed" if output_variant == "story_final" else "render_preview"
                pm.update_project(project_id, {"story_video": validate_story_video_patch(story_video)})
            status["render_baseline_updated"] = True
        except Exception:
            status["render_baseline_updated"] = False

        _update_generation_queue(status, "compose", done=len(scenes), active="", state="done")
        _set_generation_stage(status, "done", 100, "视频生成完成")
        status["done"] = True
        status["running"] = False
        status["queued"] = False

    except Exception as e:
        status = generation_status.get(project_id, {})
        status["running"] = False
        status["queued"] = False
        status["error"] = str(e)
        status["message"] = f"生成失败: {str(e)}"
        stage_key = status.get("stage") or "prepare"
        status["stages"] = _make_generation_stages(stage_key, "error")
        status.setdefault("partial_render_summary", None)
        logs = status.setdefault("logs", [])
        logs.append({"stage": stage_key, "message": status["message"]})
        if len(logs) > 12:
            del logs[:-12]
        import traceback
        traceback.print_exc()

