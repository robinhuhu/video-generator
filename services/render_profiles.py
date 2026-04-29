from __future__ import annotations

from typing import Dict


RENDER_PROFILES: Dict[str, Dict[str, str]] = {
    "draft": {
        "video_crf": 24,
        "video_preset": "veryfast",
        "audio_bitrate": "128k",
    },
    "publish": {
        "video_crf": 20,
        "video_preset": "medium",
        "audio_bitrate": "160k",
    },
    "high": {
        "video_crf": 18,
        "video_preset": "slow",
        "audio_bitrate": "192k",
    },
}

DEFAULT_RENDER_PROFILE = "publish"


def normalize_render_profile(value: str) -> str:
    key = (value or "").strip().lower()
    if key in RENDER_PROFILES:
        return key
    return DEFAULT_RENDER_PROFILE


def get_render_params(profile: str) -> Dict[str, str]:
    return dict(RENDER_PROFILES[normalize_render_profile(profile)])
