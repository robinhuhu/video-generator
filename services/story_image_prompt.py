"""Compile durable story-video visual settings into provider-ready prompts."""
from __future__ import annotations

from typing import Any, Dict, Iterable, List


STYLE_DIRECTIVES = {
    "handdrawn_diary": {
        "positive": "hand-drawn diary illustration, white paper texture, marker outlines, soft crayon colors, expressive but clean linework",
        "negative": "photorealistic, 3d render, dense text, watermark, logo",
    },
    "warm_picture_book": {
        "positive": "warm picture-book illustration, gentle palette, soft light, tactile paper texture, emotionally comforting composition",
        "negative": "harsh contrast, horror, watermark, logo, embedded text",
    },
    "ink_wash": {
        "positive": "Chinese ink wash illustration, elegant negative space, rice paper texture, restrained mineral colors",
        "negative": "photorealistic, neon cyberpunk, watermark, logo, embedded text",
    },
    "flat_illustration": {
        "positive": "modern flat editorial illustration, crisp silhouettes, clear visual hierarchy, clean vector-like shapes",
        "negative": "busy background, illegible text, watermark, logo",
    },
    "retro_comic": {
        "positive": "retro comic-book illustration, bold ink contours, halftone texture, cinematic panel composition",
        "negative": "photorealistic, 3d render, speech bubbles, watermark, logo",
    },
    "crayon_healing": {
        "positive": "healing crayon illustration, visible wax texture, playful handcrafted strokes, warm optimistic color palette",
        "negative": "photorealistic, glossy 3d render, watermark, logo, embedded text",
    },
}


def _text(value: Any) -> str:
    return " ".join(str(value or "").split()).strip()


def _profiles(value: Any) -> Iterable[Dict[str, str]]:
    if not isinstance(value, list):
        return []
    normalized: List[Dict[str, str]] = []
    for item in value:
        if not isinstance(item, dict):
            continue
        name = _text(item.get("name"))
        description = _text(item.get("description") or item.get("appearance"))
        if name or description:
            normalized.append({"name": name, "description": description})
    return normalized


def build_story_image_prompt(scene: Dict[str, Any], story_video: Dict[str, Any]) -> Dict[str, Any]:
    """Return positive/negative prompts plus portable style metadata.

    The visual settings are deliberately compiled at job execution time.  A
    creator can therefore alter a project style or character sheet after the
    storyboard is approved without having to rewrite every scene prompt.
    """
    visual = story_video.get("visual", {}) if isinstance(story_video, dict) else {}
    style_id = _text(visual.get("style_preset_id")) or "handdrawn_diary"
    directive = STYLE_DIRECTIVES.get(style_id, STYLE_DIRECTIVES["handdrawn_diary"])
    parts = [_text(scene.get("visual_prompt")), directive["positive"]]
    custom_style = _text(visual.get("custom_style_prompt"))
    if custom_style:
        parts.append(custom_style)
    people = []
    for profile in _profiles(visual.get("character_profiles")):
        label = ": ".join(part for part in (profile["name"], profile["description"]) if part)
        if label:
            people.append(label)
    if people:
        parts.append("Keep recurring characters consistent across scenes: " + "; ".join(people))
    parts.append("vertical 9:16 composition, one clear narrative moment, preserve safe space for top title and bottom subtitles, no visible text in image")
    negative_parts = [directive["negative"], _text(visual.get("negative_prompt"))]
    return {
        "prompt": ". ".join(part.rstrip(".。") for part in parts if part),
        "negative_prompt": ", ".join(part for part in negative_parts if part),
        "style_id": style_id,
        "character_profiles": list(_profiles(visual.get("character_profiles"))),
        "reference_asset_ids": [str(item) for item in (visual.get("reference_asset_ids") or []) if str(item).strip()],
    }
