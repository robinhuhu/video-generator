"""
Video composition engine based on FFmpeg.
Supports Ken Burns effects, transitions, subtitles, BGM mix, and optional sidechain ducking.
"""
import json
import os
import subprocess
import hashlib
import glob
from typing import Dict, List, Optional

from PIL import Image, ImageDraw, ImageFont

from services.constants import OUTPUT_WIDTH, OUTPUT_HEIGHT, FPS
from services.ffmpeg_utils import find_ffmpeg, run_ffmpeg, get_duration
from services.focus_engine import compile_focus_expressions, resolve_focus_preset
from services.image_transform import normalize_image_transform

from services.audio_ducking import resolve_ducking_config, threshold_linear_from_db, duck_gain_from_db
from services.render_profiles import get_render_params



KEN_BURNS_PRESETS = {
    "zoom_in_center": {
        "z": "'min(zoom+0.0008,1.3)'",
        "x": "'iw/2-(iw/zoom/2)'",
        "y": "'ih/2-(ih/zoom/2)'",
    },
    "zoom_out_center": {
        "z": "'if(lte(zoom,1.0),1.3,max(1.001,zoom-0.0008))'",
        "x": "'iw/2-(iw/zoom/2)'",
        "y": "'ih/2-(ih/zoom/2)'",
    },
    "pan_left_to_right": {
        "z": "1.1",
        "x": "'iw*0.1*(on/{fps}/({dur}))'",
        "y": "'ih/2-(ih/zoom/2)'",
    },
    "pan_right_to_left": {
        "z": "1.1",
        "x": "'iw*0.1*(1-on/{fps}/({dur}))'",
        "y": "'ih/2-(ih/zoom/2)'",
    },
    "pan_up_to_down": {
        "z": "1.1",
        "x": "'iw/2-(iw/zoom/2)'",
        "y": "'ih*0.1*(on/{fps}/({dur}))'",
    },
    "zoom_in_top_left": {
        "z": "'min(zoom+0.0008,1.3)'",
        "x": "0",
        "y": "0",
    },
    "static": {
        "z": "1",
        "x": "'iw/2-(iw/zoom/2)'",
        "y": "'ih/2-(ih/zoom/2)'",
    },
    # focus_follow is a dynamic preset; actual expressions are compiled
    # at render time from scene["focus_points"] via focus_engine.
    "focus_follow": {
        "z": "'min(zoom+0.0008,1.3)'",
        "x": "'iw/2-(iw/zoom/2)'",
        "y": "'ih/2-(ih/zoom/2)'",
    },
}

XFADE_TRANSITIONS = [
    "fade",
    "wipeleft",
    "wiperight",
    "wipeup",
    "wipedown",
    "slideleft",
    "slideright",
    "slideup",
    "slidedown",
    "circleopen",
    "circleclose",
    "radial",
    "smoothleft",
    "smoothright",
    "smoothup",
    "smoothdown",
    "horzopen",
    "horzclose",
    "vertopen",
    "vertclose",
    "dissolve",
]

DEFAULT_TRANSITION = "fade"
DEFAULT_TRANSITION_DURATION = 0.8
DEFAULT_KEN_BURNS = "zoom_in_center"


def _find_drawtext_font() -> str:
    candidates = [
        r"C:\Windows\Fonts\msyh.ttc",
        r"C:\Windows\Fonts\msyh.ttf",
        r"C:\Windows\Fonts\simhei.ttf",
        r"C:\Windows\Fonts\simsun.ttc",
    ]
    for path in candidates:
        if os.path.isfile(path):
            return path
    return ""


def compose_video(
    scenes: List[Dict],
    subtitle_path: Optional[str] = None,
    bgm_path: Optional[str] = None,
    bgm_volume: float = 0.15,
    ducking_config: Optional[Dict] = None,
    audio_config: Optional[Dict] = None,
    voiceover_path: Optional[str] = None,
    voiceover_offset_sec: float = 0.0,
    voiceover_volume: float = 1.0,
    voiceover_trim_start_sec: float = 0.0,
    voiceover_trim_end_sec: float = 0.0,
    voiceover_fade_in_sec: float = 0.0,
    voiceover_fade_out_sec: float = 0.0,
    render_profile: str = "publish",
    video_title: str = "",
    video_title_font_path: str = "",
    video_title_x_pct: int = 50,
    video_title_y_pct: int = 8,
    video_title_font_size: int = 44,
    video_title_width_pct: int = 92,
    video_title_padding: int = 14,
    creator_username: str = "",
    overlays: Optional[List[Dict]] = None,
    output_path: str = "output.mp4",
    force_render_indices: Optional[List[int]] = None,
    render_stats: Optional[Dict] = None,
    progress_callback=None,
) -> str:
    ffmpeg = find_ffmpeg()
    os.makedirs(os.path.dirname(output_path) if os.path.dirname(output_path) else ".", exist_ok=True)

    if len(scenes) == 0:
        raise ValueError("At least one scene is required")

    def _scene_render_label(scene: Dict, index: int) -> str:
        visual_mode = (scene.get("visual_mode") or "static").strip().lower()
        if visual_mode == "i2v":
            provider = scene.get("i2v_provider_hint") or "local_mvp"
            motion = scene.get("i2v_motion_preset") or "slow_push"
            return f"渲染分镜 {index + 1}/{len(scenes)} · I2V/{provider} · {motion}"
        ken_burns = scene.get("ken_burns") or DEFAULT_KEN_BURNS
        return f"渲染分镜 {index + 1}/{len(scenes)} · 静态图/{ken_burns}"

    if progress_callback:
        progress_callback(10, "正在渲染分镜片段...")

    cache_dir = output_path.replace(".mp4", "_scene_cache")
    os.makedirs(cache_dir, exist_ok=True)
    scene_clips = []
    force_set = {int(idx) for idx in (force_render_indices or []) if isinstance(idx, int) or (isinstance(idx, str) and str(idx).strip().isdigit())}
    rendered_count = 0
    cache_reused_count = 0
    forced_hit_count = 0
    forced_matched_indices = set()
    for i, scene in enumerate(scenes):
        scene_match_index = scene.get("source_scene_index", i)
        try:
            scene_match_index = int(scene_match_index)
        except Exception:
            scene_match_index = i
        scene_key = _scene_cache_key(scene, index=i)
        clip_path = os.path.join(cache_dir, f"{i:03d}_{scene_key}.mp4")
        is_forced = scene_match_index in force_set
        if is_forced:
            forced_hit_count += 1
            forced_matched_indices.add(scene_match_index)
            for old_path in glob.glob(os.path.join(cache_dir, f"{i:03d}_*.mp4")):
                try:
                    os.remove(old_path)
                except OSError:
                    pass
        if not os.path.isfile(clip_path):
            _create_scene_clip(ffmpeg, scene, clip_path)
            rendered_count += 1
        else:
            cache_reused_count += 1
        scene_clips.append(clip_path)

        if progress_callback:
            pct = 10 + int(40 * (i + 1) / len(scenes))
            progress_callback(pct, _scene_render_label(scene, i))

    if progress_callback:
        progress_callback(50, "正在合成转场...")

    if len(scene_clips) == 1:
        merged_video = scene_clips[0]
    else:
        merged_video = output_path.replace(".mp4", "_merged.mp4")
        _merge_with_transitions(ffmpeg, scene_clips, scenes, merged_video)

    if progress_callback:
        progress_callback(70, "正在混合旁白与 BGM...")

    audio_merged = output_path.replace(".mp4", "_audio.m4a")
    _merge_audio_tracks(ffmpeg, scenes, bgm_path, bgm_volume, audio_merged, ducking_config, render_profile, audio_config, voiceover_path, voiceover_offset_sec, voiceover_volume, voiceover_trim_start_sec, voiceover_trim_end_sec, voiceover_fade_in_sec, voiceover_fade_out_sec)

    if progress_callback:
        progress_callback(85, "正在写入最终视频...")

    _final_composition(
        ffmpeg,
        merged_video,
        audio_merged,
        subtitle_path,
        output_path,
        render_profile,
        video_title,
        video_title_font_path,
        video_title_x_pct,
        video_title_y_pct,
        video_title_font_size,
        video_title_width_pct,
        video_title_padding,
        creator_username,
        overlays=overlays,
    )

    if progress_callback:
        progress_callback(95, "正在清理临时文件...")

    temp_files = []
    if merged_video != scene_clips[0]:
        temp_files.append(merged_video)
    temp_files.append(audio_merged)

    for f in temp_files:
        if os.path.isfile(f) and f != output_path:
            try:
                os.remove(f)
            except OSError:
                pass

    if progress_callback:
        progress_callback(100, "视频生成完成")

    if isinstance(render_stats, dict):
        render_stats.clear()
        render_stats.update(
            {
                "scene_count": len(scenes),
                "forced_scene_indices": sorted(force_set),
                "forced_missed_indices": sorted(set(force_set) - forced_matched_indices),
                "forced_matched_indices": sorted(forced_matched_indices),
                "forced_hit_count": forced_hit_count,
                "rendered_count": rendered_count,
                "cache_reused_count": cache_reused_count,
                "partial_render_enabled": bool(force_set),
            }
        )

    return output_path


def _scene_cache_key(scene: Dict, index: int = 0) -> str:
    image_path = scene.get("image", "")
    # Include file metadata to invalidate cache when image content changes
    img_stat = {"mtime": 0, "size": 0}
    if image_path and os.path.isfile(image_path):
        try:
            st = os.stat(image_path)
            img_stat = {"mtime": int(st.st_mtime), "size": st.st_size}
        except OSError:
            pass
    payload = {
        "i": int(index),
        "image": image_path,
        "image_stat": img_stat,
        "duration": float(scene.get("duration", 5.0) or 5.0),
        "ken_burns": scene.get("ken_burns", DEFAULT_KEN_BURNS),
        "visual_mode": scene.get("visual_mode", "static"),
        "i2v_selected": scene.get("i2v_selected", ""),
        "i2v_candidates": scene.get("i2v_candidates", []),
        "focus_points": scene.get("focus_points", []),
        "image_transform": normalize_image_transform(scene.get("image_transform")),
    }
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    return hashlib.md5(raw.encode("utf-8")).hexdigest()[:12]


def _create_scene_clip(ffmpeg: str, scene: Dict, output_path: str):
    duration = float(scene.get("duration", 5.0) or 5.0)
    selected_video = _resolve_scene_video(scene)
    if selected_video:
        _create_i2v_scene_clip(ffmpeg, selected_video, duration, output_path)
        return

    image = scene["image"]
    ken_burns = scene.get("ken_burns", DEFAULT_KEN_BURNS)
    image_transform = normalize_image_transform(scene.get("image_transform"))
    total_frames = int(duration * FPS)
    zp_w, zp_h = 2160, 3840

    # Focus follow: compile dynamic expressions from focus_points
    focus_points = scene.get("focus_points", []) or []
    if ken_burns == "focus_follow" and focus_points:
        exprs = compile_focus_expressions(focus_points, duration, fps=FPS, canvas_w=zp_w, canvas_h=zp_h)
        z = exprs["z"]
        x = exprs["x"]
        y = exprs["y"]
    elif ken_burns == "focus_follow" and not focus_points:
        # focus_follow without points: check for focus_preset
        focus_preset = scene.get("focus_preset", "")
        if focus_preset:
            resolved = resolve_focus_preset(focus_preset, duration)
            if resolved:
                exprs = compile_focus_expressions(resolved, duration, fps=FPS, canvas_w=zp_w, canvas_h=zp_h)
                z, x, y = exprs["z"], exprs["x"], exprs["y"]
            else:
                preset = KEN_BURNS_PRESETS.get(DEFAULT_KEN_BURNS)
                z = preset["z"]
                x = preset["x"].replace("{fps}", str(FPS)).replace("{dur}", str(duration))
                y = preset["y"].replace("{fps}", str(FPS)).replace("{dur}", str(duration))
        else:
            preset = KEN_BURNS_PRESETS.get(DEFAULT_KEN_BURNS)
            z = preset["z"]
            x = preset["x"].replace("{fps}", str(FPS)).replace("{dur}", str(duration))
            y = preset["y"].replace("{fps}", str(FPS)).replace("{dur}", str(duration))
    else:
        preset = KEN_BURNS_PRESETS.get(ken_burns, KEN_BURNS_PRESETS[DEFAULT_KEN_BURNS])
        z = preset["z"]
        x = preset["x"].replace("{fps}", str(FPS)).replace("{dur}", str(duration))
        y = preset["y"].replace("{fps}", str(FPS)).replace("{dur}", str(duration))

    scale = image_transform["scale"]
    position_x = (image_transform["position_x"] + 100.0) / 200.0
    position_y = (image_transform["position_y"] + 100.0) / 200.0
    brightness = image_transform["brightness"]
    contrast = image_transform["contrast"]
    saturation = image_transform["saturation"]
    filter_complex = (
        f"[0:v]scale={zp_w}:{zp_h}:force_original_aspect_ratio=increase,"
        f"crop={zp_w}:{zp_h}:(iw-{zp_w})/2:(ih-{zp_h})/2,"
        "boxblur=30:30,eq=brightness=-0.12[bg];"
        f"[1:v]scale={zp_w}:{zp_h}:force_original_aspect_ratio=decrease,"
        f"scale=trunc(iw*{scale}/2)*2:trunc(ih*{scale}/2)*2,"
        f"eq=brightness={brightness}:contrast={contrast}:saturation={saturation}[fg];"
        f"[bg][fg]overlay=(W-w)*{position_x}:(H-h)*{position_y},setsar=1,"
        f"zoompan=z={z}:x={x}:y={y}:d={total_frames}:s={OUTPUT_WIDTH}x{OUTPUT_HEIGHT}:fps={FPS},"
        "format=yuv420p[v]"
    )

    cmd = [
        ffmpeg,
        "-loop",
        "1",
        "-i",
        image,
        "-loop",
        "1",
        "-i",
        image,
        "-filter_complex",
        filter_complex,
        "-map",
        "[v]",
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


def _resolve_scene_video(scene: Dict) -> Optional[str]:
    if scene.get("visual_mode") != "i2v":
        return None
    selected_id = scene.get("i2v_selected", "")
    for candidate in scene.get("i2v_candidates", []) or []:
        if candidate.get("id") == selected_id:
            path = candidate.get("path", "")
            if path and os.path.isfile(path):
                return path
    return None


def _create_i2v_scene_clip(ffmpeg: str, video_path: str, duration: float, output_path: str):
    filter_complex = (
        f"[0:v]scale={OUTPUT_WIDTH}:{OUTPUT_HEIGHT}:force_original_aspect_ratio=increase,"
        f"crop={OUTPUT_WIDTH}:{OUTPUT_HEIGHT}:(iw-{OUTPUT_WIDTH})/2:(ih-{OUTPUT_HEIGHT})/2,"
        "setsar=1,format=yuv420p[v]"
    )
    cmd = [
        ffmpeg,
        "-stream_loop",
        "-1",
        "-i",
        video_path,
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


def _merge_with_transitions(ffmpeg: str, clips: List[str], scenes: List[Dict], output_path: str):
    """合并多个场景片段并添加转场效果。

    优化方案：使用单次 FFmpeg 调用 + 链式 xfade filter_complex，
    避免 N-1 次串行编码（原方案每次 xfade 都重新编码一次）。
    """
    if len(clips) <= 1:
        return

    # 收集转场参数和各片段时长
    clip_durations = []
    transitions = []
    for i, clip in enumerate(clips):
        dur = get_duration(clip)
        clip_durations.append(dur)
        if i > 0:
            trans = scenes[i].get("transition", DEFAULT_TRANSITION)
            if trans not in XFADE_TRANSITIONS:
                trans = DEFAULT_TRANSITION
            trans_dur = float(scenes[i].get("transition_duration", DEFAULT_TRANSITION_DURATION) or DEFAULT_TRANSITION_DURATION)
            transitions.append({"type": trans, "duration": trans_dur})

    # 构建 inputs
    inputs = []
    for clip in clips:
        inputs.extend(["-i", clip])

    # 构建链式 xfade filter
    # xfade 需要 offset = 前面累积时长 - 转场时长
    # 对于链式 xfade：每次 xfade 输出的时长 = d1 + d2 - trans_dur
    # 所以累积 offset 需要跟踪每次 xfade 后的输出时长
    filter_parts = []
    accumulated_duration = clip_durations[0]

    for i, trans in enumerate(transitions):
        src_a = f"[v{i}]" if i > 0 else f"[{i}:v]"
        src_b = f"[{i + 1}:v]"
        out_label = f"[v{i + 1}]" if i < len(transitions) - 1 else "[v]"

        offset = max(0.0, accumulated_duration - trans["duration"])
        filter_parts.append(
            f"{src_a}{src_b}xfade=transition={trans['type']}:"
            f"duration={trans['duration']}:offset={offset:.3f},format=yuv420p{out_label}"
        )
        # 更新累积时长：xfade 输出 = offset + clip_durations[i+1]
        accumulated_duration = offset + clip_durations[i + 1]

    filter_str = ";".join(filter_parts)

    cmd = [
        ffmpeg,
        *inputs,
        "-filter_complex",
        filter_str,
        "-map",
        "[v]",
        "-c:v",
        "libx264",
        "-preset",
        "fast",
        "-y",
        output_path,
    ]
    run_ffmpeg(cmd)


def _merge_audio_tracks(
    ffmpeg: str,
    scenes: List[Dict],
    bgm_path: Optional[str],
    bgm_volume: float,
    output_path: str,
    ducking_config: Optional[Dict] = None,
    render_profile: str = "publish",
    audio_config: Optional[Dict] = None,
    voiceover_path: Optional[str] = None,
    voiceover_offset_sec: float = 0.0,
    voiceover_volume: float = 1.0,
    voiceover_trim_start_sec: float = 0.0,
    voiceover_trim_end_sec: float = 0.0,
    voiceover_fade_in_sec: float = 0.0,
    voiceover_fade_out_sec: float = 0.0,
):
    profile = get_render_params(render_profile)
    audio_bitrate = profile["audio_bitrate"]
    base_bgm_volume = max(0.0, min(1.0, float(bgm_volume or 0.0)))
    audio_segments = []
    total_duration = 0.0

    if voiceover_path and os.path.isfile(voiceover_path):
        audio_segments.append((
            max(0.0, float(voiceover_offset_sec or 0.0)), voiceover_path, max(0.0, min(2.0, float(voiceover_volume or 1.0))),
            max(0.0, float(voiceover_trim_start_sec or 0.0)), max(0.0, float(voiceover_trim_end_sec or 0.0)),
            max(0.0, min(30.0, float(voiceover_fade_in_sec or 0.0))), max(0.0, min(30.0, float(voiceover_fade_out_sec or 0.0))),
        ))

    for idx, scene in enumerate(scenes):
        duration = float(scene.get("duration", 5.0) or 5.0)
        audio = scene.get("audio")

        if audio and os.path.isfile(audio):
            audio_segments.append((total_duration, audio, 1.0, 0.0, 0.0, 0.0, 0.0))

        total_duration += duration
        if idx < len(scenes) - 1:
            total_duration -= float(scene.get("transition_duration", DEFAULT_TRANSITION_DURATION) or DEFAULT_TRANSITION_DURATION)

    if not audio_segments and not (bgm_path and os.path.isfile(bgm_path)):
        cmd = [
            ffmpeg,
            "-f",
            "lavfi",
            "-i",
            "anullsrc=r=48000:cl=stereo",
            "-t",
            str(total_duration),
            "-c:a",
            "aac",
            "-ar",
            "48000",
            "-ac",
            "2",
            "-b:a",
            audio_bitrate,
            "-y",
            output_path,
        ]
        run_ffmpeg(cmd)
        return

    duck_cfg = resolve_ducking_config(ducking_config, None)
    voice_count = len(audio_segments)
    use_ducking = bool(duck_cfg.get("enabled", False)) and voice_count > 0
    # If ducking is enabled and narration is dense, a very low BGM volume can become nearly inaudible.
    effective_bgm_volume = max(base_bgm_volume, 0.16) if use_ducking else base_bgm_volume

    inputs = []
    filter_parts = []
    input_idx = 0

    for offset, audio_path, volume, trim_start, trim_end, fade_in, fade_out in audio_segments:
        inputs.extend(["-i", audio_path])
        delay_ms = int(offset * 1000)
        filters = []
        if trim_start or trim_end:
            trim_expr = f"atrim=start={trim_start}"
            if trim_end > trim_start:
                trim_expr += f":end={trim_end}"
            filters.append(trim_expr)
        if fade_in:
            filters.append(f"afade=t=in:st=0:d={fade_in}")
        if fade_out and trim_end > trim_start:
            fade_start = max(0.0, trim_end - trim_start - fade_out)
            filters.append(f"afade=t=out:st={fade_start}:d={fade_out}")
        filters.extend([f"adelay={delay_ms}|{delay_ms}", f"volume={volume}"])
        filter_parts.append(f"[{input_idx}:a]{','.join(filters)}[a{input_idx}]")
        input_idx += 1

    bgm_label = ""
    if bgm_path and os.path.isfile(bgm_path):
        inputs.extend(["-i", bgm_path])
        filter_parts.append(
            f"[{input_idx}:a]aloop=loop=-1:size=2e+09,atrim=0:{total_duration},volume={effective_bgm_volume}[bgm]"
        )
        bgm_label = "[bgm]"
    has_bgm = bool(bgm_label)
    use_sidechain = bool(duck_cfg.get("enabled", False)) and has_bgm and voice_count > 0

    if voice_count > 0:
        voice_inputs = "".join(f"[a{i}]" for i in range(voice_count))
        if voice_count == 1:
            filter_parts.append(f"{voice_inputs}anull[voice]")
        else:
            filter_parts.append(f"{voice_inputs}amix=inputs={voice_count}:duration=longest:dropout_transition=2[voice]")

    if use_sidechain:
        threshold = threshold_linear_from_db(float(duck_cfg.get("threshold_db", -28.0)))
        ratio = float(duck_cfg.get("ratio", 6.0))
        attack = int(duck_cfg.get("attack_ms", 120))
        release = int(duck_cfg.get("release_ms", 250))
        duck_gain = max(duck_gain_from_db(float(duck_cfg.get("ducking_db", -12.0))), 0.01)
        preduck_gain = max(0.0, min(2.0, float(effective_bgm_volume) / duck_gain))
        filter_parts.append(f"{bgm_label}volume={preduck_gain}[bgm_preduck]")
        filter_parts.append(
            f"[bgm_preduck][voice]sidechaincompress=threshold={threshold}:ratio={ratio}:attack={attack}:release={release}[bgm_duck]"
        )
        filter_parts.append("[voice][bgm_duck]amix=inputs=2:duration=longest:dropout_transition=2[mixout]")
    elif has_bgm and voice_count > 0:
        filter_parts.append(f"[voice]{bgm_label}amix=inputs=2:duration=longest:dropout_transition=2[mixout]")
    elif has_bgm:
        filter_parts.append(f"{bgm_label}anull[mixout]")
    else:
        filter_parts.append("[voice]anull[mixout]")

    cfg = audio_config if isinstance(audio_config, dict) else {}
    lufs_target = float(cfg.get("lufs_target", -16.0) or -16.0)
    true_peak_db = float(cfg.get("true_peak_db", -1.5) or -1.5)
    limiter_ceiling = float(cfg.get("limiter_ceiling", 0.95) or 0.95)
    lufs_target = max(-30.0, min(-8.0, lufs_target))
    true_peak_db = max(-6.0, min(-0.1, true_peak_db))
    limiter_ceiling = max(0.70, min(0.99, limiter_ceiling))
    # Stabilize perceived loudness and protect peaks.
    filter_parts.append(
        f"[mixout]loudnorm=I={lufs_target}:LRA=11:TP={true_peak_db}:print_format=summary,"
        f"alimiter=limit={limiter_ceiling}[aout]"
    )

    filter_str = ";".join(filter_parts)
    out_channels = "2" if has_bgm else "1"
    cmd = [
        ffmpeg,
        *inputs,
        "-filter_complex",
        filter_str,
        "-map",
        "[aout]",
        "-c:a",
        "aac",
        "-ar",
        "48000",
        "-ac",
        out_channels,
        "-b:a",
        audio_bitrate,
        "-t",
        str(total_duration),
        "-y",
        output_path,
    ]
    run_ffmpeg(cmd)


def _final_composition(
    ffmpeg: str,
    video_path: str,
    audio_path: str,
    subtitle_path: Optional[str],
    output_path: str,
    render_profile: str = "publish",
    video_title: str = "",
    video_title_font_path: str = "",
    video_title_x_pct: int = 50,
    video_title_y_pct: int = 8,
    video_title_font_size: int = 44,
    video_title_width_pct: int = 92,
    video_title_padding: int = 14,
    creator_username: str = "",
    overlays: Optional[List[Dict]] = None,
):
    profile = get_render_params(render_profile)
    video_preset = profile["video_preset"]
    video_crf = str(profile["video_crf"])
    inputs = ["-i", video_path, "-i", audio_path]

    title_text = (video_title or "").strip()
    title_x_pct = max(0, min(100, int(video_title_x_pct or 50)))
    title_y_pct = max(0, min(100, int(video_title_y_pct or 8)))
    title_font_size = max(18, min(96, int(video_title_font_size or 44)))
    title_width_pct = max(20, min(100, int(video_title_width_pct or 92)))
    title_padding = max(0, min(48, int(video_title_padding or 14)))
    username = (creator_username or "").strip()
    username = username.lstrip("@").strip()
    has_subtitle = bool(subtitle_path and os.path.isfile(subtitle_path))
    has_title = bool(title_text)
    has_username = bool(username)
    subtitle_filter = None
    username_filter = None
    title_overlay_path = None

    if has_subtitle:
        ass_path = subtitle_path.replace("\\", "/").replace(":", "\\:")
        subtitle_filter = f"ass='{ass_path}'"

    if has_title:
        title_lines = _wrap_title_lines(title_text, title_width_pct, title_font_size)
        title_overlay_path = os.path.join(os.path.dirname(output_path), "_title_overlay.png")
        _render_title_overlay(
            title_lines=title_lines,
            output_path=title_overlay_path,
            font_path=video_title_font_path or _find_drawtext_font(),
            title_font_size=title_font_size,
            title_padding=title_padding,
            width_pct=title_width_pct,
        )
        overlay_x = f"(W-w)/2 + (W*({title_x_pct}-50)/100)"
        overlay_y = int(OUTPUT_HEIGHT * (title_y_pct / 100.0))
        title_filter = {"x": overlay_x, "y": overlay_y}

    if has_username:
        escaped = _escape_drawtext_text(username)
        font_path = _find_drawtext_font().replace("\\", "/").replace(":", "\\:")
        font_arg = f"fontfile='{font_path}':" if font_path else ""
        username_filter = (
            "drawtext="
            f"{font_arg}"
            f"text='@{escaped}':"
            "x=w-tw-36:y=40:"
            "fontsize=28:fontcolor=white@0.95:"
            "borderw=2:bordercolor=black@0.45:"
            "box=1:boxcolor=black@0.18:boxborderw=12"
        )
    if subtitle_filter or title_overlay_path or username_filter:
        filter_parts = []
        current_label = "[0:v]"
        next_idx = 0
        if subtitle_filter:
            next_label = f"[v{next_idx}]"
            filter_parts.append(f"{current_label}{subtitle_filter}{next_label}")
            current_label = next_label
            next_idx += 1
        if title_overlay_path:
            next_label = f"[v{next_idx}]"
            filter_parts.append(
                f"{current_label}[2:v]overlay='if(lt({title_filter['x']},24),24,if(gt({title_filter['x']},W-w-24),W-w-24,{title_filter['x']}))':{title_filter['y']}{next_label}"
            )
            current_label = next_label
            next_idx += 1
        if username_filter:
            next_label = f"[v{next_idx}]"
            filter_parts.append(f"{current_label}{username_filter}{next_label}")
            current_label = next_label

        cmd = [
            ffmpeg,
            *inputs,
            *(["-i", title_overlay_path] if title_overlay_path else []),
            "-filter_complex",
            ";".join(filter_parts),
            "-map",
            current_label,
            "-map",
            "1:a",
            "-c:v",
            "libx264",
            "-preset",
            video_preset,
            "-crf",
            video_crf,
            "-c:a",
            "copy",
            "-movflags",
            "+faststart",
            "-shortest",
            "-y",
            output_path,
        ]
    else:
        cmd = [
            ffmpeg,
            *inputs,
            "-map",
            "0:v",
            "-map",
            "1:a",
            "-c:v",
            "copy",
            "-c:a",
            "copy",
            "-movflags",
            "+faststart",
            "-shortest",
            "-y",
            output_path,
        ]

    try:
        run_ffmpeg(cmd)
    finally:
        if title_overlay_path and os.path.isfile(title_overlay_path):
            try:
                os.remove(title_overlay_path)
            except OSError:
                pass


def _escape_drawtext_text(text: str) -> str:
    # Escape characters that have special meaning in FFmpeg drawtext.
    return (
        text.replace("\\", "\\\\")
        .replace(":", "\\:")
        .replace("'", "\\'")
        .replace("%", "\\%")
        .replace(",", "\\,")
    )


def _wrap_title_lines(text: str, width_pct: int, font_size: int) -> List[str]:
    clean = " ".join((text or "").split())
    if not clean:
        return []

    usable_px = max(240, int(OUTPUT_WIDTH * (width_pct / 100.0)) - 48)
    char_budget = max(6, int(usable_px / max(14.0, font_size * 0.95)))

    lines: List[str] = []
    current = ""
    current_width = 0.0
    for ch in clean:
        ch_width = 1.0 if ord(ch) > 127 else 0.58
        if current and current_width + ch_width > char_budget:
            lines.append(current)
            current = ch
            current_width = ch_width
        else:
            current += ch
            current_width += ch_width

    if current:
        lines.append(current)

    return lines[:2]


def _render_title_overlay(
    title_lines: List[str],
    output_path: str,
    font_path: str,
    title_font_size: int,
    title_padding: int,
    width_pct: int,
):
    width = max(520, int(OUTPUT_WIDTH * (min(98, width_pct) / 100.0)))
    line_spacing = max(6, int(title_font_size * 0.18))
    padding_x = max(28, title_padding * 3)
    padding_y = max(10, title_padding)

    font = _load_pillow_font(font_path, title_font_size)
    dummy = Image.new("RGBA", (width, 400), (0, 0, 0, 0))
    draw = ImageDraw.Draw(dummy)

    line_sizes = []
    max_text_width = 0
    total_text_height = 0
    for line in title_lines:
        bbox = draw.textbbox((0, 0), line, font=font, stroke_width=3)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        line_sizes.append((line, tw, th))
        max_text_width = max(max_text_width, tw)
        total_text_height += th
    if line_sizes:
        total_text_height += line_spacing * (len(line_sizes) - 1)

    img_w = min(width, max_text_width + padding_x * 2)
    img_h = total_text_height + padding_y * 2
    image = Image.new("RGBA", (img_w, img_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    shadow_offset = 6
    draw.rounded_rectangle(
        [(shadow_offset, shadow_offset), (img_w - 1, img_h - 1)],
        radius=22,
        fill=(32, 18, 0, 110),
    )
    draw.rounded_rectangle(
        [(0, 0), (img_w - shadow_offset - 1, img_h - shadow_offset - 1)],
        radius=22,
        fill=(255, 198, 34, 238),
        outline=(255, 231, 167, 255),
        width=2,
    )
    draw.rounded_rectangle(
        [(0, 0), (img_w - shadow_offset - 1, max(18, padding_y + 8))],
        radius=22,
        fill=(255, 225, 116, 120),
    )

    y = padding_y
    for line, tw, th in line_sizes:
        usable_w = img_w - shadow_offset
        x = max(0, (usable_w - tw) // 2)
        shadow_color = (99, 54, 0, 120)
        title_color = (20, 18, 16, 255)
        for dx, dy in ((2, 2), (3, 3)):
            draw.text(
                (x + dx, y + dy),
                line,
                font=font,
                fill=shadow_color,
                stroke_width=1,
                stroke_fill=(170, 104, 0, 90),
            )
        for dx, dy in ((0, 0), (1, 0), (0, 1), (1, 1)):
            draw.text(
                (x + dx, y + dy),
                line,
                font=font,
                fill=title_color,
                stroke_width=1,
                stroke_fill=(255, 234, 186, 90),
            )
        draw.text(
            (x, y),
            line,
            font=font,
            fill=title_color,
            stroke_width=1,
            stroke_fill=(255, 234, 186, 90),
        )
        y += th + line_spacing

    image.save(output_path, "PNG")


def _load_pillow_font(font_path: str, size: int):
    candidates = [font_path] if font_path else []
    candidates.extend(
        [
            r"C:\Windows\Fonts\msyh.ttc",
            r"C:\Windows\Fonts\Deng.ttf",
            r"C:\Windows\Fonts\simhei.ttf",
            r"C:\Windows\Fonts\simsun.ttc",
        ]
    )
    for candidate in candidates:
        if candidate and os.path.isfile(candidate):
            try:
                return ImageFont.truetype(candidate, size)
            except Exception:
                continue
    return ImageFont.load_default()





def get_available_transitions() -> List[str]:
    return XFADE_TRANSITIONS.copy()


def get_available_ken_burns() -> List[str]:
    return list(KEN_BURNS_PRESETS.keys())
