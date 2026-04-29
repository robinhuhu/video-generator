"""
Text sanitization and health checks for encoding governance.
"""
from __future__ import annotations

from typing import Any, Dict, List

# Common mojibake fragments observed in UTF-8/GBK mismatch cases.
_MOJIBAKE_MARKERS = (
    "鏈", "鍙", "锛", "銆", "鈥", "鐨", "鎴", "浠", "鏄", "鍦", "鎵", "寮", "澶", "瑙", "闈",
)
_ABNORMAL_MARKERS = ("Ã", "Â", "Ð", "�")


def _count_markers(text: str) -> int:
    return sum(text.count(m) for m in _MOJIBAKE_MARKERS)


def _cn_char_ratio(text: str) -> float:
    if not text:
        return 0.0
    total = 0
    cn = 0
    for ch in text:
        if ch.isspace():
            continue
        total += 1
        if "\u4e00" <= ch <= "\u9fff":
            cn += 1
    return (cn / total) if total > 0 else 0.0


def looks_mojibake(text: str) -> bool:
    if not text:
        return False
    marker_count = _count_markers(text)
    cn_ratio = _cn_char_ratio(text)
    replacement_count = text.count("\ufffd")
    abnormal_count = sum(text.count(m) for m in _ABNORMAL_MARKERS)
    non_space = max(1, len([c for c in text if not c.isspace()]))
    abnormal_ratio = abnormal_count / non_space
    return (marker_count >= 2 and cn_ratio > 0.35) or replacement_count > 0 or abnormal_ratio > 0.08


def _repair_candidates(text: str) -> List[str]:
    candidates = [text]
    # Best-effort conversion attempts for typical mismatches.
    for src, dst in (("gbk", "utf-8"), ("gb18030", "utf-8"), ("utf-8", "gbk"), ("latin1", "utf-8")):
        try:
            converted = text.encode(src).decode(dst)
            if converted:
                candidates.append(converted)
        except Exception:
            continue
    return candidates


def _score_text(text: str) -> float:
    if not text:
        return 999.0
    marker_penalty = _count_markers(text) * 2.0
    replacement_penalty = text.count("\ufffd") * 20
    cn_penalty = abs(0.65 - _cn_char_ratio(text)) * 1.2
    return marker_penalty + replacement_penalty + cn_penalty


def repair_text(text: str) -> str:
    if not text:
        return text
    candidates = _repair_candidates(text)
    best = min(candidates, key=_score_text)
    return best


def sanitize_text(text: str) -> str:
    if text is None:
        return ""
    if not isinstance(text, str):
        text = str(text)

    normalized = text.replace("\x00", "").strip()
    if looks_mojibake(normalized):
        fixed = repair_text(normalized)
        if _score_text(fixed) < _score_text(normalized):
            return fixed
    return normalized


def sanitize_obj(obj: Any) -> Any:
    if isinstance(obj, str):
        return sanitize_text(obj)
    if isinstance(obj, list):
        return [sanitize_obj(x) for x in obj]
    if isinstance(obj, dict):
        return {k: sanitize_obj(v) for k, v in obj.items()}
    return obj


def collect_text_issues(project_payload: Dict) -> List[Dict[str, Any]]:
    issues: List[Dict[str, Any]] = []
    scenes = (project_payload or {}).get("scenes", []) or []
    for idx, scene in enumerate(scenes):
        script = scene.get("script", "")
        if isinstance(script, str) and looks_mojibake(script):
            issues.append({
                "scene_index": idx,
                "field": "script",
                "message": "script appears garbled",
                "preview": script[:60],
            })

        dialogues = scene.get("dialogues", []) or []
        if isinstance(dialogues, list):
            for d_idx, d in enumerate(dialogues):
                if not isinstance(d, dict):
                    continue
                text = d.get("text", "")
                if isinstance(text, str) and looks_mojibake(text):
                    issues.append({
                        "scene_index": idx,
                        "dialogue_index": d_idx,
                        "field": "dialogues.text",
                        "message": "dialogue text appears garbled",
                        "preview": text[:60],
                    })
    return issues
