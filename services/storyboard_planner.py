"""Deterministic phase-1 planner for copy-to-storyboard projects.

The planner deliberately runs locally so users can edit and validate a
storyboard before configuring a paid LLM or image generation provider.
"""
from __future__ import annotations

import re
import uuid
from typing import Any, Dict, List


def _clean_text(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def _split_long_beat(text: str, limit: int = 52) -> List[str]:
    if len(text) <= limit:
        return [text]
    parts = [part.strip(" ，,;；") for part in re.split(r"(?<=[，,；;])", text) if part.strip(" ，,;；")]
    if len(parts) <= 1:
        return [text[i:i + limit] for i in range(0, len(text), limit)]
    groups, current = [], ""
    for part in parts:
        if current and len(current) + len(part) > limit:
            groups.append(current)
            current = part
        else:
            current += part
    if current:
        groups.append(current)
    return groups


def split_copy_into_beats(copy_text: Any) -> List[str]:
    """Split Chinese copy at paragraph and natural sentence boundaries."""
    text = _clean_text(copy_text)
    if not text:
        return []
    raw = re.split(r"(?<=[。！？!?])|\n+", text)
    beats = []
    for part in raw:
        cleaned = _clean_text(part)
        if cleaned:
            beats.extend(_split_long_beat(cleaned))
    return beats


def _caption(text: str, limit: int = 26) -> str:
    if len(text) <= limit:
        return text
    cut = text.rfind("，", 0, limit + 1)
    if cut < max(8, limit // 2):
        cut = limit
    return f"{text[:cut].rstrip('，,')}\n{text[cut:].lstrip('，,')}"


def _text_weight(text: str) -> float:
    return sum(1.0 if "\u4e00" <= char <= "\u9fff" else 0.5 for char in text if not char.isspace())


def _durations(beats: List[str], target_duration_sec: float) -> List[float]:
    if not beats:
        return []
    raw = [max(2.6, min(9.5, _text_weight(beat) / 4.2 + 1.4)) for beat in beats]
    natural_total = sum(raw)
    target = max(5.0, min(float(target_duration_sec or natural_total), 600.0))
    scale = min(1.35, max(0.75, target / natural_total)) if natural_total else 1.0
    return [round(max(2.3, min(10.5, item * scale)), 2) for item in raw]


def plan_storyboard(copy_text: Any, title: Any = "", style_name: Any = "手绘日记漫画", target_duration_sec: float = 60) -> Dict[str, Any]:
    beats = split_copy_into_beats(copy_text)
    if not beats:
        raise ValueError("请先输入至少一句文案")
    if len(beats) > 30:
        raise ValueError("文案拆分后超过 30 个分镜，请先缩短文案或分成多个项目")
    durations = _durations(beats, target_duration_sec)
    title_text = _clean_text(title)
    style = _clean_text(style_name) or "手绘日记漫画"
    scenes = []
    for index, (beat, duration) in enumerate(zip(beats, durations), start=1):
        scene_id = f"story_{index:02d}_{uuid.uuid4().hex[:6]}"
        prompt = f"{style}，竖版短视频插画，9:16 构图，画面表现：{beat}。主体清晰，保留上方标题和下方字幕安全区，无水印、无文字。"
        if title_text:
            prompt = f"《{title_text}》主题，{prompt}"
        scenes.append({
            "id": scene_id,
            "order": index,
            "source_text": beat,
            "caption": _caption(beat),
            "narration": beat,
            "visual_prompt": prompt,
            "visual_hint": f"围绕“{beat[:28]}”设计单一、清晰、可画的叙事画面。",
            "duration": duration,
            "shot": "story_beat",
        })
    return {"scenes": scenes, "scene_count": len(scenes), "estimated_duration": round(sum(durations), 2), "planner": "local_rule_based_v1"}
