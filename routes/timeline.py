from flask import Blueprint, request, jsonify, send_file
import os, json, threading
from routes.helpers import *
from services.vibevoice_asr import run_vibevoice_asr, segments_to_subtitle_items, reflow_subtitle_items

timeline_bp = Blueprint("timeline", __name__)


def _build_scene_windows(config: dict, project_id: str):
    timeline_scenes = _build_scenes_from_timeline(config, project_id)
    scene_list = timeline_scenes or [ensure_i2v_defaults(sanitize_obj(s)) for s in (config.get("scenes", []) or [])]
    windows = []
    cursor = 0.0
    for i, scene in enumerate(scene_list):
        dur = float(scene.get("duration", 5.0) or 5.0)
        start = cursor
        end = start + max(0.2, dur)
        windows.append((i, start, end))
        cursor = end
        if i < len(scene_list) - 1:
            cursor -= float(scene.get("transition_duration", 0.8) or 0.8)
    return windows


def _find_scene_index_by_time(windows, st: float, ed: float) -> int:
    best_idx = -1
    best_overlap = 0.0
    for idx, ws, we in windows:
        overlap = _scene_time_overlap(st, ed, ws, we)
        if overlap > best_overlap:
            best_overlap = overlap
            best_idx = idx
    return best_idx


def _resolve_asr_request_config(config: dict, data: dict):
    saved = sanitize_obj(config.get("asr_config", {}) or {})
    incoming = sanitize_obj(data or {})
    provider = sanitize_text(incoming.get("provider", saved.get("provider", "vibevoice"))).strip().lower() or "vibevoice"
    source_audio = sanitize_text(incoming.get("source_audio", saved.get("source_audio", "final"))).strip().lower() or "final"
    audio_path = sanitize_text(incoming.get("audio_path", saved.get("audio_path", "")))
    max_chars = int(incoming.get("max_chars_per_line", saved.get("max_chars_per_line", 24)) or 24)
    write_scene_scripts = bool(incoming.get("write_scene_scripts", saved.get("write_scene_scripts", False)))

    vv_saved = sanitize_obj(saved.get("vibevoice", {}) or {})
    vv_in = sanitize_obj(incoming.get("vibevoice", {}) or {})
    vibevoice = {
        "mode": sanitize_text(vv_in.get("mode", vv_saved.get("mode", "service"))).strip().lower() or "service",
        "service_url": sanitize_text(vv_in.get("service_url", vv_saved.get("service_url", ""))).strip(),
        "command": sanitize_text(vv_in.get("command", vv_saved.get("command", ""))).strip(),
        "hotwords": vv_in.get("hotwords", vv_saved.get("hotwords", [])) or [],
    }
    if not isinstance(vibevoice["hotwords"], list):
        vibevoice["hotwords"] = []
    vibevoice["hotwords"] = [sanitize_text(x) for x in vibevoice["hotwords"] if sanitize_text(x)]

    merged = {
        "provider": provider,
        "source_audio": source_audio,
        "audio_path": audio_path,
        "max_chars_per_line": max_chars,
        "write_scene_scripts": write_scene_scripts,
        "vibevoice": vibevoice,
    }
    return merged


def _suggest_hotwords_from_segments(segments: list, limit: int = 12) -> list:
    import re
    from collections import Counter

    c = Counter()
    for seg in segments or []:
        text = sanitize_text(seg.get("text", ""))
        if not text:
            continue
        # English technical words / acronyms.
        for w in re.findall(r"[A-Za-z][A-Za-z0-9_\-]{2,}", text):
            lw = w.lower()
            if lw in {"the", "and", "for", "with", "that", "this", "you", "your", "from", "into"}:
                continue
            c[w] += 1
        # Chinese terms (2-8 chars) as rough domain phrase candidates.
        for w in re.findall(r"[\u4e00-\u9fff]{2,8}", text):
            if w in {"我们", "你们", "这个", "那个", "可以", "然后", "就是", "因为"}:
                continue
            c[w] += 1
    items = [k for k, _ in c.most_common(max(1, int(limit or 12)))]
    return items[:limit]


def _suggest_max_chars(segments: list) -> int:
    lengths = []
    for seg in segments or []:
        text = sanitize_text(seg.get("text", ""))
        if not text:
            continue
        lengths.append(len(text))
    if not lengths:
        return 24
    avg_len = sum(lengths) / max(1, len(lengths))
    if avg_len <= 14:
        return 18
    if avg_len <= 22:
        return 22
    if avg_len <= 30:
        return 24
    return 28

@timeline_bp.route("/api/projects/<project_id>/timeline/sync-from-scenes", methods=["POST"])
def sync_timeline_from_scenes(project_id):
    if not pm.get_project(project_id):
        return jsonify({"error": "Project not found"}), 404
    _auto_snapshot(project_id, "timeline_sync_from_scenes")
    try:
        result = _sync_scenes_to_timeline(project_id)
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    return jsonify(
        {
            "ok": True,
            "result": result,
            "history": _history_summary(project_id),
            "operation": {
                "action": "timeline_synced_from_scenes",
                "scene_count": result.get("scene_count", 0),
                "video_clip_count": result.get("video_clip_count", 0),
            },
        }
    )


@timeline_bp.route("/api/projects/<project_id>/history", methods=["GET"])
def get_project_history(project_id):
    try:
        info = pm.list_snapshots(project_id)
    except ValueError:
        return jsonify({"error": "Project not found"}), 404
    return jsonify({"ok": True, "history": info})


@timeline_bp.route("/api/projects/<project_id>/history/snapshot", methods=["POST"])
def create_project_snapshot(project_id):
    if not pm.get_project(project_id):
        return jsonify({"error": "Project not found"}), 404
    data = sanitize_obj(request.get_json(silent=True) or {})
    label = sanitize_text(data.get("label", "manual"))
    try:
        snapshot = pm.create_snapshot(project_id, label=label)
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    return jsonify({"ok": True, "snapshot": snapshot, "history": _history_summary(project_id)}), 201


@timeline_bp.route("/api/projects/<project_id>/history/undo", methods=["POST"])
def undo_project_snapshot(project_id):
    if not pm.get_project(project_id):
        return jsonify({"error": "Project not found"}), 404
    try:
        updated = pm.undo_snapshot(project_id)
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    return jsonify({"ok": True, "project": updated, "history": _history_summary(project_id)})


@timeline_bp.route("/api/projects/<project_id>/history/redo", methods=["POST"])
def redo_project_snapshot(project_id):
    if not pm.get_project(project_id):
        return jsonify({"error": "Project not found"}), 404
    try:
        updated = pm.redo_snapshot(project_id)
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    return jsonify({"ok": True, "project": updated, "history": _history_summary(project_id)})


@timeline_bp.route("/api/projects/<project_id>/timeline/clips", methods=["POST"])
def create_timeline_clip(project_id):
    config = pm.get_project(project_id)
    if not config:
        return jsonify({"error": "Project not found"}), 404

    data = sanitize_obj(request.get_json(silent=True) or {})
    clip = data.get("clip", data.get("item", {}))
    if not isinstance(clip, dict) or not clip:
        return jsonify({"error": "clip payload is required"}), 400

    track_type = sanitize_text(data.get("track_type", "video"))
    track_id = sanitize_text(data.get("track_id", ""))
    timeline = config.get("timeline", {}) or {}
    _auto_snapshot(project_id, "timeline_clip_create")
    created = _append_timeline_item(timeline, track_type, clip, track_id=track_id)
    updated = pm.update_timeline(project_id, timeline)
    return jsonify(
        {
            "ok": True,
            "clip": created,
            "timeline": updated,
            "history": _history_summary(project_id),
            "operation": {
                "action": "clip_created",
                "track_type": track_type,
                "clip_id": created.get("id", ""),
                "source_scene_index": created.get("source_scene_index"),
                "changed_fields": sorted(list((created or {}).keys())),
            },
        }
    ), 201


@timeline_bp.route("/api/projects/<project_id>/timeline/clips/<clip_id>", methods=["PUT"])
def update_timeline_clip(project_id, clip_id):
    config = pm.get_project(project_id)
    if not config:
        return jsonify({"error": "Project not found"}), 404

    data = sanitize_obj(request.get_json(silent=True) or {})
    patch = data.get("clip", data.get("item", data))
    if not isinstance(patch, dict) or not patch:
        return jsonify({"error": "clip update payload is required"}), 400

    timeline = config.get("timeline", {}) or {}
    track_type, _, _, idx, item = _find_timeline_item(timeline, clip_id)
    if idx < 0 or not item:
        return jsonify({"error": "Clip not found"}), 404

    before = dict(item)
    _auto_snapshot(project_id, "timeline_clip_update")
    item.update(patch)
    updated = pm.update_timeline(project_id, timeline)
    return jsonify(
        {
            "ok": True,
            "clip": item,
            "timeline": updated,
            "history": _history_summary(project_id),
            "operation": {
                "action": "clip_updated",
                "track_type": track_type or "video",
                "clip_id": item.get("id", clip_id),
                "source_scene_index": item.get("source_scene_index"),
                "changed_fields": _changed_fields(before, item),
            },
        }
    )


@timeline_bp.route("/api/projects/<project_id>/timeline/clips/<clip_id>", methods=["DELETE"])
def delete_timeline_clip(project_id, clip_id):
    config = pm.get_project(project_id)
    if not config:
        return jsonify({"error": "Project not found"}), 404

    timeline = config.get("timeline", {}) or {}
    track_type, track, item_key, idx, item = _find_timeline_item(timeline, clip_id)
    if idx < 0 or track is None or item is None:
        return jsonify({"error": "Clip not found"}), 404

    deleted_clip = dict(item)
    _auto_snapshot(project_id, "timeline_clip_delete")
    track[item_key].pop(idx)
    updated = pm.update_timeline(project_id, timeline)
    return jsonify(
        {
            "ok": True,
            "timeline": updated,
            "history": _history_summary(project_id),
            "operation": {
                "action": "clip_deleted",
                "track_type": track_type or "video",
                "clip_id": deleted_clip.get("id", clip_id),
                "deleted_asset_id": deleted_clip.get("asset_id", ""),
                "source_scene_index": deleted_clip.get("source_scene_index"),
                "changed_fields": sorted(list(deleted_clip.keys())),
            },
        }
    )


@timeline_bp.route("/api/projects/<project_id>/timeline/subtitles/import-asr", methods=["POST"])
def import_asr_subtitles(project_id):
    config = pm.get_project(project_id)
    if not config:
        return jsonify({"error": "Project not found"}), 404

    data = sanitize_obj(request.get_json(silent=True) or {})
    merged = _resolve_asr_request_config(config, data)
    provider = sanitize_text(merged.get("provider", "vibevoice")).strip().lower()
    if provider != "vibevoice":
        return jsonify({"error": "Unsupported ASR provider"}), 400

    source_audio = sanitize_text(merged.get("source_audio", "final")).strip().lower()
    audio_path = sanitize_text(merged.get("audio_path", ""))
    if not audio_path:
        if source_audio == "final":
            audio_path = pm.get_output_path(project_id)
        else:
            audio_path = sanitize_text(config.get("bgm_path", ""))
    if not audio_path or not os.path.isfile(audio_path):
        return jsonify({"error": "Audio file not found", "audio_path": audio_path}), 400

    max_chars = int(merged.get("max_chars_per_line", 24) or 24)
    write_scene_scripts = bool(merged.get("write_scene_scripts", False))
    vibevoice_options = sanitize_obj(merged.get("vibevoice", {}) or {})

    try:
        asr_result = run_vibevoice_asr(audio_path, vibevoice_options)
    except Exception as e:
        return jsonify({"error": f"ASR failed: {str(e)}"}), 400

    segments = asr_result.get("segments", []) or []
    if not segments:
        return jsonify({"error": "ASR returned empty segments"}), 400
    subtitle_items = segments_to_subtitle_items(segments, max_chars=max_chars)

    timeline = config.get("timeline", {}) or {}
    subtitle_tracks = timeline.get("subtitle_tracks", []) or []
    if not subtitle_tracks:
        subtitle_tracks = [{"id": "s1", "kind": "asr", "items": []}]
        timeline["subtitle_tracks"] = subtitle_tracks
    track = subtitle_tracks[0]
    track["kind"] = "asr"
    track["items"] = subtitle_items

    updates = {"timeline": timeline, "asr_config": merged}
    scene_scripts_updated = 0
    if write_scene_scripts:
        windows = _build_scene_windows(config, project_id)
        scenes = [ensure_i2v_defaults(sanitize_obj(s)) for s in (config.get("scenes", []) or [])]
        scene_bucket = {}
        for item in subtitle_items:
            st = float(item.get("start", 0.0) or 0.0)
            ed = float(item.get("end", st + 0.2) or (st + 0.2))
            idx = _find_scene_index_by_time(windows, st, ed)
            if idx < 0:
                continue
            scene_bucket.setdefault(idx, []).append(sanitize_text(item.get("text", "")).strip())
        for idx, lines in scene_bucket.items():
            if 0 <= idx < len(scenes):
                text = "".join([x for x in lines if x])
                if text:
                    scenes[idx]["script"] = text
                    scene_scripts_updated += 1
        updates["scenes"] = scenes

    _auto_snapshot(project_id, "timeline_import_asr_subtitles")
    updated = pm.update_project(project_id, updates)
    return jsonify(
        {
            "ok": True,
            "provider": provider,
            "audio_path": audio_path,
            "segment_count": len(segments),
            "subtitle_item_count": len(subtitle_items),
            "scene_scripts_updated": scene_scripts_updated,
            "timeline": updated.get("timeline", {}),
            "history": _history_summary(project_id),
            "asr_config": merged,
        }
    )


@timeline_bp.route("/api/projects/<project_id>/timeline/subtitles/asr-health", methods=["POST"])
def asr_health_check(project_id):
    config = pm.get_project(project_id)
    if not config:
        return jsonify({"error": "Project not found"}), 404
    data = sanitize_obj(request.get_json(silent=True) or {})
    merged = _resolve_asr_request_config(config, data)
    vibevoice_options = sanitize_obj(merged.get("vibevoice", {}) or {})
    mode = sanitize_text(vibevoice_options.get("mode", "service")).strip().lower()
    if mode == "service":
        url = sanitize_text(vibevoice_options.get("service_url", "")).strip()
        if not url:
            return jsonify({"ok": False, "error": "service_url is empty"}), 400
        try:
            import requests
            resp = requests.get(url, timeout=5)
            return jsonify(
                {
                    "ok": resp.status_code < 500,
                    "mode": "service",
                    "service_url": url,
                    "status_code": resp.status_code,
                    "message": "reachable",
                }
            )
        except Exception as e:
            return jsonify({"ok": False, "mode": "service", "service_url": url, "error": str(e)}), 400
    cmd = sanitize_text(vibevoice_options.get("command", "")).strip()
    if not cmd:
        return jsonify({"ok": False, "error": "command is empty"}), 400
    return jsonify({"ok": True, "mode": "command", "message": "command configured"})


@timeline_bp.route("/api/projects/<project_id>/timeline/subtitles/asr-test", methods=["POST"])
def asr_test(project_id):
    config = pm.get_project(project_id)
    if not config:
        return jsonify({"error": "Project not found"}), 404
    data = sanitize_obj(request.get_json(silent=True) or {})
    merged = _resolve_asr_request_config(config, data)
    source_audio = sanitize_text(merged.get("source_audio", "final")).strip().lower()
    audio_path = sanitize_text(merged.get("audio_path", ""))
    if not audio_path:
        audio_path = pm.get_output_path(project_id) if source_audio == "final" else sanitize_text(config.get("bgm_path", ""))
    if not audio_path or not os.path.isfile(audio_path):
        return jsonify({"error": "Audio file not found", "audio_path": audio_path}), 400
    vibevoice_options = sanitize_obj(merged.get("vibevoice", {}) or {})
    max_segments = max(1, min(8, int(data.get("max_segments", 3) or 3)))
    try:
        asr_result = run_vibevoice_asr(audio_path, vibevoice_options)
    except Exception as e:
        return jsonify({"error": f"ASR failed: {str(e)}"}), 400
    segments = asr_result.get("segments", []) or []
    preview = segments[:max_segments]
    items = segments_to_subtitle_items(preview, max_chars=int(merged.get("max_chars_per_line", 24) or 24))
    suggestions = {
        "suggested_hotwords": _suggest_hotwords_from_segments(preview, limit=12),
        "suggested_max_chars_per_line": _suggest_max_chars(preview),
    }
    return jsonify(
        {
            "ok": True,
            "audio_path": audio_path,
            "segment_count": len(segments),
            "preview_segments": preview,
            "preview_subtitle_items": items,
            "suggestions": suggestions,
            "asr_config": merged,
        }
    )


def _current_subtitle_track(timeline: dict):
    subtitle_tracks = timeline.get("subtitle_tracks", []) or []
    if not subtitle_tracks:
        subtitle_tracks = [{"id": "s1", "kind": "asr", "items": []}]
        timeline["subtitle_tracks"] = subtitle_tracks
    return subtitle_tracks[0]


@timeline_bp.route("/api/projects/<project_id>/timeline/subtitles", methods=["GET"])
def get_timeline_subtitles(project_id):
    config = pm.get_project(project_id)
    if not config:
        return jsonify({"error": "Project not found"}), 404
    timeline = config.get("timeline", {}) or {}
    track = _current_subtitle_track(timeline)
    items = track.get("items", []) or []
    items = sorted(items, key=lambda x: float(x.get("start", 0.0) or 0.0))
    return jsonify(
        {
            "ok": True,
            "track_id": sanitize_text(track.get("id", "s1")) or "s1",
            "kind": sanitize_text(track.get("kind", "asr")) or "asr",
            "count": len(items),
            "items": items,
        }
    )


@timeline_bp.route("/api/projects/<project_id>/timeline/subtitles", methods=["PUT"])
def update_timeline_subtitles(project_id):
    config = pm.get_project(project_id)
    if not config:
        return jsonify({"error": "Project not found"}), 404
    data = sanitize_obj(request.get_json(silent=True) or {})
    raw_items = data.get("items", [])
    if not isinstance(raw_items, list):
        return jsonify({"error": "items must be an array"}), 400

    cleaned = []
    for item in raw_items:
        if not isinstance(item, dict):
            continue
        text = sanitize_text(item.get("text", item.get("content", ""))).strip()
        if not text:
            continue
        st = float(item.get("start", 0.0) or 0.0)
        ed = float(item.get("end", st + float(item.get("duration", 1.5) or 1.5)) or (st + 1.5))
        if ed <= st:
            ed = st + 0.12
        cleaned.append(
            {
                "start": round(max(0.0, st), 3),
                "end": round(max(0.0, ed), 3),
                "text": text,
                "speaker": sanitize_text(item.get("speaker", "")),
                "source": sanitize_text(item.get("source", "manual_edit")) or "manual_edit",
            }
        )

    cleaned.sort(key=lambda x: float(x.get("start", 0.0) or 0.0))
    for i in range(len(cleaned) - 1):
        cur = cleaned[i]
        nxt = cleaned[i + 1]
        if float(cur["end"]) > float(nxt["start"]):
            cur["end"] = round(max(float(cur["start"]) + 0.06, float(nxt["start"]) - 0.03), 3)

    timeline = config.get("timeline", {}) or {}
    track = _current_subtitle_track(timeline)
    track["kind"] = sanitize_text(data.get("kind", track.get("kind", "manual"))) or "manual"
    track["items"] = cleaned

    _auto_snapshot(project_id, "timeline_subtitles_update")
    updated = pm.update_project(project_id, {"timeline": timeline})
    return jsonify(
        {
            "ok": True,
            "count": len(cleaned),
            "timeline": updated.get("timeline", {}),
            "history": _history_summary(project_id),
        }
    )


@timeline_bp.route("/api/projects/<project_id>/timeline/subtitles/reflow", methods=["POST"])
def reflow_timeline_subtitles(project_id):
    config = pm.get_project(project_id)
    if not config:
        return jsonify({"error": "Project not found"}), 404
    data = sanitize_obj(request.get_json(silent=True) or {})
    items = data.get("items", [])
    if not isinstance(items, list):
        return jsonify({"error": "items must be an array"}), 400
    max_chars = max(8, min(48, int(data.get("max_chars_per_line", 24) or 24)))
    min_dur_ms = max(80, min(2000, int(data.get("min_dur_ms", 120) or 120)))
    out = reflow_subtitle_items(items, max_chars=max_chars, min_dur_ms=min_dur_ms)
    return jsonify({"ok": True, "count": len(out), "items": out})


def _subtitle_qc(items: list, *, min_dur_ms: int = 120, max_chars_per_line: int = 24):
    max_chars_per_line = max(8, min(80, int(max_chars_per_line or 24)))
    min_dur_sec = max(0.08, min(2.0, float(min_dur_ms or 120) / 1000.0))
    fixed = []
    issues = []

    for idx, item in enumerate(items or []):
        if not isinstance(item, dict):
            issues.append({"index": idx, "code": "invalid_item", "level": "error", "message": "字幕项格式无效"})
            continue
        text = sanitize_text(item.get("text", "")).strip()
        if not text:
            issues.append({"index": idx, "code": "empty_text", "level": "error", "message": "字幕文本为空"})
            continue
        st = float(item.get("start", 0.0) or 0.0)
        ed = float(item.get("end", st + 1.5) or (st + 1.5))
        if ed <= st:
            ed = st + min_dur_sec
            issues.append({"index": idx, "code": "invalid_time", "level": "error", "message": "结束时间小于起始时间，已自动修复"})
        dur = ed - st
        if dur < min_dur_sec:
            ed = st + min_dur_sec
            issues.append({"index": idx, "code": "too_short", "level": "warning", "message": f"时长过短(<{int(min_dur_sec*1000)}ms)，已拉长"})
        if len(text) > max_chars_per_line * 2:
            issues.append({"index": idx, "code": "too_long_text", "level": "warning", "message": "字幕文本偏长，建议重排断句"})
        fixed.append(
            {
                "start": round(max(0.0, st), 3),
                "end": round(max(0.0, ed), 3),
                "text": text,
                "speaker": sanitize_text(item.get("speaker", "")),
                "source": sanitize_text(item.get("source", "qc")) or "qc",
            }
        )

    fixed.sort(key=lambda x: float(x.get("start", 0.0)))
    for i in range(len(fixed) - 1):
        cur = fixed[i]
        nxt = fixed[i + 1]
        if float(cur["end"]) > float(nxt["start"]):
            cur["end"] = round(max(float(cur["start"]) + min_dur_sec, float(nxt["start"]) - 0.03), 3)
            if float(cur["end"]) > float(nxt["start"]):
                nxt["start"] = round(float(cur["end"]) + 0.03, 3)
                if float(nxt["end"]) <= float(nxt["start"]):
                    nxt["end"] = round(float(nxt["start"]) + min_dur_sec, 3)
            issues.append({"index": i, "code": "overlap", "level": "warning", "message": "检测到重叠，已自动修复"})

    summary = {
        "total_items": len(fixed),
        "issue_count": len(issues),
        "error_count": sum(1 for x in issues if x.get("level") == "error"),
        "warning_count": sum(1 for x in issues if x.get("level") == "warning"),
        "min_dur_ms": int(min_dur_sec * 1000),
        "max_chars_per_line": max_chars_per_line,
    }
    return {"items": fixed, "issues": issues, "summary": summary}


@timeline_bp.route("/api/projects/<project_id>/timeline/subtitles/qc/preview", methods=["POST"])
def subtitle_qc_preview(project_id):
    config = pm.get_project(project_id)
    if not config:
        return jsonify({"error": "Project not found"}), 404
    data = sanitize_obj(request.get_json(silent=True) or {})
    items = data.get("items")
    if not isinstance(items, list):
        timeline = config.get("timeline", {}) or {}
        track = _current_subtitle_track(timeline)
        items = track.get("items", []) or []
    report = _subtitle_qc(
        items,
        min_dur_ms=int(data.get("min_dur_ms", 120) or 120),
        max_chars_per_line=int(data.get("max_chars_per_line", 24) or 24),
    )
    return jsonify({"ok": True, "report": report})


@timeline_bp.route("/api/projects/<project_id>/timeline/subtitles/qc/apply", methods=["POST"])
def subtitle_qc_apply(project_id):
    config = pm.get_project(project_id)
    if not config:
        return jsonify({"error": "Project not found"}), 404
    data = sanitize_obj(request.get_json(silent=True) or {})
    items = data.get("items")
    if not isinstance(items, list):
        timeline = config.get("timeline", {}) or {}
        track = _current_subtitle_track(timeline)
        items = track.get("items", []) or []
    report = _subtitle_qc(
        items,
        min_dur_ms=int(data.get("min_dur_ms", 120) or 120),
        max_chars_per_line=int(data.get("max_chars_per_line", 24) or 24),
    )
    apply_to_timeline = bool(data.get("apply_to_timeline", False))
    if apply_to_timeline:
        timeline = config.get("timeline", {}) or {}
        track = _current_subtitle_track(timeline)
        track["items"] = report.get("items", []) or []
        track["kind"] = "manual"
        _auto_snapshot(project_id, "timeline_subtitles_qc_apply")
        updated = pm.update_project(project_id, {"timeline": timeline})
        return jsonify({"ok": True, "report": report, "timeline": updated.get("timeline", {}), "history": _history_summary(project_id)})
    return jsonify({"ok": True, "report": report})
