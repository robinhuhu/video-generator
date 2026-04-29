"""
Helpers for BGM auto ducking configuration and preview.
"""
import math
from typing import Dict, List


DEFAULT_DUCKING_CONFIG = {
    "enabled": False,
    "ducking_db": -12.0,
    "attack_ms": 120,
    "release_ms": 250,
    "threshold_db": -28.0,
    "ratio": 6.0,
}


def resolve_ducking_config(base: Dict = None, override: Dict = None) -> Dict:
    cfg = dict(DEFAULT_DUCKING_CONFIG)
    if isinstance(base, dict):
        cfg.update(base)
    if isinstance(override, dict):
        cfg.update(override)

    cfg["enabled"] = bool(cfg.get("enabled", False))
    cfg["ducking_db"] = float(cfg.get("ducking_db", -12.0))
    cfg["attack_ms"] = int(cfg.get("attack_ms", 120))
    cfg["release_ms"] = int(cfg.get("release_ms", 250))
    cfg["threshold_db"] = float(cfg.get("threshold_db", -28.0))
    cfg["ratio"] = float(cfg.get("ratio", 6.0))
    return cfg


def validate_ducking_config(config: Dict):
    if not isinstance(config, dict):
        raise ValueError("Ducking config must be an object")

    if "enabled" in config and not isinstance(config["enabled"], bool):
        raise ValueError("enabled must be boolean")

    if "ducking_db" in config:
        value = float(config["ducking_db"])
        if value > 0 or value < -40:
            raise ValueError("ducking_db must be between -40 and 0")

    if "attack_ms" in config:
        value = int(config["attack_ms"])
        if value < 1 or value > 5000:
            raise ValueError("attack_ms must be between 1 and 5000")

    if "release_ms" in config:
        value = int(config["release_ms"])
        if value < 1 or value > 10000:
            raise ValueError("release_ms must be between 1 and 10000")

    if "threshold_db" in config:
        value = float(config["threshold_db"])
        if value > 0 or value < -80:
            raise ValueError("threshold_db must be between -80 and 0")

    if "ratio" in config:
        value = float(config["ratio"])
        if value < 1.0 or value > 20.0:
            raise ValueError("ratio must be between 1.0 and 20.0")


def threshold_linear_from_db(threshold_db: float) -> float:
    # FFmpeg sidechaincompress threshold uses linear amplitude (0..1).
    linear = math.pow(10.0, threshold_db / 20.0)
    return max(0.0001, min(1.0, linear))


def duck_gain_from_db(ducking_db: float) -> float:
    gain = math.pow(10.0, ducking_db / 20.0)
    return max(0.01, min(1.0, gain))


def estimate_speech_segments(scenes: List[Dict]) -> List[Dict]:
    """
    Lightweight speech activity estimate from scene metadata.
    Used for preview only.
    """
    segments = []
    cursor = 0.0
    for i, scene in enumerate(scenes):
        duration = float(scene.get("duration", 5.0) or 5.0)
        script = (scene.get("script") or "").strip()
        dialogues = scene.get("dialogues") or []
        has_speech = bool(script) or (isinstance(dialogues, list) and len(dialogues) > 0)

        if has_speech:
            start = cursor + min(0.15, duration * 0.1)
            end = cursor + max(0.2, duration - min(0.1, duration * 0.08))
            if end > start:
                segments.append(
                    {
                        "scene_index": i,
                        "start_ms": int(start * 1000),
                        "end_ms": int(end * 1000),
                    }
                )

        cursor += duration
        if i < len(scenes) - 1:
            cursor -= float(scene.get("transition_duration", 0.8) or 0.8)

    return segments
