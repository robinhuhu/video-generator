"""Non-destructive image transform contract shared by editor and renderer."""
from __future__ import annotations

from typing import Any, Dict


DEFAULT_IMAGE_TRANSFORM = {
    "scale": 1.0, "position_x": 0.0, "position_y": 0.0,
    "focus_x": 50.0, "focus_y": 50.0,
    "brightness": 0.0, "contrast": 1.0, "saturation": 1.0,
}

LIMITS = {
    "scale": (0.5, 3.0), "position_x": (-100.0, 100.0), "position_y": (-100.0, 100.0),
    "focus_x": (0.0, 100.0), "focus_y": (0.0, 100.0),
    "brightness": (-0.5, 0.5), "contrast": (0.5, 1.8), "saturation": (0.0, 2.0),
}


def normalize_image_transform(value: Any) -> Dict[str, float]:
    source = value if isinstance(value, dict) else {}
    result = dict(DEFAULT_IMAGE_TRANSFORM)
    for key, (minimum, maximum) in LIMITS.items():
        try:
            number = float(source.get(key, result[key]))
        except (TypeError, ValueError):
            number = result[key]
        result[key] = round(max(minimum, min(maximum, number)), 3)
    return result


def validate_image_transform(value: Any) -> Dict[str, float]:
    if not isinstance(value, dict):
        raise ValueError("image_transform must be an object")
    unknown = set(value) - set(DEFAULT_IMAGE_TRANSFORM)
    if unknown:
        raise ValueError(f"unsupported image transform fields: {', '.join(sorted(unknown))}")
    if any(not isinstance(raw, (int, float)) for raw in value.values()):
        raise ValueError("image transform values must be numbers")
    return normalize_image_transform(value)
