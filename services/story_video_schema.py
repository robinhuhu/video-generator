"""Schema helpers for the copy-to-story-video workflow.

This module intentionally contains no model-provider or rendering logic.  It
defines the durable project contract that later workflow phases build on.
"""
from __future__ import annotations

import copy
from typing import Any, Dict


STORY_VIDEO_SCHEMA_VERSION = 1
SUPPORTED_RATIOS = {"9:16", "3:4", "1:1", "16:9"}
SUPPORTED_PLATFORMS = {"douyin", "xiaohongshu", "kuaishou", "general"}
SUPPORTED_WORKFLOW_STAGES = {
    "draft",
    "storyboard",
    "image_generation",
    "image_review",
    "render_preview",
    "render_final",
    "completed",
}


STYLE_PRESETS = [
    {
        "id": "handdrawn_diary",
        "name": "手绘日记漫画",
        "description": "白底、马克笔线条、低饱和蜡笔配色，适合故事口播。",
        "render_hint": "line_reveal",
    },
    {
        "id": "warm_picture_book",
        "name": "温暖绘本",
        "description": "柔和配色与留白构图，适合亲情、治愈与成长故事。",
        "render_hint": "slow_push",
    },
    {
        "id": "ink_wash",
        "name": "国风水墨",
        "description": "水墨留白与淡彩，适合传统文化和情绪表达。",
        "render_hint": "pan_right",
    },
    {
        "id": "flat_illustration",
        "name": "扁平插画",
        "description": "画面信息清晰、识别度高，适合知识和产品类内容。",
        "render_hint": "card_slide",
    },
    {
        "id": "retro_comic",
        "name": "复古漫画",
        "description": "网点与粗线条表现，适合反转、观点和剧情内容。",
        "render_hint": "comic_wipe",
    },
    {
        "id": "crayon_healing",
        "name": "治愈蜡笔",
        "description": "儿童蜡笔肌理与明快色彩，适合轻松温暖的叙事。",
        "render_hint": "slow_push",
    },
]


def default_story_video_config() -> Dict[str, Any]:
    """Return a fresh default config for a copy-to-video project."""
    return {
        "schema_version": STORY_VIDEO_SCHEMA_VERSION,
        "workflow_stage": "draft",
        "source": {
            "title": "",
            "copy": "",
            "platform": "douyin",
            "target_duration_sec": 60,
            "ratio": "9:16",
            "resolution": [1080, 1920],
            "fps": 30,
        },
        "visual": {
            "style_preset_id": "handdrawn_diary",
            "custom_style_prompt": "",
            "negative_prompt": "",
            "character_profiles": [],
            "reference_asset_ids": [],
        },
        "storyboard": {
            "version": 0,
            "scene_ids": [],
            "generated_at": "",
            "confirmed_at": "",
        },
        "render": {
            "template_id": "story_default",
            "caption_enabled": True,
            "voiceover_mode": "post",
            "bgm_mode": "optional",
            "safe_area": "douyin",
        },
        "audio": {
            "voiceover_path": "",
            "voiceover_name": "",
            "voiceover_duration_sec": 0,
            "fit_mode": "keep_timing",
            "voiceover_offset_sec": 0,
            "voiceover_volume": 1.0,
            "voiceover_trim_start_sec": 0,
            "voiceover_trim_end_sec": 0,
            "voiceover_fade_in_sec": 0,
            "voiceover_fade_out_sec": 0,
        },
        "jobs": [],
    }


def _deep_merge(base: Dict[str, Any], patch: Dict[str, Any]) -> Dict[str, Any]:
    result = copy.deepcopy(base)
    for key, value in patch.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


def normalize_story_video_config(value: Any) -> Dict[str, Any]:
    """Migrate a persisted value and fill all non-breaking defaults."""
    source = value if isinstance(value, dict) else {}
    result = _deep_merge(default_story_video_config(), source)
    result["schema_version"] = STORY_VIDEO_SCHEMA_VERSION
    return result


def validate_story_video_patch(patch: Any) -> Dict[str, Any]:
    """Validate a partial update and return a normalized full config."""
    if not isinstance(patch, dict):
        raise ValueError("story_video must be an object")
    candidate = normalize_story_video_config(patch)
    source = candidate["source"]
    visual = candidate["visual"]
    storyboard = candidate["storyboard"]
    render = candidate["render"]
    audio = candidate["audio"]

    if source["platform"] not in SUPPORTED_PLATFORMS:
        raise ValueError("source.platform is unsupported")
    if source["ratio"] not in SUPPORTED_RATIOS:
        raise ValueError("source.ratio is unsupported")
    if not isinstance(source["target_duration_sec"], (int, float)) or not 5 <= source["target_duration_sec"] <= 600:
        raise ValueError("source.target_duration_sec must be between 5 and 600")
    if not isinstance(source["resolution"], list) or len(source["resolution"]) != 2 or any(
        not isinstance(item, int) or item <= 0 for item in source["resolution"]
    ):
        raise ValueError("source.resolution must contain two positive integers")
    if not isinstance(source["fps"], int) or not 1 <= source["fps"] <= 60:
        raise ValueError("source.fps must be between 1 and 60")
    if candidate["workflow_stage"] not in SUPPORTED_WORKFLOW_STAGES:
        raise ValueError("workflow_stage is unsupported")
    if visual["style_preset_id"] not in {item["id"] for item in STYLE_PRESETS}:
        raise ValueError("visual.style_preset_id is unsupported")
    if not isinstance(visual["custom_style_prompt"], str) or not isinstance(visual["negative_prompt"], str):
        raise ValueError("visual prompt fields must be strings")
    if not isinstance(visual["character_profiles"], list) or not all(isinstance(item, dict) for item in visual["character_profiles"]):
        raise ValueError("visual.character_profiles must be an array")
    if not isinstance(visual["reference_asset_ids"], list) or not all(
        isinstance(item, str) and item.strip() for item in visual["reference_asset_ids"]
    ):
        raise ValueError("visual.reference_asset_ids must be an array of asset ids")
    if not isinstance(storyboard["scene_ids"], list) or not all(isinstance(item, str) for item in storyboard["scene_ids"]):
        raise ValueError("storyboard.scene_ids must be an array of strings")
    if not isinstance(storyboard["version"], int) or storyboard["version"] < 0:
        raise ValueError("storyboard.version must be a non-negative integer")
    if render["voiceover_mode"] not in {"post", "tts", "uploaded"}:
        raise ValueError("render.voiceover_mode is unsupported")
    if render["bgm_mode"] not in {"none", "optional", "required"}:
        raise ValueError("render.bgm_mode is unsupported")
    if audio["fit_mode"] not in {"keep_timing", "fit_to_voiceover"}:
        raise ValueError("audio.fit_mode is unsupported")
    if not isinstance(audio["voiceover_path"], str) or not isinstance(audio["voiceover_name"], str):
        raise ValueError("audio voiceover fields must be strings")
    for key, lower, upper in (
        ("voiceover_duration_sec", 0, 7200), ("voiceover_offset_sec", 0, 120), ("voiceover_volume", 0, 2),
        ("voiceover_trim_start_sec", 0, 7200), ("voiceover_trim_end_sec", 0, 7200),
        ("voiceover_fade_in_sec", 0, 30), ("voiceover_fade_out_sec", 0, 30),
    ):
        if not isinstance(audio[key], (int, float)) or not lower <= audio[key] <= upper:
            raise ValueError(f"audio.{key} is out of range")
    trim_end = float(audio["voiceover_trim_end_sec"] or 0)
    if trim_end and trim_end <= float(audio["voiceover_trim_start_sec"]):
        raise ValueError("audio.voiceover_trim_end_sec must be after trim start")
    if not isinstance(candidate["jobs"], list):
        raise ValueError("jobs must be an array")
    return candidate
