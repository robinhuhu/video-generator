"""
Auto pacing engine for scene duration recommendation.
"""
from copy import deepcopy
from typing import Dict, List, Optional, Tuple


DEFAULT_PACING_CONFIG = {
    "min_scene_sec": 1.8,
    "max_scene_sec": 12.0,
    "speech_factor": 1.05,
    "pause_bonus_by_punctuation": {
        "comma": 0.15,
        "period": 0.35,
        "question": 0.35,
        "exclamation": 0.35,
    },
    "dialogue_turn_bonus": 0.2,
    "keyword_bonus": 0.25,
    "transition_guard_sec": 0.4,
    "target_total_duration_sec": None,
    "keywords": ["重点", "注意", "核心", "结论", "关键", "建议", "风险"],
    "mode": "balanced",
}


def _merge_pacing_config(base: Optional[Dict], override: Optional[Dict]) -> Dict:
    config = deepcopy(DEFAULT_PACING_CONFIG)
    if isinstance(base, dict):
        config.update(base)
    if isinstance(override, dict):
        config.update(override)
    return config


def _weighted_text_length(text: str) -> float:
    total = 0.0
    for ch in text:
        if "\u4e00" <= ch <= "\u9fff":
            total += 1.0
        elif ch.strip():
            total += 0.5
    return total


def _estimate_tts_duration_sec(text: str) -> float:
    length = _weighted_text_length(text)
    if length <= 0:
        return 0.0
    # Empirical value for mixed Chinese script narration speed.
    return max(0.8, length / 4.5)


def _extract_scene_text(scene: Dict) -> Tuple[str, int]:
    dialogues = scene.get("dialogues") or []
    if isinstance(dialogues, list) and dialogues:
        texts = []
        for d in dialogues:
            if isinstance(d, dict):
                texts.append((d.get("text") or "").strip())
        merged = " ".join(t for t in texts if t)
        return merged.strip(), len([t for t in texts if t])
    return (scene.get("script") or "").strip(), 0


def _punctuation_bonus(text: str, config: Dict) -> float:
    if not text:
        return 0.0
    bonus_map = config.get("pause_bonus_by_punctuation", {}) or {}
    comma_count = text.count("，") + text.count(",")
    period_count = text.count("。") + text.count(".")
    question_count = text.count("？") + text.count("?")
    exclamation_count = text.count("！") + text.count("!")
    return (
        comma_count * float(bonus_map.get("comma", 0.0))
        + period_count * float(bonus_map.get("period", 0.0))
        + question_count * float(bonus_map.get("question", 0.0))
        + exclamation_count * float(bonus_map.get("exclamation", 0.0))
    )


def _keyword_bonus(text: str, config: Dict) -> float:
    keywords = config.get("keywords", []) or []
    if not text or not keywords:
        return 0.0
    matched = any(k and (k in text) for k in keywords)
    return float(config.get("keyword_bonus", 0.0)) if matched else 0.0


def _apply_target_total(raw_durations: List[float], target_total: Optional[float]) -> List[float]:
    if not target_total or target_total <= 0:
        return raw_durations
    current_total = sum(raw_durations)
    if current_total <= 0:
        return raw_durations
    scale = target_total / current_total
    return [max(0.1, d * scale) for d in raw_durations]


def recommend_scene_durations(
    scenes: List[Dict],
    base_pacing: Optional[Dict] = None,
    override_pacing: Optional[Dict] = None,
) -> Dict:
    config = _merge_pacing_config(base_pacing, override_pacing)
    min_scene = float(config.get("min_scene_sec", 1.8))
    max_scene = float(config.get("max_scene_sec", 12.0))
    speech_factor = float(config.get("speech_factor", 1.05))
    turn_bonus = float(config.get("dialogue_turn_bonus", 0.2))
    guard = float(config.get("transition_guard_sec", 0.4))

    raw = []
    recs = []
    for i, scene in enumerate(scenes):
        text, turn_count = _extract_scene_text(scene)
        tts_hint = float(scene.get("tts_duration_sec", 0.0) or 0.0)
        if tts_hint > 0:
            base_sec = tts_hint
            source = "tts_hint"
        elif text:
            base_sec = _estimate_tts_duration_sec(text)
            source = "text_estimate"
        else:
            base_sec = float(scene.get("duration", 5.0) or 5.0)
            source = "existing_duration"

        p_bonus = _punctuation_bonus(text, config)
        d_bonus = max(0, turn_count - 1) * turn_bonus
        k_bonus = _keyword_bonus(text, config)

        transition_duration = float(scene.get("transition_duration", 0.8) or 0.8)
        guard_floor = transition_duration + guard
        score = base_sec * speech_factor + p_bonus + d_bonus + k_bonus
        recommended = max(min_scene, min(max_scene, score))
        recommended = max(recommended, guard_floor)

        raw.append(recommended)
        recs.append(
            {
                "scene_index": i,
                "current_duration": float(scene.get("duration", 5.0) or 5.0),
                "recommended_duration": round(recommended, 2),
                "reasons": [
                    f"base={base_sec:.2f}({source})",
                    f"speech_factor={speech_factor:.2f}",
                    f"punctuation_bonus={p_bonus:.2f}",
                    f"dialogue_turn_bonus={d_bonus:.2f}",
                    f"keyword_bonus={k_bonus:.2f}",
                    f"transition_guard_floor={guard_floor:.2f}",
                ],
            }
        )

    target_total = config.get("target_total_duration_sec")
    scaled = _apply_target_total(raw, float(target_total) if target_total else None)
    if scaled != raw:
        for i, d in enumerate(scaled):
            recs[i]["recommended_duration"] = round(d, 2)
            recs[i]["reasons"].append(f"scaled_to_target_total={float(target_total):.2f}")

    return {
        "pacing_config": config,
        "scene_recommendations": recs,
        "estimated_total_duration": round(sum(r["recommended_duration"] for r in recs), 2),
    }


def apply_recommended_durations(
    scenes: List[Dict],
    recommendations: List[Dict],
    apply_indices: Optional[List[int]] = None,
) -> List[Dict]:
    index_set = set(apply_indices) if apply_indices else None
    updated = deepcopy(scenes)
    by_index = {int(r["scene_index"]): float(r["recommended_duration"]) for r in recommendations}

    for i, scene in enumerate(updated):
        if i not in by_index:
            continue
        if index_set is not None and i not in index_set:
            continue
        scene["duration"] = round(by_index[i], 2)
    return updated
