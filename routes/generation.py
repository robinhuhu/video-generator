from flask import Blueprint, request, jsonify, send_file
import os, json, threading
from routes.helpers import *
import tempfile
from services.ffmpeg_utils import find_ffmpeg, run_ffmpeg
from services.audio_ducking import threshold_linear_from_db, duck_gain_from_db

generation_bp = Blueprint("generation", __name__)

generation_queue = []
generation_queue_paused = False
generation_queue_active_project = None
generation_queue_lock = threading.Lock()


def _queue_snapshot():
    with generation_queue_lock:
        return {
            "paused": generation_queue_paused,
            "active_project_id": generation_queue_active_project,
            "queued_project_ids": [item.get("project_id", "") for item in generation_queue],
            "queued_count": len(generation_queue),
        }


def _start_next_generation_if_idle():
    global generation_queue_active_project
    with generation_queue_lock:
        if generation_queue_paused:
            return
        if generation_queue_active_project:
            return
        if not generation_queue:
            return
        item = generation_queue.pop(0)
        project_id = item.get("project_id")
        config = item.get("config") or {}
        render_options = item.get("render_options") or {}
        generation_queue_active_project = project_id
        status = generation_status.get(project_id) or {}
        status["running"] = True
        status["queued"] = False
        status["queue_position"] = 0
        status["message"] = "任务已出队，开始生成..."
        generation_status[project_id] = status

    def _runner():
        global generation_queue_active_project
        try:
            _generate_video_worker(project_id, config, render_options)
        finally:
            with generation_queue_lock:
                generation_queue_active_project = None
            _start_next_generation_if_idle()

    threading.Thread(target=_runner, daemon=True).start()


def _enqueue_generation_task(project_id: str, config: dict, render_options: dict):
    with generation_queue_lock:
        generation_queue.append(
            {
                "project_id": project_id,
                "config": config,
                "render_options": render_options,
            }
        )
        return len(generation_queue)

# ===================== 鑺傚忛𕸮鏁?API =====================

@generation_bp.route("/api/projects/<project_id>/pacing/preview", methods=["POST"])
def pacing_preview(project_id):
    config = pm.get_project(project_id)
    if not config:
        return jsonify({"error": "Project not found"}), 404

    scenes = config.get("scenes", [])
    if not scenes:
        return jsonify({"error": "Please add at least one scene"}), 400

    data = request.get_json(silent=True) or {}
    override_pacing = data.get("pacing", {}) or {}
    base_pacing = (config.get("resolved_templates", {}) or {}).get("pacing", {}) or {}

    try:
        result = recommend_scene_durations(
            scenes=scenes,
            base_pacing=base_pacing,
            override_pacing=override_pacing,
        )
    except Exception as e:
        return jsonify({"error": f"Pacing preview failed: {str(e)}"}), 400

    return jsonify(result)


@generation_bp.route("/api/projects/<project_id>/pacing/apply", methods=["POST"])
def pacing_apply(project_id):
    config = pm.get_project(project_id)
    if not config:
        return jsonify({"error": "Project not found"}), 404

    scenes = config.get("scenes", [])
    if not scenes:
        return jsonify({"error": "Please add at least one scene"}), 400

    data = request.get_json(silent=True) or {}
    apply_indices = data.get("apply_indices")
    recommendations = data.get("scene_recommendations")

    if apply_indices is not None and not isinstance(apply_indices, list):
        return jsonify({"error": "apply_indices must be an array of scene indices"}), 400

    if not recommendations:
        override_pacing = data.get("pacing", {}) or {}
        base_pacing = (config.get("resolved_templates", {}) or {}).get("pacing", {}) or {}
        computed = recommend_scene_durations(
            scenes=scenes,
            base_pacing=base_pacing,
            override_pacing=override_pacing,
        )
        recommendations = computed.get("scene_recommendations", [])

    try:
        new_scenes = apply_recommended_durations(
            scenes=scenes,
            recommendations=recommendations,
            apply_indices=apply_indices,
        )
    except Exception as e:
        return jsonify({"error": f"Pacing apply failed: {str(e)}"}), 400

    updated = pm.update_project(project_id, {"scenes": new_scenes})
    total_duration = 0.0
    for i, scene in enumerate(new_scenes):
        total_duration += float(scene.get("duration", 5.0) or 5.0)
        if i < len(new_scenes) - 1:
            total_duration -= float(scene.get("transition_duration", 0.8) or 0.8)

    return jsonify(
        {
            "ok": True,
            "scene_count": len(new_scenes),
            "estimated_total_duration": round(max(0.0, total_duration), 2),
            "scenes": updated.get("scenes", []),
        }
    )


def _build_tts_fit_result(
    scenes,
    voice,
    rate,
    volume,
    pitch,
    lead_in_sec=0.25,
    tail_sec=0.35,
    min_scene_sec=1.8,
    max_scene_sec=12.0,
    transition_guard_sec=0.25,
):
    def _fallback_estimate_sec(scene, script_text, dialogues_obj):
        cached = float(scene.get("tts_duration_sec", 0.0) or 0.0)
        if cached > 0:
            return round(cached, 2), "cached_tts_duration"

        merged_text = script_text
        if isinstance(dialogues_obj, list) and len(dialogues_obj) > 0:
            merged_text = " ".join(
                sanitize_text(item.get("text", ""))
                for item in dialogues_obj
                if isinstance(item, dict)
            ).strip()
        if not merged_text:
            return 0.0, "no_text"

        weighted = 0.0
        for ch in merged_text:
            if "\u4e00" <= ch <= "\u9fff":
                weighted += 1.0
            elif ch.strip():
                weighted += 0.5
        return round(max(0.8, weighted / 4.5), 2), "text_estimate_fallback"

    recommendations = []
    total_duration = 0.0

    for index, scene in enumerate(scenes):
        dialogues = sanitize_obj(scene.get("dialogues"))
        script = sanitize_text(scene.get("script", ""))
        current_duration = float(scene.get("duration", 5.0) or 5.0)
        transition_duration = float(scene.get("transition_duration", 0.8) or 0.8)
        guard_floor = max(float(min_scene_sec), transition_duration + float(transition_guard_sec))

        if isinstance(dialogues, list) and len(dialogues) > 0:
            try:
                duration_ms = probe_speech_duration_ms(
                    dialogues=dialogues,
                    voice=voice,
                    rate=rate,
                    volume=volume,
                    pitch=pitch,
                )
                source = "dialogues_probe"
            except Exception:
                fallback_sec, fallback_source = _fallback_estimate_sec(scene, script, dialogues)
                duration_ms = int(round(fallback_sec * 1000))
                source = fallback_source
        elif script:
            try:
                duration_ms = probe_speech_duration_ms(
                    text=script,
                    voice=voice,
                    rate=rate,
                    volume=volume,
                    pitch=pitch,
                )
                source = "script_probe"
            except Exception:
                fallback_sec, fallback_source = _fallback_estimate_sec(scene, script, dialogues)
                duration_ms = int(round(fallback_sec * 1000))
                source = fallback_source
        else:
            duration_ms = 0
            source = "existing_duration"

        tts_duration_sec = round(max(0.0, duration_ms) / 1000.0, 2)
        if tts_duration_sec > 0:
            recommended = tts_duration_sec + float(lead_in_sec) + float(tail_sec)
            recommended = max(guard_floor, min(float(max_scene_sec), recommended))
            reasons = [
                f"tts={tts_duration_sec:.2f}s({source})",
                f"lead_in={float(lead_in_sec):.2f}s",
                f"tail={float(tail_sec):.2f}s",
                f"transition_guard_floor={guard_floor:.2f}s",
            ]
        else:
            recommended = max(guard_floor, current_duration)
            reasons = [
                "no_tts_text_detected",
                f"keep_current={current_duration:.2f}s",
                f"transition_guard_floor={guard_floor:.2f}s",
            ]

        recommended = round(recommended, 2)
        total_duration += recommended
        recommendations.append(
            {
                "scene_index": index,
                "current_duration": round(current_duration, 2),
                "recommended_duration": recommended,
                "tts_duration_sec": tts_duration_sec,
                "reasons": reasons,
            }
        )

    return {
        "mode": "tts_fit",
        "estimated_total_duration": round(total_duration, 2),
        "scene_recommendations": recommendations,
    }


@generation_bp.route("/api/projects/<project_id>/tts-fit/preview", methods=["POST"])
def tts_fit_preview(project_id):
    config = pm.get_project(project_id)
    if not config:
        return jsonify({"error": "Project not found"}), 404

    scenes = config.get("scenes", [])
    if not scenes:
        return jsonify({"error": "Please add at least one scene"}), 400

    data = request.get_json(silent=True) or {}
    voice = sanitize_text(data.get("voice", config.get("tts_voice", "xiaoxiao")))
    rate = sanitize_text(data.get("rate", config.get("tts_rate", "+0%")))
    volume = sanitize_text(data.get("volume", config.get("tts_volume", "+0%")))
    pitch = sanitize_text(data.get("pitch", config.get("tts_pitch", "+0Hz")))
    lead_in_sec = max(0.0, min(2.0, float(data.get("lead_in_sec", 0.25) or 0.25)))
    tail_sec = max(0.0, min(3.0, float(data.get("tail_sec", 0.35) or 0.35)))
    min_scene_sec = max(0.8, min(20.0, float(data.get("min_scene_sec", 1.8) or 1.8)))
    max_scene_sec = max(min_scene_sec, min(30.0, float(data.get("max_scene_sec", 12.0) or 12.0)))
    transition_guard_sec = max(0.0, min(3.0, float(data.get("transition_guard_sec", 0.25) or 0.25)))

    try:
        result = _build_tts_fit_result(
            scenes,
            voice=voice,
            rate=rate,
            volume=volume,
            pitch=pitch,
            lead_in_sec=lead_in_sec,
            tail_sec=tail_sec,
            min_scene_sec=min_scene_sec,
            max_scene_sec=max_scene_sec,
            transition_guard_sec=transition_guard_sec,
        )
    except Exception as e:
        return jsonify({"error": f"TTS fit preview failed: {str(e)}"}), 400

    result["fit_config"] = {
        "voice": voice,
        "rate": rate,
        "volume": volume,
        "pitch": pitch,
        "lead_in_sec": lead_in_sec,
        "tail_sec": tail_sec,
        "min_scene_sec": min_scene_sec,
        "max_scene_sec": max_scene_sec,
        "transition_guard_sec": transition_guard_sec,
    }
    return jsonify(result)


@generation_bp.route("/api/projects/<project_id>/tts-fit/apply", methods=["POST"])
def tts_fit_apply(project_id):
    config = pm.get_project(project_id)
    if not config:
        return jsonify({"error": "Project not found"}), 404

    scenes = config.get("scenes", [])
    if not scenes:
        return jsonify({"error": "Please add at least one scene"}), 400

    data = request.get_json(silent=True) or {}
    apply_indices = data.get("apply_indices")
    if apply_indices is not None and not isinstance(apply_indices, list):
        return jsonify({"error": "apply_indices must be an array of scene indices"}), 400

    recommendations = data.get("scene_recommendations")
    fit_config = data.get("fit_config", {}) or {}
    voice = sanitize_text(data.get("voice", fit_config.get("voice", config.get("tts_voice", "xiaoxiao"))))
    rate = sanitize_text(data.get("rate", fit_config.get("rate", config.get("tts_rate", "+0%"))))
    volume = sanitize_text(data.get("volume", fit_config.get("volume", config.get("tts_volume", "+0%"))))
    pitch = sanitize_text(data.get("pitch", fit_config.get("pitch", config.get("tts_pitch", "+0Hz"))))

    if not recommendations:
        try:
            computed = _build_tts_fit_result(
                scenes,
                voice=voice,
                rate=rate,
                volume=volume,
                pitch=pitch,
                lead_in_sec=max(0.0, min(2.0, float(fit_config.get("lead_in_sec", 0.25) or 0.25))),
                tail_sec=max(0.0, min(3.0, float(fit_config.get("tail_sec", 0.35) or 0.35))),
                min_scene_sec=max(0.8, min(20.0, float(fit_config.get("min_scene_sec", 1.8) or 1.8))),
                max_scene_sec=max(1.8, min(30.0, float(fit_config.get("max_scene_sec", 12.0) or 12.0))),
                transition_guard_sec=max(0.0, min(3.0, float(fit_config.get("transition_guard_sec", 0.25) or 0.25))),
            )
            recommendations = computed.get("scene_recommendations", [])
        except Exception as e:
            return jsonify({"error": f"TTS fit apply failed: {str(e)}"}), 400

    try:
        new_scenes = apply_recommended_durations(
            scenes=scenes,
            recommendations=recommendations,
            apply_indices=apply_indices,
        )
    except Exception as e:
        return jsonify({"error": f"TTS fit apply failed: {str(e)}"}), 400

    tts_map = {
        int(item.get("scene_index")): float(item.get("tts_duration_sec", 0.0) or 0.0)
        for item in recommendations
        if item.get("scene_index") is not None
    }
    apply_set = set(apply_indices) if apply_indices else None
    for idx, scene in enumerate(new_scenes):
        if idx not in tts_map:
            continue
        if apply_set is not None and idx not in apply_set:
            continue
        scene["tts_duration_sec"] = round(tts_map[idx], 2)

    updated = pm.update_project(project_id, {"scenes": new_scenes})
    total_duration = 0.0
    for i, scene in enumerate(new_scenes):
        total_duration += float(scene.get("duration", 5.0) or 5.0)
        if i < len(new_scenes) - 1:
            total_duration -= float(scene.get("transition_duration", 0.8) or 0.8)

    return jsonify(
        {
            "ok": True,
            "mode": "tts_fit",
            "scene_count": len(new_scenes),
            "estimated_total_duration": round(max(0.0, total_duration), 2),
            "scenes": updated.get("scenes", []),
        }
    )


# ===================== Ducking API =====================

@generation_bp.route("/api/projects/<project_id>/ducking/preview", methods=["POST"])
def ducking_preview(project_id):
    config = pm.get_project(project_id)
    if not config:
        return jsonify({"error": "Project not found"}), 404

    data = request.get_json(silent=True) or {}
    req_scenes = sanitize_obj(data.get("scenes"))
    scenes = req_scenes if isinstance(req_scenes, list) and len(req_scenes) > 0 else config.get("scenes", [])
    if not scenes:
        return jsonify({"error": "Please add at least one scene"}), 400

    override = data.get("ducking", {}) or {}
    try:
        validate_ducking_config(override)
        resolved = resolve_ducking_config(config.get("ducking_config", {}), override)
    except ValueError as e:
        return jsonify({"error": str(e)}), 400

    segments = estimate_speech_segments(scenes)
    return jsonify(
        {
            "ducking_config": resolved,
            "speech_segments": segments,
            "segment_count": len(segments),
        }
    )


@generation_bp.route("/api/projects/<project_id>/ducking/apply", methods=["POST"])
def ducking_apply(project_id):
    config = pm.get_project(project_id)
    if not config:
        return jsonify({"error": "Project not found"}), 404

    data = request.get_json(silent=True) or {}
    override = data.get("ducking", {}) or {}
    try:
        validate_ducking_config(override)
        resolved = resolve_ducking_config(config.get("ducking_config", {}), override)
    except ValueError as e:
        return jsonify({"error": str(e)}), 400

    updated = pm.update_project(project_id, {"ducking_config": resolved})
    return jsonify({"ok": True, "ducking_config": updated.get("ducking_config", {})})

# ===================== TTS 棰勮 API =====================

@generation_bp.route("/api/tts-preview", methods=["POST"])
def tts_preview():
    """棰勮鍗曚釜鍒嗛暅鐨?TTS 鏁堟灉"""
    data = request.get_json() or {}
    text = sanitize_text(data.get("text", ""))
    voice = data.get("voice", "zh-CN-YunxiNeural")
    rate = data.get("rate", "+0%")
    dialogues = sanitize_obj(data.get("dialogues"))

    if not text and not dialogues:
        return jsonify({"error": "Please provide text"}), 400

    if voice in CHINESE_VOICES:
        voice = CHINESE_VOICES[voice]

    import tempfile
    unique_hash = hash(text if not dialogues else str(dialogues)) & 0xFFFFFFFF
    output_path = os.path.join(tempfile.gettempdir(), f"tts_preview_{unique_hash}.mp3")

    try:
        if dialogues and len(dialogues) > 0:
            result = synthesize_multi_role_speech(dialogues, output_path)
        else:
            result = synthesize_speech(text, output_path, voice, rate)
            
        return jsonify({
            "audio_url": f"/api/audio-file?path={output_path}",
            "duration_ms": result.duration_ms,
            "word_timestamps": [w.to_dict() for w in result.word_timestamps],
        })
    except Exception as e:
        return jsonify({"error": f"TTS 鍚堟垚澶辫触: {str(e)}"}), 500


@generation_bp.route("/api/tts-preview-ab", methods=["POST"])
def tts_preview_ab():
    """TTS 音色 A/B 试听。"""
    data = request.get_json() or {}
    text = sanitize_text(data.get("text", ""))
    voice_a = sanitize_text(data.get("voice_a", data.get("voice", "zh-CN-YunxiNeural")))
    voice_b = sanitize_text(data.get("voice_b", "zh-CN-XiaoxiaoNeural"))
    rate = sanitize_text(data.get("rate", "+0%"))
    volume = sanitize_text(data.get("volume", "+0%"))
    pitch = sanitize_text(data.get("pitch", "+0Hz"))

    if not text:
        return jsonify({"error": "Please provide text"}), 400
    if not voice_a:
        return jsonify({"error": "voice_a is required"}), 400
    if not voice_b:
        return jsonify({"error": "voice_b is required"}), 400
    if sanitize_text(voice_a) == sanitize_text(voice_b):
        return jsonify({"error": "A/B 音色不能相同"}), 400

    if voice_a in CHINESE_VOICES:
        voice_a = CHINESE_VOICES[voice_a]
    if voice_b in CHINESE_VOICES:
        voice_b = CHINESE_VOICES[voice_b]

    import tempfile
    seed = f"{text}|{voice_a}|{voice_b}|{rate}|{volume}|{pitch}"
    unique_hash = hash(seed) & 0xFFFFFFFF
    out_a = os.path.join(tempfile.gettempdir(), f"tts_preview_ab_a_{unique_hash}.mp3")
    out_b = os.path.join(tempfile.gettempdir(), f"tts_preview_ab_b_{unique_hash}.mp3")

    try:
        res_a = synthesize_speech(text, out_a, voice_a, rate, volume, pitch)
        res_b = synthesize_speech(text, out_b, voice_b, rate, volume, pitch)
        return jsonify(
            {
                "audio_url_a": f"/api/audio-file?path={out_a}",
                "audio_url_b": f"/api/audio-file?path={out_b}",
                "duration_ms_a": int(res_a.duration_ms),
                "duration_ms_b": int(res_b.duration_ms),
                "voice_a": voice_a,
                "voice_b": voice_b,
            }
        )
    except Exception as e:
        return jsonify({"error": f"TTS A/B 试听失败: {str(e)}"}), 500


@generation_bp.route("/api/audio-file", methods=["GET"])
def serve_audio():
    """鎻愪緵闊抽鏂囦欢涓嬭浇"""
    path = request.args.get("path", "")
    if os.path.isfile(path):
        return send_file(path, mimetype="audio/mpeg")
    return jsonify({"error": "File not found"}), 404


@generation_bp.route("/api/projects/<project_id>/mix-preview", methods=["POST"])
def mix_preview(project_id):
    config = pm.get_project(project_id)
    if not config:
        return jsonify({"error": "Project not found"}), 404

    data = request.get_json(silent=True) or {}
    req_scenes = sanitize_obj(data.get("scenes"))
    scenes = req_scenes if isinstance(req_scenes, list) and len(req_scenes) > 0 else (config.get("scenes", []) or [])
    if not scenes:
        return jsonify({"error": "No scenes available"}), 400

    preview_sec = float(data.get("duration_sec", 5.0) or 5.0)
    preview_sec = max(2.0, min(12.0, preview_sec))

    source_scene = None
    for s in scenes:
        script = sanitize_text(s.get("script", ""))
        dialogues = sanitize_obj(s.get("dialogues"))
        if script or (isinstance(dialogues, list) and len(dialogues) > 0):
            source_scene = s
            break

    if not source_scene:
        return jsonify({"error": "请先填写至少一条解说文案"}), 400

    voice = sanitize_text(data.get("voice", config.get("tts_voice", "xiaoxiao")))
    rate = sanitize_text(data.get("rate", config.get("tts_rate", "+0%")))
    volume = sanitize_text(data.get("volume", config.get("tts_volume", "+0%")))
    pitch = sanitize_text(data.get("pitch", config.get("tts_pitch", "+0Hz")))
    script = sanitize_text(source_scene.get("script", ""))
    dialogues = sanitize_obj(source_scene.get("dialogues"))
    if voice in CHINESE_VOICES:
        voice = CHINESE_VOICES[voice]

    bgm_path = sanitize_text(data.get("bgm_path", config.get("bgm_path", "")))
    bgm_exists = bool(bgm_path and os.path.isfile(bgm_path))
    bgm_volume = max(0.0, min(1.0, float(data.get("bgm_volume", config.get("bgm_volume", 0.15)) or 0.15)))

    duck_override = data.get("ducking", {}) or {}
    try:
        validate_ducking_config(duck_override)
        duck_cfg = resolve_ducking_config(config.get("ducking_config", {}), duck_override)
    except ValueError as e:
        return jsonify({"error": str(e)}), 400

    ffmpeg = find_ffmpeg()
    unique = abs(hash(f"{project_id}|{script}|{dialogues}|{bgm_path}|{bgm_volume}|{duck_cfg}")) & 0xFFFFFFFF
    voice_path = os.path.join(tempfile.gettempdir(), f"mix_preview_voice_{unique}.mp3")
    mix_path = os.path.join(tempfile.gettempdir(), f"mix_preview_out_{unique}.m4a")

    try:
        if isinstance(dialogues, list) and len(dialogues) > 0:
            synthesize_multi_role_speech(dialogues, voice_path)
        else:
            synthesize_speech(script, voice_path, voice, rate, volume, pitch)

        if not bgm_exists:
            cmd = [
                ffmpeg,
                "-i", voice_path,
                "-t", str(preview_sec),
                "-c:a", "aac",
                "-ar", "48000",
                "-ac", "1",
                "-b:a", "128k",
                "-y",
                mix_path,
            ]
            run_ffmpeg(cmd)
        else:
            use_sidechain = bool(duck_cfg.get("enabled", False))
            if use_sidechain:
                duck_gain = max(duck_gain_from_db(float(duck_cfg.get("ducking_db", -12.0))), 0.01)
                preduck_gain = max(0.0, min(2.0, float(bgm_volume) / duck_gain))
                threshold = threshold_linear_from_db(float(duck_cfg.get("threshold_db", -28.0)))
                ratio = float(duck_cfg.get("ratio", 6.0))
                attack = int(duck_cfg.get("attack_ms", 120))
                release = int(duck_cfg.get("release_ms", 250))
                filter_str = (
                    f"[0:a]atrim=0:{preview_sec},asetpts=N/SR/TB[voice];"
                    f"[1:a]aloop=loop=-1:size=2e+09,atrim=0:{preview_sec},asetpts=N/SR/TB,volume={preduck_gain}[bgm_preduck];"
                    f"[bgm_preduck][voice]sidechaincompress=threshold={threshold}:ratio={ratio}:attack={attack}:release={release}[bgm_duck];"
                    "[voice][bgm_duck]amix=inputs=2:duration=shortest:dropout_transition=1,alimiter=limit=0.95[aout]"
                )
            else:
                filter_str = (
                    f"[0:a]atrim=0:{preview_sec},asetpts=N/SR/TB[voice];"
                    f"[1:a]aloop=loop=-1:size=2e+09,atrim=0:{preview_sec},asetpts=N/SR/TB,volume={bgm_volume}[bgm];"
                    "[voice][bgm]amix=inputs=2:duration=shortest:dropout_transition=1,alimiter=limit=0.95[aout]"
                )

            cmd = [
                ffmpeg,
                "-i", voice_path,
                "-i", bgm_path,
                "-filter_complex", filter_str,
                "-map", "[aout]",
                "-c:a", "aac",
                "-ar", "48000",
                "-ac", "2",
                "-b:a", "160k",
                "-y",
                mix_path,
            ]
            run_ffmpeg(cmd)

        return jsonify({
            "ok": True,
            "audio_url": f"/api/audio-file?path={mix_path}",
            "duration_sec": preview_sec,
            "bgm_detected": bgm_exists,
        })
    except Exception as e:
        return jsonify({"error": f"混音试听失败: {str(e)}"}), 500


# ===================== 瑙嗛鐢熸垚 API =====================

@generation_bp.route("/api/projects/<project_id>/partial-render/suggest", methods=["GET"])
def suggest_partial_render(project_id):
    config = pm.get_project(project_id)
    if not config:
        return jsonify({"error": "Project not found"}), 404
    summary = _compute_changed_scene_indices(config)
    return jsonify(
        {
            "ok": True,
            "has_baseline": summary.get("has_baseline", False),
            "total_scene_count": summary.get("total_scene_count", 0),
            "changed_scene_indices": summary.get("changed_scene_indices", []),
            "changed_count": summary.get("changed_count", 0),
            "reused_count_estimate": summary.get("reused_count_estimate", 0),
            "last_rendered_at": summary.get("last_rendered_at", ""),
        }
    )


@generation_bp.route("/api/projects/<project_id>/generate", methods=["POST"])
def generate_video(project_id, req=None):
    """鍚姩瑙嗛鐢熸垚浠诲姟"""
    config = pm.get_project(project_id)
    if not config:
        return jsonify({"error": "Project not found"}), 404

    scenes = config.get("scenes", [])
    if not scenes:
        return jsonify({"error": "Please add at least one scene"}), 400

    req = req if isinstance(req, dict) else (request.get_json(silent=True) or {})
    config["enable_subtitles"] = req.get("enable_subtitles", True)
    config["font_size"] = max(24, min(96, int(req.get("font_size", config.get("font_size", 56)) or 56)))
    config["margin_l"] = max(20, min(180, int(req.get("margin_l", config.get("margin_l", 40)) or 40)))
    # Keep enough bottom-safe area to avoid subtitle clipping on short-video players.
    config["margin_v"] = max(140, min(520, int(req.get("margin_v", config.get("margin_v", 180)) or 180)))
    config["subtitle_style"] = sanitize_text(req.get("subtitle_style", config.get("subtitle_style", "default")))
    config["subtitle_font"] = sanitize_text(req.get("subtitle_font", config.get("subtitle_font", "yahei")))
    config["video_title"] = sanitize_text(req.get("video_title", config.get("video_title", "")))
    config["video_title_font"] = sanitize_text(req.get("video_title_font", config.get("video_title_font", "yahei")))
    config["video_title_x_pct"] = int(req.get("video_title_x_pct", config.get("video_title_x_pct", 50)) or 50)
    config["video_title_y_pct"] = int(req.get("video_title_y_pct", config.get("video_title_y_pct", 8)) or 8)
    config["video_title_font_size"] = int(req.get("video_title_font_size", config.get("video_title_font_size", 44)) or 44)
    config["video_title_width_pct"] = int(req.get("video_title_width_pct", config.get("video_title_width_pct", 84)) or 84)
    config["video_title_padding"] = int(req.get("video_title_padding", config.get("video_title_padding", 14)) or 14)
    config["creator_username"] = sanitize_text(req.get("creator_username", config.get("creator_username", "")))
    config["render_profile"] = normalize_render_profile(req.get("render_profile") or config.get("render_profile"))
    config["subtitle_char_limit"] = int(req.get("subtitle_char_limit", config.get("subtitle_char_limit", 56)) or 56)
    output_variant = sanitize_text(req.get("output_variant", "default")).strip().lower()
    if output_variant not in {"default", "story_preview", "story_final"}:
        return jsonify({"error": "Unsupported output_variant"}), 400
    partial_render_mode = sanitize_text(req.get("partial_render_mode", "auto")).strip().lower()
    if partial_render_mode not in {"auto", "force_partial", "force_full"}:
        partial_render_mode = "auto"
    rerender_scope = sanitize_text(req.get("rerender_scope", "full")).strip().lower()
    if rerender_scope not in {"full", "audio_only", "subtitles_only", "visual_only"}:
        rerender_scope = "full"
    selected_scene_indices = req.get("selected_scene_indices", []) or []
    if not isinstance(selected_scene_indices, list):
        return jsonify({"error": "selected_scene_indices must be an array"}), 400
    selected_scene_indices = sorted(
        {
            int(idx)
            for idx in selected_scene_indices
            if isinstance(idx, int) or (isinstance(idx, str) and str(idx).strip().isdigit())
        }
    )
    partial_render_fallback_reason = ""
    requested_partial = bool(req.get("partial_render_selected_only", False))
    auto_select_changed = bool(req.get("auto_select_changed", True))
    if partial_render_mode == "force_full":
        selected_scene_indices = []
        partial_render_selected_only = False
        partial_render_fallback_reason = "forced_full_mode"
    else:
        if requested_partial and len(selected_scene_indices) == 0 and auto_select_changed:
            changed_summary = _compute_changed_scene_indices(config)
            if changed_summary.get("has_baseline") and changed_summary.get("changed_count", 0) > 0:
                selected_scene_indices = changed_summary.get("changed_scene_indices", [])
            elif partial_render_mode == "force_partial":
                partial_render_fallback_reason = "force_partial_no_changed_scenes"
        partial_render_selected_only = requested_partial and len(selected_scene_indices) > 0
        if partial_render_mode == "force_partial" and not partial_render_selected_only:
            partial_render_fallback_reason = partial_render_fallback_reason or "force_partial_no_selected_scenes"
        if partial_render_mode == "auto" and requested_partial and not partial_render_selected_only and not partial_render_fallback_reason:
            partial_render_fallback_reason = "auto_no_selected_scenes"
    config["resolved_templates"] = config.get("resolved_templates", {}) or {}
    config["resolved_templates"]["intro_outro"] = _normalize_intro_outro_vars(config)
    pm.update_project(
        project_id,
        {
            "render_profile": config["render_profile"],
            "subtitle_char_limit": config["subtitle_char_limit"],
            "subtitle_style": config["subtitle_style"],
            "subtitle_font": config["subtitle_font"],
            "video_title": config["video_title"],
            "video_title_font": config["video_title_font"],
            "video_title_x_pct": config["video_title_x_pct"],
            "video_title_y_pct": config["video_title_y_pct"],
            "video_title_font_size": config["video_title_font_size"],
            "video_title_width_pct": config["video_title_width_pct"],
            "video_title_padding": config["video_title_padding"],
            "creator_username": config["creator_username"],
            "resolved_templates": config["resolved_templates"],
        },
    )

    preflight_issues = collect_text_issues({"scenes": scenes})
    if preflight_issues:
        return jsonify({
            "error": "检测到疑似乱码文本，请先修复后再生成",
            "issues": preflight_issues,
        }), 400

    gate = run_preflight_checks(config, scenes)
    if not gate.get("ok", False):
        return jsonify({"error": "生成前检查未通过", "preflight": gate}), 400

    # 妫€鏌ユ槸鍚﹀凡鍦ㄧ敓鎴愪腑
    if project_id in generation_status and (
        generation_status[project_id].get("running") or generation_status[project_id].get("queued")
    ):
        return jsonify({"error": "Video generation already running"}), 409

    generation_status[project_id] = {
        "running": False,
        "queued": True,
        "progress": 0,
        "message": "正在初始化...",
        "error": None,
        "done": False,
        "stage": "prepare",
        "stages": _make_generation_stages("prepare", "running"),
        "logs": [{"stage": "prepare", "message": "正在初始化..."}],
        "queues": [],
        "partial_render_mode": partial_render_mode,
        "rerender_scope": rerender_scope,
        "partial_render_selected_only": partial_render_selected_only,
        "selected_scene_indices": selected_scene_indices,
        "partial_render_fallback_reason": partial_render_fallback_reason,
        "partial_render_summary": None,
        "preflight": gate,
        "quality_report": None,
        "has_previous_output": bool(os.path.isfile(pm.get_previous_output_path(project_id))),
        "has_previous_quality_report": bool(os.path.isfile(pm.get_previous_quality_report_path(project_id))),
        "cancel_requested": False,
        "queue_position": None,
        "output_variant": output_variant,
    }

    # 鍦ㄥ悗鍙扮嚎绋嬩腑鎵ц鐢熸垚
    queue_pos = _enqueue_generation_task(
        project_id,
        config,
        {
            "partial_render_mode": partial_render_mode,
            "rerender_scope": rerender_scope,
            "partial_render_selected_only": partial_render_selected_only,
            "selected_scene_indices": selected_scene_indices,
            "partial_render_fallback_reason": partial_render_fallback_reason,
            "output_variant": output_variant,
            "include_uploaded_voiceover": bool(req.get("include_uploaded_voiceover", True)),
        },
    )
    generation_status[project_id]["queue_position"] = queue_pos
    generation_status[project_id]["message"] = f"排队中，前方 {max(0, queue_pos - 1)} 个任务"
    _start_next_generation_if_idle()
    return jsonify({"status": "queued", "queue": _queue_snapshot()})


@generation_bp.route("/api/projects/<project_id>/status", methods=["GET"])
def get_generation_status(project_id):
    """鏌ヨ瑙嗛鐢熸垚杩涘害"""
    status = generation_status.get(project_id, {
        "running": False,
        "queued": False,
        "progress": 0,
        "message": "Not started",
        "error": None,
        "done": False,
        "stage": "prepare",
        "stages": _make_generation_stages("prepare", "running"),
        "logs": [],
        "queues": [],
        "partial_render_mode": "auto",
        "rerender_scope": "full",
        "partial_render_selected_only": False,
        "selected_scene_indices": [],
        "partial_render_fallback_reason": "",
        "cancel_requested": False,
        "queue_position": None,
        "partial_render_summary": None,
        "preflight": None,
        "quality_report": None,
        "has_previous_output": bool(os.path.isfile(pm.get_previous_output_path(project_id))),
        "has_previous_quality_report": bool(os.path.isfile(pm.get_previous_quality_report_path(project_id))),
    })
    if status.get("queued"):
        with generation_queue_lock:
            pos = None
            for idx, item in enumerate(generation_queue, start=1):
                if item.get("project_id") == project_id:
                    pos = idx
                    break
            status["queue_position"] = pos
            if pos is not None:
                status["message"] = f"排队中，前方 {max(0, pos - 1)} 个任务"
    return jsonify(status)


@generation_bp.route("/api/generation/queue", methods=["GET"])
def get_generation_queue():
    return jsonify({"ok": True, "queue": _queue_snapshot()})


@generation_bp.route("/api/generation/queue/pause", methods=["POST"])
def pause_generation_queue():
    global generation_queue_paused
    with generation_queue_lock:
        generation_queue_paused = True
    return jsonify({"ok": True, "queue": _queue_snapshot()})


@generation_bp.route("/api/generation/queue/resume", methods=["POST"])
def resume_generation_queue():
    global generation_queue_paused
    with generation_queue_lock:
        generation_queue_paused = False
    _start_next_generation_if_idle()
    return jsonify({"ok": True, "queue": _queue_snapshot()})


@generation_bp.route("/api/projects/<project_id>/generate/cancel", methods=["POST"])
def cancel_generation(project_id):
    removed = False
    with generation_queue_lock:
        remaining = []
        for item in generation_queue:
            if item.get("project_id") == project_id:
                removed = True
                continue
            remaining.append(item)
        generation_queue[:] = remaining
    status = generation_status.get(project_id)
    if status and status.get("running"):
        status["cancel_requested"] = True
        status["message"] = "已请求取消，等待当前步骤结束"
        return jsonify({"ok": True, "cancel_requested": True, "queued_removed": removed})
    if status and status.get("queued"):
        status["queued"] = False
        status["running"] = False
        status["done"] = True
        status["error"] = "cancelled"
        status["message"] = "任务已从队列取消"
    return jsonify({"ok": True, "cancel_requested": False, "queued_removed": removed})


@generation_bp.route("/api/projects/<project_id>/quality-report", methods=["GET"])
def get_quality_report(project_id):
    variant = sanitize_text(request.args.get("variant", "")).strip().lower()
    if variant in {"prev", "previous"}:
        report_path = pm.get_previous_quality_report_path(project_id)
    else:
        report_path = _quality_report_path(project_id)
    if not os.path.isfile(report_path):
        return jsonify({"error": "Quality report not found"}), 404
    with open(report_path, "r", encoding="utf-8") as f:
        return jsonify(json.load(f))


@generation_bp.route("/api/projects/<project_id>/quality-score", methods=["GET"])
def get_quality_score(project_id):
    config = pm.get_project(project_id)
    if not config:
        return jsonify({"error": "Project not found"}), 404
    timeline_scenes = _build_scenes_from_timeline(config, project_id)
    scenes = timeline_scenes or [ensure_i2v_defaults(sanitize_obj(s)) for s in (config.get("scenes", []) or [])]
    preflight = run_preflight_checks(config, scenes)
    report_path = _quality_report_path(project_id)
    quality_report = {}
    if os.path.isfile(report_path):
        with open(report_path, "r", encoding="utf-8") as f:
            quality_report = json.load(f)
    score = _quality_score_from_checks(preflight, quality_report)
    suggestions = []
    for err in preflight.get("errors", []) or []:
        code = err.get("code", "")
        if code == "subtitle_overflow":
            suggestions.append("缩短脚本或使用自动裁剪字幕")
        elif code == "duration_abnormal":
            suggestions.append("统一分镜时长到 1-20s")
        elif code == "bgm_too_loud":
            suggestions.append("降低 BGM 音量到 0.15-0.30")
        elif code == "no_narration":
            suggestions.append("补充旁白文本或对白")
    if not suggestions and score.get("score", 0) >= 90:
        suggestions.append("当前质量稳定，可进入发布流程")
    return jsonify(
        {
            "ok": True,
            "quality_score": score,
            "preflight": preflight,
            "quality_report": quality_report if quality_report else None,
            "suggestions": list(dict.fromkeys(suggestions))[:8],
        }
    )


@generation_bp.route("/api/projects/<project_id>/quality-compare", methods=["GET"])
def get_quality_compare(project_id):
    if not pm.get_project(project_id):
        return jsonify({"error": "Project not found"}), 404
    current_path = _quality_report_path(project_id)
    previous_path = pm.get_previous_quality_report_path(project_id)
    if not os.path.isfile(current_path):
        return jsonify({"error": "Current quality report not found"}), 404
    if not os.path.isfile(previous_path):
        return jsonify({"error": "Previous quality report not found"}), 404

    with open(current_path, "r", encoding="utf-8") as f:
        current_report = json.load(f)
    with open(previous_path, "r", encoding="utf-8") as f:
        previous_report = json.load(f)

    def _score(report: dict) -> int:
        direct = report.get("score")
        if isinstance(direct, dict):
            val = direct.get("score")
            if isinstance(val, (int, float)):
                return int(max(0, min(100, round(val))))
        if isinstance(direct, (int, float)):
            return int(max(0, min(100, round(direct))))
        checks = report.get("checks", {}) or {}
        score = 100
        if checks.get("duration_ok") is False:
            score -= 10
        if checks.get("black_frame_ok") is False:
            score -= 8
        if checks.get("silence_ok") is False:
            score -= 8
        if checks.get("subtitle_coverage_ok") is False:
            score -= 6
        return int(max(0, min(100, score)))

    cur_score = _score(current_report)
    prev_score = _score(previous_report)
    cur_metrics = current_report.get("metrics", {}) or {}
    prev_metrics = previous_report.get("metrics", {}) or {}
    payload = {
        "ok": True,
        "current": {
            "passed": bool(current_report.get("passed", False)),
            "score": cur_score,
            "metrics": cur_metrics,
        },
        "previous": {
            "passed": bool(previous_report.get("passed", False)),
            "score": prev_score,
            "metrics": prev_metrics,
        },
        "delta": {
            "score": cur_score - prev_score,
            "duration_sec": float(cur_metrics.get("duration_sec", 0.0) or 0.0) - float(prev_metrics.get("duration_sec", 0.0) or 0.0),
            "black_frame_ratio": float(cur_metrics.get("black_frame_ratio", 0.0) or 0.0) - float(prev_metrics.get("black_frame_ratio", 0.0) or 0.0),
            "silence_ratio": float(cur_metrics.get("silence_ratio", 0.0) or 0.0) - float(prev_metrics.get("silence_ratio", 0.0) or 0.0),
            "subtitle_coverage_ratio": float(cur_metrics.get("subtitle_coverage_ratio", 0.0) or 0.0) - float(prev_metrics.get("subtitle_coverage_ratio", 0.0) or 0.0),
            "passed": int(bool(current_report.get("passed", False))) - int(bool(previous_report.get("passed", False))),
        },
    }
    return jsonify(payload)


@generation_bp.route("/api/projects/<project_id>/download", methods=["GET"])
def download_video(project_id):
    """Download generated video."""
    variant = sanitize_text(request.args.get("variant", "")).strip().lower()
    output_path = pm.get_previous_output_path(project_id) if variant in {"prev", "previous"} else pm.get_output_path(project_id)
    if os.path.isfile(output_path):
        name_suffix = "previous" if variant in {"prev", "previous"} else "latest"
        return send_file(output_path, mimetype="video/mp4", as_attachment=True,
                         download_name=f"video_{project_id}_{name_suffix}.mp4")
    return jsonify({"error": "Video not generated yet"}), 404

