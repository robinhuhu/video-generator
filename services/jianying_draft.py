"""
Jianying/CapCut draft export helpers.

Exports the current project timeline as a real Jianying draft by using the
`pyJianYingDraft` package, then bundles the draft folder as a zip for download.
"""
from __future__ import annotations

import json
import os
import re
import shutil
from datetime import datetime
from typing import Dict, List, Tuple

from services.ffmpeg_utils import get_duration
from services.audio_ducking import estimate_speech_segments, resolve_ducking_config, duck_gain_from_db

try:
    from pyJianYingDraft import (
        DraftFolder,
        TrackType,
        VideoSegment,
        AudioSegment,
        TextSegment,
        TextStyle,
        TextBorder,
        TextShadow,
        TransitionType,
        trange,
        SEC,
    )

    JIANYING_AVAILABLE = True
except ImportError:  # pragma: no cover - optional dependency
    JIANYING_AVAILABLE = False


def _safe_name(value: str) -> str:
    text = re.sub(r"[\\/:*?\"<>|]+", "_", (value or "").strip())
    text = re.sub(r"\s+", "_", text)
    return text[:80] or "video_generator"


def _pick_scene_visual(scene: Dict) -> str:
    selected = scene.get("i2v_selected", "")
    for item in scene.get("i2v_candidates", []) or []:
        if item.get("id") == selected and os.path.isfile(item.get("path", "")):
            return item.get("path", "")
    for key in ("selected_video", "video", "image", "fallback_image"):
        path = scene.get(key, "")
        if path and os.path.isfile(path):
            return path
    return ""


def _pick_scene_audio(scene: Dict) -> str:
    path = scene.get("audio", "")
    if path and os.path.isfile(path):
        return path
    return ""


def _map_transition(name: str):
    if not JIANYING_AVAILABLE:
        return None
    mapping = {
        "fade": "叠化",
        "dissolve": "叠化",
        "slideleft": "左移",
        "slideright": "右移",
        "slideup": "上移",
        "slidedown": "下移",
        "circleopen": "圆形遮罩",
        "radial": "放射",
        "smoothup": "向上",
        "wipeup": "向上擦除",
        "blur": "模糊",
    }
    target_name = mapping.get((name or "").strip().lower())
    if not target_name:
        return None
    for item in TransitionType:
        if item.name == target_name:
            return item
    return None


def _subtitle_style_from_config(config: Dict):
    style_name = str(config.get("subtitle_style", "default") or "default")
    base_size = max(8.0, min(22.0, float(config.get("font_size", 56) or 56) / 4.8))
    bold = style_name in {"impact", "lively"}
    color = (1.0, 1.0, 1.0)
    border_width = 0.08
    shadow_distance = 5.0
    shadow_diffuse = 18.0

    if style_name == "impact":
        color = (1.0, 0.93, 0.35)
        border_width = 0.12
        shadow_distance = 7.0
    elif style_name == "clean":
        border_width = 0.05
        shadow_distance = 3.0
        shadow_diffuse = 10.0
    elif style_name == "lively":
        color = (0.93, 0.98, 1.0)
        border_width = 0.1

    return {
        "style": TextStyle(
            size=base_size,
            bold=bold,
            color=color,
            align=1,
            auto_wrapping=True,
            max_line_width=0.82,
        ),
        "border": TextBorder(width=border_width, color=(0.0, 0.0, 0.0), alpha=1.0),
        "shadow": TextShadow(
            color=(0.0, 0.0, 0.0),
            alpha=0.75,
            distance=shadow_distance,
            diffuse=shadow_diffuse,
        ),
    }


def _derive_subtitle_events(scenes: List[Dict]) -> List[Dict]:
    events = []
    cursor_ms = 0
    for idx, scene in enumerate(scenes):
        duration_ms = int(round(max(0.1, float(scene.get("duration", 5.0) or 5.0)) * 1000))
        text = ""
        dialogues = scene.get("dialogues", []) or []
        if dialogues:
            text = " ".join(str(item.get("text", "")).strip() for item in dialogues if str(item.get("text", "")).strip())
        if not text:
            text = str(scene.get("script", "") or "").strip()
        if text:
            events.append(
                {
                    "start_ms": cursor_ms,
                    "end_ms": cursor_ms + duration_ms,
                    "text": text,
                    "scene_index": idx,
                }
            )
        cursor_ms += duration_ms
    return events


def _write_srt(path: str, events: List[Dict]):
    def fmt(ms: int) -> str:
        total = max(0, int(ms))
        hours = total // 3600000
        minutes = (total % 3600000) // 60000
        seconds = (total % 60000) // 1000
        millis = total % 1000
        return f"{hours:02d}:{minutes:02d}:{seconds:02d},{millis:03d}"

    with open(path, "w", encoding="utf-8") as f:
        for i, item in enumerate(events, 1):
            f.write(f"{i}\n")
            f.write(f"{fmt(item['start_ms'])} --> {fmt(item['end_ms'])}\n")
            f.write((item.get("text", "") or "").strip() + "\n\n")


def export_jianying_draft(
    *,
    project_id: str,
    project_name: str,
    project_output_dir: str,
    scenes: List[Dict],
    subtitle_events: List[Dict],
    config: Dict,
    bgm_path: str = "",
) -> Dict:
    if not JIANYING_AVAILABLE:
        raise RuntimeError("pyJianYingDraft is not installed")

    os.makedirs(project_output_dir, exist_ok=True)
    drafts_root = os.path.join(project_output_dir, "jianying_drafts")
    os.makedirs(drafts_root, exist_ok=True)

    draft_name = _safe_name(f"{project_name}_{datetime.now().strftime('%Y%m%d_%H%M%S')}")
    width, height = (config.get("resolution", [1080, 1920]) or [1080, 1920])[:2]
    fps = int(config.get("fps", 30) or 30)

    folder = DraftFolder(drafts_root)
    script = folder.create_draft(draft_name, int(width), int(height), fps=fps, allow_replace=True)
    script.add_track(TrackType.video, "主视频")
    script.add_track(TrackType.audio, "旁白")
    script.add_track(TrackType.audio, "BGM")
    script.add_track(TrackType.text, "字幕")

    warnings: List[str] = []
    total_us = 0
    video_count = 0
    narration_count = 0
    transition_count = 0

    for idx, scene in enumerate(scenes):
        duration_sec = max(0.1, float(scene.get("duration", 5.0) or 5.0))
        scene_us = int(round(duration_sec * SEC))
        target_range = trange(total_us, scene_us)

        visual_path = _pick_scene_visual(scene)
        if visual_path:
            video_seg = VideoSegment(visual_path, target_range)
            trans_type = _map_transition(scene.get("transition", ""))
            trans_duration = max(0.0, float(scene.get("transition_duration", 0.0) or 0.0))
            if trans_type and trans_duration > 0 and idx < len(scenes) - 1:
                try:
                    video_seg.add_transition(trans_type, duration=int(round(trans_duration * SEC)))
                    transition_count += 1
                except Exception as exc:
                    warnings.append(f"scene_{idx+1}: transition add failed ({exc})")
            script.add_segment(video_seg, "主视频")
            video_count += 1
        else:
            warnings.append(f"scene_{idx+1}: missing visual asset")

        audio_path = _pick_scene_audio(scene)
        if audio_path:
            audio_len = max(0.05, min(duration_sec, float(get_duration(audio_path) or duration_sec)))
            audio_us = int(round(audio_len * SEC))
            try:
                script.add_segment(
                    AudioSegment(
                        audio_path,
                        trange(total_us, audio_us),
                        source_timerange=trange(0, audio_us),
                        volume=1.0,
                    ),
                    "旁白",
                )
                narration_count += 1
            except Exception as exc:
                warnings.append(f"scene_{idx+1}: narration add failed ({exc})")

        total_us += scene_us

    total_sec = total_us / SEC
    bgm_count = 0
    if bgm_path and os.path.isfile(bgm_path) and total_sec > 0:
        bgm_duration = max(0.1, float(get_duration(bgm_path) or 0.0))
        cursor_sec = 0.0
        bgm_volume = max(0.0, min(1.2, float(config.get("bgm_volume", 0.15) or 0.15)))
        duck_cfg = resolve_ducking_config(config.get("ducking_config", {}), None)
        speech_segments = estimate_speech_segments(scenes) if duck_cfg.get("enabled", False) else []
        while cursor_sec < total_sec - 0.01:
            clip_sec = min(bgm_duration, total_sec - cursor_sec)
            clip_us = int(round(clip_sec * SEC))
            start_us = int(round(cursor_sec * SEC))
            try:
                bgm_seg = AudioSegment(
                    bgm_path,
                    trange(start_us, clip_us),
                    source_timerange=trange(0, clip_us),
                    volume=bgm_volume,
                )
                if speech_segments:
                    duck_gain = max(0.01, min(1.0, duck_gain_from_db(float(duck_cfg.get("ducking_db", -12.0)))))
                    attack_us = int(max(0, int(duck_cfg.get("attack_ms", 120)) * 1000))
                    release_us = int(max(0, int(duck_cfg.get("release_ms", 250)) * 1000))
                    seg_start_ms = int(round(cursor_sec * 1000))
                    seg_end_ms = int(round((cursor_sec + clip_sec) * 1000))

                    bgm_seg.add_keyframe(0, bgm_volume)
                    for speech in speech_segments:
                        speech_start = int(speech.get("start_ms", 0))
                        speech_end = int(speech.get("end_ms", 0))
                        if speech_end <= seg_start_ms or speech_start >= seg_end_ms:
                            continue
                        local_start_us = max(0, (speech_start - seg_start_ms) * 1000)
                        local_end_us = min(clip_us, max(0, (speech_end - seg_start_ms) * 1000))
                        fade_down_us = max(0, local_start_us - attack_us)
                        fade_up_us = min(clip_us, local_end_us + release_us)
                        bgm_seg.add_keyframe(fade_down_us, bgm_volume)
                        bgm_seg.add_keyframe(local_start_us, bgm_volume * duck_gain)
                        bgm_seg.add_keyframe(local_end_us, bgm_volume * duck_gain)
                        bgm_seg.add_keyframe(fade_up_us, bgm_volume)

                script.add_segment(bgm_seg, "BGM")
                bgm_count += 1
            except Exception as exc:
                warnings.append(f"bgm loop add failed ({exc})")
                break
            cursor_sec += clip_sec

    subtitle_events = subtitle_events or _derive_subtitle_events(scenes)
    subtitle_events = [evt for evt in subtitle_events if int(evt.get("end_ms", 0)) > int(evt.get("start_ms", 0))]
    srt_path = ""
    if subtitle_events:
        srt_path = os.path.join(drafts_root, f"{draft_name}.srt")
        _write_srt(srt_path, subtitle_events)
        style_payload = _subtitle_style_from_config(config)
        try:
            script.import_srt(
                srt_path,
                "字幕",
                text_style=style_payload["style"],
            )
        except Exception:
            for evt in subtitle_events:
                start_us = int(evt["start_ms"] * 1000)
                dur_us = max(1000, int((evt["end_ms"] - evt["start_ms"]) * 1000))
                script.add_segment(
                    TextSegment(
                        evt.get("text", ""),
                        trange(start_us, dur_us),
                        style=style_payload["style"],
                        border=style_payload["border"],
                        shadow=style_payload["shadow"],
                    ),
                    "字幕",
                )

    manifest = {
        "schema_version": 1,
        "project_id": project_id,
        "project_name": project_name,
        "draft_name": draft_name,
        "exported_at": datetime.now().isoformat(),
        "resolution": [int(width), int(height)],
        "fps": fps,
        "scene_count": len(scenes),
        "subtitle_count": len(subtitle_events),
        "video_segment_count": video_count,
        "narration_segment_count": narration_count,
        "bgm_segment_count": bgm_count,
        "transition_count": transition_count,
        "bgm_path": bgm_path if os.path.isfile(bgm_path) else "",
        "warnings": warnings,
    }

    draft_dir = os.path.join(drafts_root, draft_name)
    metadata_path = os.path.join(draft_dir, "video_generator_manifest.json")
    script.save()
    with open(metadata_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)

    zip_base = os.path.join(project_output_dir, f"{draft_name}_jianying_draft")
    zip_path = shutil.make_archive(zip_base, "zip", root_dir=drafts_root, base_dir=draft_name)

    return {
        "ok": True,
        "draft_name": draft_name,
        "draft_dir": draft_dir,
        "drafts_root": drafts_root,
        "zip_path": zip_path,
        "subtitle_srt_path": srt_path,
        "manifest_path": metadata_path,
        "manifest": manifest,
    }
