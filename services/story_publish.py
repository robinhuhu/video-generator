"""Build a small, portable publishing package for a completed story video."""
from __future__ import annotations

import os
import re
import shutil
import json
from datetime import datetime
from typing import Any, Dict

from services.ffmpeg_utils import find_ffmpeg, probe_media, run_ffmpeg


def _clean_line(value: Any, limit: int) -> str:
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    return text[:limit].rstrip("，。！？；、 ")


def _hashtags(title: str, copy: str, style_id: str) -> list[str]:
    source = f"{title} {copy}"
    tags = ["#抖音", "#短视频", "#故事分享"]
    if any(word in source for word in ("成长", "人生", "治愈", "温暖")):
        tags.append("#成长感悟")
    if any(word in source for word in ("职场", "工作", "老板", "公司")):
        tags.append("#职场")
    if "知识" in source or "科普" in source:
        tags.append("#知识分享")
    style_tags = {"handdrawn_diary": "#手绘动画", "warm_picture_book": "#绘本", "ink_wash": "#国风", "retro_comic": "#漫画"}
    if style_id in style_tags:
        tags.append(style_tags[style_id])
    return list(dict.fromkeys(tags))[:6]


def _fps(stream: Dict[str, Any]) -> float:
    raw = str(stream.get("avg_frame_rate") or stream.get("r_frame_rate") or "0/1")
    try:
        numerator, denominator = raw.split("/", 1)
        return float(numerator) / max(float(denominator), 1.0)
    except (ValueError, ZeroDivisionError):
        return 0.0


def _quality_report(final_path: str) -> Dict[str, Any]:
    report_path = os.path.join(os.path.dirname(final_path), "story_final_quality_report.json")
    try:
        with open(report_path, "r", encoding="utf-8") as file:
            result = json.load(file)
        return result if isinstance(result, dict) else {}
    except (OSError, ValueError):
        return {}


def inspect_story_publish(project: Dict[str, Any], final_path: str) -> Dict[str, Any]:
    story = project.get("story_video", {}) or {}
    source = story.get("source", {}) or {}
    visual = story.get("visual", {}) or {}
    title = _clean_line(source.get("title") or project.get("video_title"), 30) or "我的故事视频"
    copy = _clean_line(source.get("copy"), 120)
    media = probe_media(final_path)
    streams = media.get("streams", []) if isinstance(media.get("streams"), list) else []
    video = next((stream for stream in streams if stream.get("codec_type") == "video"), {})
    audio = next((stream for stream in streams if stream.get("codec_type") == "audio"), {})
    try:
        duration = round(float((media.get("format", {}) or {}).get("duration", 0) or 0), 2)
    except (TypeError, ValueError):
        duration = 0.0
    fps = round(_fps(video), 3)
    report = _quality_report(final_path)
    voiceover = (story.get("audio", {}) or {}).get("voiceover_path", "")
    checks = {
        "final_video_ready": bool(os.path.isfile(final_path)),
        "vertical_resolution_ok": int(video.get("width", 0) or 0) == 1080 and int(video.get("height", 0) or 0) == 1920,
        "frame_rate_ok": 24 <= fps <= 60,
        "h264_video_ok": str(video.get("codec_name", "")).lower() == "h264",
        "audio_stream_ok": bool(audio),
        "vertical_duration_ok": 5 <= duration <= 600 if duration else False,
        "quality_report_ready": bool(report),
        "post_render_quality_passed": bool(report.get("passed", False)),
        "title_ready": bool(title),
    }
    return {
        "title": title,
        "caption": _clean_line(copy, 90) or title,
        "hashtags": _hashtags(title, copy, visual.get("style_preset_id", "")),
        "duration_sec": duration,
        "technical": {"width": int(video.get("width", 0) or 0), "height": int(video.get("height", 0) or 0), "fps": fps, "video_codec": video.get("codec_name", ""), "audio_codec": audio.get("codec_name", "")},
        "quality_report": report or None,
        "has_uploaded_voiceover": bool(voiceover and os.path.isfile(voiceover)),
        "checks": checks,
        "ready": all(checks.values()),
    }


def build_story_publish_package(project: Dict[str, Any], final_path: str, output_dir: str) -> Dict[str, Any]:
    if not os.path.isfile(final_path):
        raise ValueError("请先完成 1080P 正式渲染")
    info = inspect_story_publish(project, final_path)
    if not info["ready"]:
        failed = [key for key, value in info["checks"].items() if not value]
        raise ValueError("正式成片未通过发布验收：" + ", ".join(failed))
    package_dir = os.path.join(output_dir, "story_publish_package")
    os.makedirs(package_dir, exist_ok=True)
    video_name = "story_final_1080p.mp4"
    video_target = os.path.join(package_dir, video_name)
    shutil.copy2(final_path, video_target)
    cover_path = os.path.join(package_dir, "cover.jpg")
    run_ffmpeg([find_ffmpeg(), "-ss", "0.2", "-i", final_path, "-frames:v", "1", "-q:v", "2", "-y", cover_path])
    report_path = os.path.join(os.path.dirname(final_path), "story_final_quality_report.json")
    packaged_report = os.path.join(package_dir, "quality_report.json")
    if os.path.isfile(report_path):
        shutil.copy2(report_path, packaged_report)
    info["checks"]["cover_ready"] = os.path.isfile(cover_path)
    info["ready"] = all(info["checks"].values())
    publish_text = "\n".join([
        f"标题：{info['title']}",
        "", info["caption"], "", " ".join(info["hashtags"]), "",
        "建议：上传 story_final_1080p.mp4，并选择 cover.jpg 作为封面。",
    ])
    with open(os.path.join(package_dir, "发布文案.txt"), "w", encoding="utf-8") as f:
        f.write(publish_text)
    with open(os.path.join(package_dir, "manifest.txt"), "w", encoding="utf-8") as f:
        technical = info.get("technical", {})
        f.write(f"Built: {datetime.now().isoformat()}\nDuration: {info['duration_sec']}s\nResolution: {technical.get('width')}x{technical.get('height')}\nFPS: {technical.get('fps')}\n")
    zip_base = os.path.join(output_dir, "story_publish_package")
    zip_path = shutil.make_archive(zip_base, "zip", root_dir=output_dir, base_dir="story_publish_package")
    files = [video_target, cover_path]
    if os.path.isfile(packaged_report):
        files.append(packaged_report)
    return {**info, "package_dir": package_dir, "zip_path": zip_path, "files": files}
