from __future__ import annotations

import json
import os
import re
import subprocess
from typing import Any, Dict, List, Tuple

from services.ffmpeg_utils import find_ffprobe
from services.text_sanitizer import looks_mojibake


DEFAULT_SUBTITLE_CHAR_LIMIT = 56


def _is_readable_script(text: str) -> bool:
    if not isinstance(text, str):
        return False
    s = text.strip()
    if not s:
        return True
    if looks_mojibake(s):
        return False
    # Must contain at least one CJK/letter/digit.
    return bool(re.search(r"[\u4e00-\u9fffA-Za-z0-9]", s))


def run_preflight_checks(config: Dict[str, Any], scenes: List[Dict[str, Any]]) -> Dict[str, Any]:
    errors: List[Dict[str, Any]] = []
    warnings: List[Dict[str, Any]] = []

    subtitle_limit = int(config.get("subtitle_char_limit", DEFAULT_SUBTITLE_CHAR_LIMIT) or DEFAULT_SUBTITLE_CHAR_LIMIT)
    bgm_path = (config.get("bgm_path") or "").strip()
    ducking_enabled = bool((config.get("ducking_config") or {}).get("enabled", False))

    has_any_narration = False
    for idx, scene in enumerate(scenes):
        image = (scene.get("image") or "").strip()
        script = (scene.get("script") or "").strip()
        duration = float(scene.get("duration", 0) or 0)

        if not image:
            errors.append({"scene_index": idx, "field": "image", "code": "missing_image", "message": "分镜缺少图片"})
        elif not os.path.isfile(image):
            errors.append({"scene_index": idx, "field": "image", "code": "missing_image_file", "message": "图片文件不存在", "path": image})

        if not _is_readable_script(script):
            errors.append({"scene_index": idx, "field": "script", "code": "invalid_script", "message": "脚本文本不可读或疑似乱码"})

        if script and len(script) > subtitle_limit:
            errors.append(
                {
                    "scene_index": idx,
                    "field": "script",
                    "code": "subtitle_overflow",
                    "message": f"字幕文本偏长（{len(script)} 字 > 阈值 {subtitle_limit}）",
                }
            )
        if script.strip():
            has_any_narration = True

        if duration < 1.0 or duration > 20.0:
            errors.append(
                {
                    "scene_index": idx,
                    "field": "duration",
                    "code": "duration_abnormal",
                    "message": f"分镜时长异常（{duration:.2f}s，建议 1-20s）",
                }
            )

        dialogues = scene.get("dialogues") or []
        if isinstance(dialogues, list):
            for d_idx, item in enumerate(dialogues):
                if not isinstance(item, dict):
                    continue
                d_text = (item.get("text") or "").strip()
                if not _is_readable_script(d_text):
                    errors.append(
                        {
                            "scene_index": idx,
                            "dialogue_index": d_idx,
                            "field": "dialogues.text",
                            "code": "invalid_dialogue",
                            "message": "对白文本不可读或疑似乱码",
                        }
                    )
                if d_text and len(d_text) > subtitle_limit:
                    errors.append(
                        {
                            "scene_index": idx,
                            "dialogue_index": d_idx,
                            "field": "dialogues.text",
                            "code": "subtitle_overflow",
                            "message": f"对白文本偏长（{len(d_text)} 字 > 阈值 {subtitle_limit}）",
                        }
                    )
                if d_text.strip():
                    has_any_narration = True

    if bgm_path and not os.path.isfile(bgm_path):
        errors.append({"field": "bgm_path", "code": "missing_bgm_file", "message": "BGM 文件不存在", "path": bgm_path})

    bgm_volume = float(config.get("bgm_volume", 0.15) or 0.15)
    if bgm_volume > 0.35:
        errors.append(
            {
                "field": "bgm_volume",
                "code": "bgm_too_loud",
                "message": f"BGM 音量过高（{bgm_volume:.2f}，建议 <= 0.35）",
            }
        )

    if ducking_enabled and not bgm_path:
        warnings.append({"field": "ducking_config.enabled", "code": "ducking_without_bgm", "message": "已启用 Ducking，但未设置 BGM，实际不会生效"})

    if not has_any_narration:
        errors.append(
            {
                "field": "narration",
                "code": "no_narration",
                "message": "未检测到可用配音文本（script/dialogues 均为空）",
            }
        )

    fix_actions: List[Dict[str, Any]] = []
    codes = {x.get("code", "") for x in errors if isinstance(x, dict)}
    if "subtitle_overflow" in codes:
        fix_actions.append({"action": "trim_subtitle", "label": "自动裁剪超长字幕", "scope": "all_scenes"})
    if "duration_abnormal" in codes:
        fix_actions.append({"action": "normalize_duration", "label": "自动规范分镜时长", "scope": "all_scenes"})
    if "no_narration" in codes:
        fix_actions.append({"action": "fill_narration_stub", "label": "自动填充旁白模板", "scope": "all_scenes"})
    if "bgm_too_loud" in codes:
        fix_actions.append({"action": "lower_bgm", "label": "自动降低 BGM 音量", "scope": "project"})

    return {
        "ok": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "fix_actions": fix_actions,
        "summary": {
            "scene_count": len(scenes),
            "error_count": len(errors),
            "warning_count": len(warnings),
            "fix_action_count": len(fix_actions),
        },
    }


def _run_cmd(cmd: List[str], timeout_sec: int = 60) -> Tuple[int, str, str]:
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout_sec)
        return p.returncode, p.stdout or "", p.stderr or ""
    except Exception as e:
        return 1, "", str(e)





def _ffprobe_duration(path: str) -> float:
    ffprobe = find_ffprobe()
    cmd = [
        ffprobe,
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "json",
        path,
    ]
    code, out, _ = _run_cmd(cmd, timeout_sec=20)
    if code != 0:
        return 0.0
    try:
        data = json.loads(out)
        return float(data.get("format", {}).get("duration", 0.0) or 0.0)
    except Exception:
        return 0.0


def _measure_black_ratio(video_path: str, duration_sec: float) -> float:
    if duration_sec <= 0:
        return 0.0
    cmd = [
        "ffmpeg",
        "-hide_banner",
        "-i",
        video_path,
        "-vf",
        "blackdetect=d=0.15:pix_th=0.10",
        "-an",
        "-f",
        "null",
        "-",
    ]
    _, _, err = _run_cmd(cmd, timeout_sec=180)
    total_black = 0.0
    for line in err.splitlines():
        m = re.search(r"black_duration:(\d+(?:\.\d+)?)", line)
        if m:
            total_black += float(m.group(1))
    return max(0.0, min(1.0, total_black / duration_sec))


def _measure_silence_ratio(video_path: str, duration_sec: float) -> float:
    if duration_sec <= 0:
        return 0.0
    cmd = [
        "ffmpeg",
        "-hide_banner",
        "-i",
        video_path,
        "-af",
        "silencedetect=n=-45dB:d=0.20",
        "-vn",
        "-f",
        "null",
        "-",
    ]
    _, _, err = _run_cmd(cmd, timeout_sec=180)
    total_silence = 0.0
    for line in err.splitlines():
        m = re.search(r"silence_duration:\s*(\d+(?:\.\d+)?)", line)
        if m:
            total_silence += float(m.group(1))
    return max(0.0, min(1.0, total_silence / duration_sec))


def _subtitle_coverage_ratio(scenes_subtitle_data: List[Dict[str, Any]], duration_sec: float) -> float:
    if duration_sec <= 0:
        return 0.0
    total_ms = 0
    for scene in scenes_subtitle_data or []:
        words = scene.get("word_timestamps", []) or []
        if not words:
            continue
        # Merge by scene envelope to avoid counting per-character overlaps.
        start = int(words[0].get("offset_ms", 0)) + int(scene.get("offset_ms", 0))
        end_word = words[-1]
        end = int(end_word.get("offset_ms", 0)) + int(end_word.get("duration_ms", 0)) + int(scene.get("offset_ms", 0))
        if end > start:
            total_ms += end - start
    return max(0.0, min(1.0, (total_ms / 1000.0) / duration_sec))


def _has_any_subtitle_content(scenes_subtitle_data: List[Dict[str, Any]]) -> bool:
    for scene in scenes_subtitle_data or []:
        if scene.get("word_timestamps"):
            return True
    return False


def run_post_generation_checks(
    output_path: str,
    scenes_subtitle_data: List[Dict[str, Any]],
    report_path: str,
) -> Dict[str, Any]:
    duration_sec = _ffprobe_duration(output_path)
    black_ratio = _measure_black_ratio(output_path, duration_sec)
    silence_ratio = _measure_silence_ratio(output_path, duration_sec)
    subtitle_coverage = _subtitle_coverage_ratio(scenes_subtitle_data, duration_sec)
    subtitle_enabled = _has_any_subtitle_content(scenes_subtitle_data)

    checks = {
        "duration_ok": duration_sec > 0.1,
        "black_frame_ok": black_ratio <= 0.20,
        "silence_ok": silence_ratio <= 0.35,
        "subtitle_coverage_ok": (subtitle_coverage >= 0.20) if subtitle_enabled else True,
    }

    report = {
        "metrics": {
            "duration_sec": round(duration_sec, 3),
            "black_frame_ratio": round(black_ratio, 4),
            "silence_ratio": round(silence_ratio, 4),
            "subtitle_coverage_ratio": round(subtitle_coverage, 4),
        },
        "checks": checks,
        "passed": all(checks.values()),
    }

    os.makedirs(os.path.dirname(report_path), exist_ok=True)
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    return report
