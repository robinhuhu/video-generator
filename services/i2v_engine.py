"""
Lightweight image-to-video candidate generator.

This is a provider-agnostic MVP implementation:
- takes a still image
- generates several motion candidates locally with FFmpeg
- stores candidate metadata for later selection

The interface is intentionally simple so a real I2V provider can replace the
local generator later without changing the product workflow.
"""
import os
import uuid
from typing import Dict, List

from services.constants import OUTPUT_WIDTH, OUTPUT_HEIGHT, FPS
from services.ffmpeg_utils import find_ffmpeg, run_ffmpeg

MOTION_PRESETS = {
    "slow_push": ["zoom_in_center", "zoom_in_top_left", "zoom_in_center_fast"],
    "slow_pull": ["zoom_out_center", "pan_left_to_right", "pan_right_to_left"],
    "pan_left": ["pan_right_to_left", "pan_right_to_left_fast", "zoom_in_center_fast"],
    "pan_right": ["pan_left_to_right", "pan_left_to_right_fast", "zoom_in_center_fast"],
    "subject_breathing": ["subject_breathing_a", "subject_breathing_b", "subject_breathing_c"],
    "ambient_flow": ["pan_up_to_down_fast", "pan_left_to_right_fast", "pan_right_to_left_fast"],
    "dramatic_parallax": ["zoom_in_top_left", "pan_left_to_right_fast", "zoom_in_center_fast"],
}

PROVIDER_VARIANTS = {
    "local_mvp": {
        "label": "Local MVP",
        "speed_scale": 1.0,
        "contrast": 1.0,
        "saturation": 1.0,
        "brightness": -0.10,
        "motion_bias": {},
    },
    "seedance": {
        "label": "Seedance-style",
        "speed_scale": 0.88,
        "contrast": 0.98,
        "saturation": 0.96,
        "brightness": -0.06,
        "motion_bias": {
            "slow_push": ["zoom_in_center", "subject_breathing_a", "subject_breathing_b"],
            "ambient_flow": ["pan_up_to_down", "pan_left_to_right", "subject_breathing_c"],
            "subject_breathing": ["subject_breathing_a", "subject_breathing_b", "subject_breathing_c"],
            "dramatic_parallax": ["zoom_in_center", "pan_left_to_right", "zoom_in_top_left"],
        },
    },
    "kling": {
        "label": "Kling-style",
        "speed_scale": 1.18,
        "contrast": 1.08,
        "saturation": 1.06,
        "brightness": -0.14,
        "motion_bias": {
            "slow_push": ["zoom_in_center_fast", "zoom_in_top_left", "pan_left_to_right_fast"],
            "ambient_flow": ["pan_up_to_down_fast", "pan_left_to_right_fast", "pan_right_to_left_fast"],
            "dramatic_parallax": ["zoom_in_top_left", "pan_left_to_right_fast", "zoom_in_center_fast"],
            "pan_left": ["pan_right_to_left_fast", "zoom_in_center_fast", "pan_up_to_down_fast"],
            "pan_right": ["pan_left_to_right_fast", "zoom_in_center_fast", "pan_up_to_down_fast"],
        },
    },
}

KEN_BURNS_PRESETS = {
    "zoom_in_center": {
        "z": "'min(zoom+0.0018,1.55)'",
        "x": "'iw/2-(iw/zoom/2)'",
        "y": "'ih/2-(ih/zoom/2)'",
    },
    "zoom_out_center": {
        "z": "'if(lte(zoom,1.0),1.55,max(1.001,zoom-0.0018))'",
        "x": "'iw/2-(iw/zoom/2)'",
        "y": "'ih/2-(ih/zoom/2)'",
    },
    "pan_left_to_right": {
        "z": "1.16",
        "x": "'iw*0.22*(on/{fps}/({dur}))'",
        "y": "'ih/2-(ih/zoom/2)'",
    },
    "pan_right_to_left": {
        "z": "1.16",
        "x": "'iw*0.22*(1-on/{fps}/({dur}))'",
        "y": "'ih/2-(ih/zoom/2)'",
    },
    "pan_up_to_down": {
        "z": "1.14",
        "x": "'iw/2-(iw/zoom/2)'",
        "y": "'ih*0.2*(on/{fps}/({dur}))'",
    },
    "zoom_in_top_left": {
        "z": "'min(zoom+0.0018,1.5)'",
        "x": "0",
        "y": "0",
    },
    "zoom_in_center_fast": {
        "z": "'min(zoom+0.0026,1.75)'",
        "x": "'iw/2-(iw/zoom/2)'",
        "y": "'ih/2-(ih/zoom/2)'",
    },
    "pan_left_to_right_fast": {
        "z": "1.2",
        "x": "'iw*0.28*(on/{fps}/({dur}))'",
        "y": "'ih/2-(ih/zoom/2)'",
    },
    "pan_right_to_left_fast": {
        "z": "1.2",
        "x": "'iw*0.28*(1-on/{fps}/({dur}))'",
        "y": "'ih/2-(ih/zoom/2)'",
    },
    "pan_up_to_down_fast": {
        "z": "1.18",
        "x": "'iw/2-(iw/zoom/2)'",
        "y": "'ih*0.24*(on/{fps}/({dur}))'",
    },
    "subject_breathing_a": {
        "z": "'1.06 + 0.05*sin(on/10)'",
        "x": "'iw/2-(iw/zoom/2)'",
        "y": "'ih/2-(ih/zoom/2)'",
    },
    "subject_breathing_b": {
        "z": "'1.08 + 0.04*sin(on/9)'",
        "x": "'iw/2-(iw/zoom/2)'",
        "y": "'ih/2-(ih/zoom/2)'",
    },
    "subject_breathing_c": {
        "z": "'1.07 + 0.05*sin(on/8)'",
        "x": "'iw/2-(iw/zoom/2)'",
        "y": "'ih/2-(ih/zoom/2)'",
    },
}





def get_motion_presets() -> List[str]:
    return list(MOTION_PRESETS.keys())


def ensure_i2v_defaults(scene: Dict) -> Dict:
    scene.setdefault("visual_mode", "static")
    scene.setdefault("fallback_image", scene.get("image", ""))
    scene.setdefault("i2v_status", "idle")
    scene.setdefault("i2v_prompt", "")
    scene.setdefault("i2v_auto_route", True)
    scene.setdefault("i2v_provider_hint", "local_mvp")
    scene.setdefault("i2v_scene_type", "general")
    scene.setdefault("i2v_route_reason", "")
    scene.setdefault("i2v_motion_preset", "slow_push")
    scene.setdefault("i2v_candidates", [])
    scene.setdefault("i2v_selected", "")
    return scene


def infer_i2v_route(scene: Dict) -> Dict:
    scene = ensure_i2v_defaults(dict(scene or {}))
    script = str(scene.get("script", "") or "").strip()
    dialogues = scene.get("dialogues", []) or []
    duration = float(scene.get("duration", 5.0) or 5.0)
    text = " ".join(
        [
            script,
            " ".join(str(item.get("text", "")).strip() for item in dialogues if isinstance(item, dict)),
            str(scene.get("i2v_prompt", "") or "").strip(),
        ]
    ).lower()

    has_multi_role = isinstance(dialogues, list) and len(dialogues) >= 2
    is_explainer = _contains_any(text, ["为什么", "怎么", "原理", "理解", "教程", "步骤", "方法", "一图看懂", "拆解", "总结", "科普"])
    is_product = _contains_any(text, ["产品", "界面", "页面", "功能", "按钮", "演示", "展示", "应用", "软件", "网站", "流程图", "架构图", "信息图"])
    is_dynamic = _contains_any(text, ["冲突", "震撼", "快速", "切换", "对比", "变化", "升级", "崩溃", "增长", "暴跌", "危机", "强烈"])
    is_portrait = _contains_any(text, ["人物", "角色", "女孩", "男孩", "肖像", "采访", "说话", "对话", "主持人"])

    if has_multi_role:
        scene_type = "dialogue"
        provider_hint = "seedance"
        motion_preset = "subject_breathing"
        reason = "检测到多角色对白，优先稳定人物与轻微运动"
    elif is_product:
        scene_type = "product"
        provider_hint = "kling"
        motion_preset = "dramatic_parallax" if is_dynamic else "slow_push"
        reason = "检测到产品/界面展示，优先镜头推进与层次感"
    elif is_explainer:
        scene_type = "explainer"
        provider_hint = "seedance"
        motion_preset = "slow_push" if duration >= 5.5 else "ambient_flow"
        reason = "检测到知识讲解内容，优先稳定叙事型运动"
    elif is_portrait:
        scene_type = "portrait"
        provider_hint = "seedance"
        motion_preset = "subject_breathing"
        reason = "检测到人物主体，优先呼吸感镜头避免漂移"
    elif is_dynamic:
        scene_type = "dynamic"
        provider_hint = "kling"
        motion_preset = "dramatic_parallax"
        reason = "检测到强节奏内容，优先更有张力的镜头运动"
    else:
        scene_type = "general"
        provider_hint = "local_mvp"
        motion_preset = "slow_push" if duration >= 4.5 else "ambient_flow"
        reason = "默认通用分镜，使用稳妥的轻推进运动"

    return {
        "scene_type": scene_type,
        "provider_hint": provider_hint,
        "motion_preset": motion_preset,
        "reason": reason,
    }


def apply_i2v_route(scene: Dict, force: bool = False) -> Dict:
    scene = ensure_i2v_defaults(scene)
    route = infer_i2v_route(scene)
    if force or not scene.get("i2v_motion_preset"):
        scene["i2v_motion_preset"] = route["motion_preset"]
    elif scene.get("i2v_auto_route", True):
        scene["i2v_motion_preset"] = route["motion_preset"]
    scene["i2v_provider_hint"] = route["provider_hint"]
    scene["i2v_scene_type"] = route["scene_type"]
    scene["i2v_route_reason"] = route["reason"]
    return scene


def generate_candidates(
    project_dir: str,
    scene_index: int,
    image_path: str,
    duration: float,
    motion_preset: str,
    prompt: str = "",
    provider_hint: str = "local_mvp",
    candidate_count: int = 3,
) -> List[Dict]:
    if not image_path or not os.path.isfile(image_path):
        raise FileNotFoundError("Scene image not found")

    ffmpeg = find_ffmpeg()
    i2v_dir = os.path.join(project_dir, "i2v")
    os.makedirs(i2v_dir, exist_ok=True)

    provider_hint = (provider_hint or "local_mvp").strip().lower()
    provider_profile = PROVIDER_VARIANTS.get(provider_hint, PROVIDER_VARIANTS["local_mvp"])
    preset_names = provider_profile["motion_bias"].get(motion_preset, MOTION_PRESETS.get(motion_preset, MOTION_PRESETS["slow_push"]))
    candidates = []
    duration = max(2.0, float(duration or 4.0))

    for idx in range(candidate_count):
        motion_name = preset_names[idx % len(preset_names)]
        candidate_id = f"cand_{uuid.uuid4().hex[:8]}"
        video_path = os.path.join(i2v_dir, f"scene_{scene_index + 1:03d}_{candidate_id}.mp4")
        cover_path = os.path.join(i2v_dir, f"scene_{scene_index + 1:03d}_{candidate_id}.jpg")
        _render_motion_candidate(ffmpeg, image_path, video_path, duration, motion_name, provider_hint)
        _extract_cover(ffmpeg, video_path, cover_path)
        candidates.append(
            {
                "id": candidate_id,
                "path": video_path,
                "cover": cover_path if os.path.isfile(cover_path) else image_path,
                "duration": duration,
                "source": provider_hint,
                "status": "done",
                "motion_preset": motion_preset,
                "motion_variant": motion_name,
                "prompt": prompt,
                "provider_hint": provider_hint,
                "provider_label": provider_profile["label"],
            }
        )
    return candidates


def clear_scene_candidates(scene: Dict):
    for item in scene.get("i2v_candidates", []) or []:
        for key in ("path", "cover"):
            path = item.get(key)
            if path and os.path.isfile(path):
                try:
                    os.remove(path)
                except OSError:
                    pass
    scene["i2v_candidates"] = []
    scene["i2v_selected"] = ""
    scene["i2v_status"] = "idle"


def _render_motion_candidate(ffmpeg: str, image_path: str, output_path: str, duration: float, motion_name: str, provider_hint: str = "local_mvp"):
    preset = KEN_BURNS_PRESETS.get(motion_name, KEN_BURNS_PRESETS["zoom_in_center"])
    provider_profile = PROVIDER_VARIANTS.get((provider_hint or "local_mvp").strip().lower(), PROVIDER_VARIANTS["local_mvp"])
    speed_scale = float(provider_profile.get("speed_scale", 1.0) or 1.0)
    total_frames = int(duration * FPS)
    z = _scale_zoom_expr(preset["z"], speed_scale)
    x = preset["x"].replace("{fps}", str(FPS)).replace("{dur}", str(duration))
    y = preset["y"].replace("{fps}", str(FPS)).replace("{dur}", str(duration))
    brightness = provider_profile.get("brightness", -0.10)
    contrast = provider_profile.get("contrast", 1.0)
    saturation = provider_profile.get("saturation", 1.0)

    filter_complex = (
        f"[0:v]scale=2160:3840:force_original_aspect_ratio=increase,"
        f"crop=2160:3840:(iw-2160)/2:(ih-3840)/2,"
        f"boxblur=24:24,eq=brightness={brightness}:contrast={contrast}:saturation={saturation}[bg];"
        f"[1:v]scale=2160:3840:force_original_aspect_ratio=decrease[fg];"
        "[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1,"
        f"zoompan=z={z}:x={x}:y={y}:d={total_frames}:s={OUTPUT_WIDTH}x{OUTPUT_HEIGHT}:fps={FPS},"
        "format=yuv420p[v]"
    )

    cmd = [
        ffmpeg,
        "-loop",
        "1",
        "-i",
        image_path,
        "-loop",
        "1",
        "-i",
        image_path,
        "-filter_complex",
        filter_complex,
        "-map",
        "[v]",
        "-an",
        "-c:v",
        "libx264",
        "-preset",
        "fast",
        "-t",
        str(duration),
        "-y",
        output_path,
    ]
    run_ffmpeg(cmd)


def _scale_zoom_expr(expr: str, factor: float) -> str:
    if factor == 1.0:
        return expr
    if expr == "'min(zoom+0.0018,1.55)'":
        return f"'min(zoom+{0.0018 * factor:.4f},1.55)'"
    if expr.startswith("'if(lte(zoom,1.0),1.55,max(1.001,zoom-"):
        return expr.replace("zoom-0.0018", f"zoom-{0.0018 * factor:.4f}")
    if expr.startswith("'1.06 + 0.05*sin(on/10)'"):
        return f"'1.06 + 0.05*sin(on/{max(4, int(round(10 / factor)))})'"
    if expr.startswith("'1.08 + 0.04*sin(on/9)'"):
        return f"'1.08 + 0.04*sin(on/{max(4, int(round(9 / factor)))})'"
    if expr.startswith("'1.07 + 0.05*sin(on/8)'"):
        return f"'1.07 + 0.05*sin(on/{max(4, int(round(8 / factor)))})'"
    return expr


def _contains_any(text: str, keywords: List[str]) -> bool:
    blob = str(text or "")
    return any(word in blob for word in keywords)


def _extract_cover(ffmpeg: str, video_path: str, output_path: str):
    cmd = [
        ffmpeg,
        "-i",
        video_path,
        "-frames:v",
        "1",
        "-q:v",
        "2",
        "-y",
        output_path,
    ]
    run_ffmpeg(cmd)



