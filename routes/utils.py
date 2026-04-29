from flask import Blueprint, request, jsonify, send_file
import os, json, threading, uuid
from datetime import datetime
from routes.helpers import *
import shutil

utils_bp = Blueprint("utils", __name__)

# ===================== 鍥剧墖鏂囦欢鏈嶅姟 =====================

@utils_bp.route("/api/image-file", methods=["GET"])
def serve_image():
    """鎻愪緵鍥剧墖鏂囦欢"""
    path = request.args.get("path", "")
    if os.path.isfile(path):
        return send_file(path)
    return jsonify({"error": "File not found"}), 404


@utils_bp.route("/api/video-file", methods=["GET"])
def serve_video_file():
    path = request.args.get("path", "")
    if os.path.isfile(path):
        return send_file(path, mimetype="video/mp4")
    return jsonify({"error": "File not found"}), 404


@utils_bp.route("/api/file", methods=["GET"])
def serve_file():
    path = sanitize_text(request.args.get("path", ""))
    if not path or not os.path.isfile(path):
        return jsonify({"error": "File not found"}), 404
    return send_file(path, as_attachment=True, download_name=os.path.basename(path))


# ===================== 鎵归噺瀵煎叆 API =====================

@utils_bp.route("/api/projects/<project_id>/batch-import", methods=["POST"])
def batch_import(project_id):
    config = pm.get_project(project_id)
    if not config:
        return jsonify({"error": "Project not found"}), 404

    data = request.get_json() or {}
    storyboard_text = sanitize_text(data.get("storyboard", ""))
    image_dirs = data.get("image_dirs", [])

    if not storyboard_text.strip():
        return jsonify({"error": "Please provide storyboard content"}), 400

    try:
        parsed_scenes = _parse_storyboard(storyboard_text)
        if not parsed_scenes:
            return jsonify({"error": "鏃犳硶瑙ｆ瀽鍒嗛暅鍐呭"}), 400

        available_images = _scan_image_dirs(image_dirs)
        images_dir = os.path.join(pm.projects_dir, project_id, "images")
        os.makedirs(images_dir, exist_ok=True)

        result_scenes = []
        uploaded_images = []
        issues = []
        kb_cycle = ["zoom_in_center", "zoom_out_center", "pan_left_to_right", "pan_right_to_left", "pan_up_to_down"]
        tr_cycle = ["fade", "slideup", "circleopen", "dissolve", "radial", "smoothup", "wipeup"]

        for i, ps in enumerate(parsed_scenes):
            scene = {
                "image": "",
                "script": ps["script"],
                "duration": ps["duration"],
                "ken_burns": ps.get("ken_burns") or ("zoom_in_center" if ps["is_text_card"] else kb_cycle[i % len(kb_cycle)]),
                "transition": ps.get("transition") or tr_cycle[i % len(tr_cycle)],
                "transition_duration": ps.get("transition_duration") if ps.get("transition_duration") is not None else 0.8,
                "visual_mode": ps.get("visual_mode", "static"),
                "fallback_image": "",
                "i2v_status": "idle",
                "i2v_prompt": ps.get("i2v_prompt", ""),
                "i2v_motion_preset": ps.get("i2v_motion_preset", "slow_push"),
                "i2v_candidates": [],
                "i2v_selected": "",
            }

            if ps["is_text_card"]:
                card_path = os.path.join(images_dir, f"text_card_{i + 1:03d}.png")
                generate_text_card(text=ps["display_text"], output_path=card_path, subtitle=ps.get("subtitle", ""))
                scene["image"] = card_path
            else:
                matched = _match_image(ps["image_ref"], available_images)
                if matched:
                    dest = os.path.join(images_dir, os.path.basename(matched))
                    if not os.path.isfile(dest):
                        shutil.copy2(matched, dest)
                    scene["image"] = dest
                else:
                    card_path = os.path.join(images_dir, f"placeholder_{i + 1:03d}.png")
                    generate_text_card(text=ps["image_ref"], output_path=card_path)
                    scene["image"] = card_path
                    suggestions = _suggest_image_candidates(ps.get("image_ref", ""), available_images, limit=5)
                    issues.append(
                        {
                            "level": "warning",
                            "code": "image_unmatched",
                            "scene_index": i,
                            "message": f"第 {i + 1} 个分镜未匹配到图片，已使用占位卡片",
                            "image_ref": ps.get("image_ref", ""),
                            "suggestions": {
                                "image_candidates": suggestions,
                            },
                        }
                    )

            if not sanitize_text(scene.get("script", "")).strip():
                script_tpl = _default_script_for_scene(i, ps.get("image_ref", ""))
                issues.append(
                    {
                        "level": "warning",
                        "code": "empty_script",
                        "scene_index": i,
                        "message": f"第 {i + 1} 个分镜解说为空",
                        "suggestions": {
                            "default_script": script_tpl,
                        },
                    }
                )

            result_scenes.append(scene)
            if scene["image"]:
                scene["fallback_image"] = scene["image"]
                uploaded_images.append({"path": scene["image"], "name": os.path.basename(scene["image"])})

        _auto_snapshot(project_id, "batch_import")
        persisted_issues = []
        created_at = datetime.now().isoformat()
        for idx, issue in enumerate(issues):
            entry = dict(issue or {})
            entry.setdefault("id", f"imp_{uuid.uuid4().hex[:10]}")
            entry.setdefault("resolved", False)
            entry.setdefault("created_at", created_at)
            entry.setdefault("resolved_at", "")
            entry.setdefault("resolved_note", "")
            entry.setdefault("order", idx)
            persisted_issues.append(entry)

        pm.update_project(project_id, {"scenes": result_scenes, "import_issues": persisted_issues})
        sync_result = _sync_scenes_to_timeline(project_id)
        return jsonify(
            {
                "scenes": result_scenes,
                "images": uploaded_images,
                "count": len(result_scenes),
                "issues": persisted_issues,
                "issues_count": len(persisted_issues),
                "import_issues": persisted_issues,
                "timeline_sync": sync_result,
                "history": _history_summary(project_id),
                "operation": {
                    "action": "batch_imported",
                    "scene_count": len(result_scenes),
                    "issues_count": len(persisted_issues),
                    "video_clip_count": sync_result.get("video_clip_count", 0),
                },
            }
        )

    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({"error": f"瀵煎叆澶辫触: {str(e)}"}), 500


@utils_bp.route("/api/projects/<project_id>/import-issues", methods=["GET"])
def list_import_issues(project_id):
    config = pm.get_project(project_id)
    if not config:
        return jsonify({"error": "Project not found"}), 404

    issues = config.get("import_issues", []) or []
    include_resolved = str(request.args.get("include_resolved", "1")).strip().lower() in {"1", "true", "yes"}
    if not include_resolved:
        issues = [x for x in issues if not bool(x.get("resolved"))]
    code_filter = sanitize_text(request.args.get("code", "")).strip().lower()
    level_filter = sanitize_text(request.args.get("level", "")).strip().lower()
    scene_filter_raw = sanitize_text(request.args.get("scene_index", "")).strip()
    if code_filter:
        issues = [x for x in issues if sanitize_text(x.get("code", "")).strip().lower() == code_filter]
    if level_filter:
        issues = [x for x in issues if sanitize_text(x.get("level", "")).strip().lower() == level_filter]
    if scene_filter_raw:
        try:
            scene_filter = int(scene_filter_raw)
            issues = [x for x in issues if int(x.get("scene_index", -9999)) == scene_filter]
        except (TypeError, ValueError):
            issues = []

    unresolved_count = sum(1 for x in (config.get("import_issues", []) or []) if not bool(x.get("resolved")))
    return jsonify(
        {
            "ok": True,
            "issues": issues,
            "count": len(issues),
            "unresolved_count": unresolved_count,
        }
    )


@utils_bp.route("/api/projects/<project_id>/import-issues/resolve", methods=["POST"])
def resolve_import_issues(project_id):
    config = pm.get_project(project_id)
    if not config:
        return jsonify({"error": "Project not found"}), 404

    data = sanitize_obj(request.get_json(silent=True) or {})
    raw_ids = data.get("issue_ids", [])
    issue_ids = set()
    if isinstance(raw_ids, list):
        for x in raw_ids:
            if isinstance(x, str) and x.strip():
                issue_ids.add(x.strip())
    issue_id = sanitize_text(data.get("issue_id", ""))
    if issue_id:
        issue_ids.add(issue_id)

    resolve_all = bool(data.get("resolve_all", False))
    scene_index = data.get("scene_index", None)
    note = sanitize_text(data.get("note", ""))

    if not resolve_all and not issue_ids and not isinstance(scene_index, int):
        return jsonify({"error": "Please provide issue_id(s), scene_index, or resolve_all=true"}), 400

    issues = config.get("import_issues", []) or []
    now = datetime.now().isoformat()
    resolved_count = 0
    updated_issues = []
    for issue in issues:
        cur = dict(issue or {})
        match = False
        if resolve_all:
            match = True
        elif issue_ids and cur.get("id", "") in issue_ids:
            match = True
        elif isinstance(scene_index, int) and cur.get("scene_index", None) == scene_index:
            match = True
        if match and not bool(cur.get("resolved")):
            cur["resolved"] = True
            cur["resolved_at"] = now
            if note:
                cur["resolved_note"] = note
            resolved_count += 1
        updated_issues.append(cur)

    if resolved_count <= 0:
        return jsonify({"ok": True, "resolved_count": 0, "issues": updated_issues, "history": _history_summary(project_id)})

    _auto_snapshot(project_id, "import_issues_resolve")
    pm.update_project(project_id, {"import_issues": updated_issues})
    unresolved_count = sum(1 for x in updated_issues if not bool(x.get("resolved")))
    return jsonify(
        {
            "ok": True,
            "resolved_count": resolved_count,
            "unresolved_count": unresolved_count,
            "issues": updated_issues,
            "history": _history_summary(project_id),
            "operation": {
                "action": "import_issues_resolved",
                "resolved_count": resolved_count,
                "unresolved_count": unresolved_count,
            },
        }
    )


@utils_bp.route("/api/projects/<project_id>/import-issues/reopen", methods=["POST"])
def reopen_import_issues(project_id):
    config = pm.get_project(project_id)
    if not config:
        return jsonify({"error": "Project not found"}), 404

    data = sanitize_obj(request.get_json(silent=True) or {})
    raw_ids = data.get("issue_ids", [])
    issue_ids = set()
    if isinstance(raw_ids, list):
        for x in raw_ids:
            if isinstance(x, str) and x.strip():
                issue_ids.add(x.strip())
    issue_id = sanitize_text(data.get("issue_id", ""))
    if issue_id:
        issue_ids.add(issue_id)
    if not issue_ids:
        return jsonify({"error": "Please provide issue_id(s)"}), 400

    issues = config.get("import_issues", []) or []
    reopened_count = 0
    updated_issues = []
    for issue in issues:
        cur = dict(issue or {})
        if cur.get("id", "") in issue_ids and bool(cur.get("resolved")):
            cur["resolved"] = False
            cur["resolved_at"] = ""
            cur["resolved_note"] = ""
            reopened_count += 1
        updated_issues.append(cur)

    if reopened_count <= 0:
        return jsonify({"ok": True, "reopened_count": 0, "issues": updated_issues, "history": _history_summary(project_id)})

    _auto_snapshot(project_id, "import_issues_reopen")
    pm.update_project(project_id, {"import_issues": updated_issues})
    unresolved_count = sum(1 for x in updated_issues if not bool(x.get("resolved")))
    return jsonify(
        {
            "ok": True,
            "reopened_count": reopened_count,
            "unresolved_count": unresolved_count,
            "issues": updated_issues,
            "history": _history_summary(project_id),
            "operation": {
                "action": "import_issues_reopened",
                "reopened_count": reopened_count,
                "unresolved_count": unresolved_count,
            },
        }
    )


@utils_bp.route("/api/projects/<project_id>/import-issues/apply", methods=["POST"])
def apply_import_issue_suggestion(project_id):
    config = pm.get_project(project_id)
    if not config:
        return jsonify({"error": "Project not found"}), 404

    data = sanitize_obj(request.get_json(silent=True) or {})
    issue_id = sanitize_text(data.get("issue_id", ""))
    action = sanitize_text(data.get("action", "")).strip().lower()
    if not issue_id or not action:
        return jsonify({"error": "issue_id and action are required"}), 400

    issues = config.get("import_issues", []) or []
    target_issue = None
    for issue in issues:
        if sanitize_text(issue.get("id", "")) == issue_id:
            target_issue = issue
            break
    if not target_issue:
        return jsonify({"error": "Issue not found"}), 404

    scene_index = target_issue.get("scene_index", None)
    scenes = [ensure_i2v_defaults(sanitize_obj(x)) for x in (config.get("scenes", []) or [])]
    if not isinstance(scene_index, int) or scene_index < 0 or scene_index >= len(scenes):
        return jsonify({"error": "Issue has invalid scene_index"}), 400

    updated_scene = dict(scenes[scene_index])
    note = ""

    if action == "fill_script_template":
        suggestion = (target_issue.get("suggestions", {}) or {}).get("default_script", "")
        suggestion = sanitize_text(suggestion or "") or _default_script_for_scene(scene_index, target_issue.get("image_ref", ""))
        updated_scene["script"] = suggestion
        note = "已填充默认脚本模板"
    elif action == "apply_image_candidate":
        candidate_path = sanitize_text(data.get("candidate_path", ""))
        if not candidate_path:
            candidates = (target_issue.get("suggestions", {}) or {}).get("image_candidates", []) or []
            candidate_path = sanitize_text((candidates[0] or {}).get("path", "")) if candidates else ""
        if not candidate_path or not os.path.isfile(candidate_path):
            return jsonify({"error": "candidate_path is invalid or file does not exist"}), 400
        images_dir = os.path.join(pm.projects_dir, project_id, "images")
        os.makedirs(images_dir, exist_ok=True)
        dest = os.path.join(images_dir, os.path.basename(candidate_path))
        if os.path.abspath(candidate_path) != os.path.abspath(dest):
            shutil.copy2(candidate_path, dest)
        updated_scene["image"] = dest
        updated_scene["fallback_image"] = dest
        note = "已应用相似图片候选"
    else:
        return jsonify({"error": "Unsupported action"}), 400

    scenes[scene_index] = updated_scene
    now = datetime.now().isoformat()
    updated_issues = []
    for issue in issues:
        cur = dict(issue or {})
        if sanitize_text(cur.get("id", "")) == issue_id:
            cur["resolved"] = True
            cur["resolved_at"] = now
            cur["resolved_note"] = note
        updated_issues.append(cur)

    _auto_snapshot(project_id, "import_issue_apply")
    pm.update_project(project_id, {"scenes": scenes, "import_issues": updated_issues})
    sync_result = _sync_scenes_to_timeline(project_id)
    return jsonify(
        {
            "ok": True,
            "scene_index": scene_index,
            "scene": scenes[scene_index],
            "issues": updated_issues,
            "timeline_sync": sync_result,
            "history": _history_summary(project_id),
            "operation": {
                "action": "import_issue_suggestion_applied",
                "issue_id": issue_id,
                "apply_action": action,
                "source_scene_index": scene_index,
            },
        }
    )


@utils_bp.route("/api/projects/<project_id>/preflight/check", methods=["GET"])
def preflight_check(project_id):
    config = pm.get_project(project_id)
    if not config:
        return jsonify({"error": "Project not found"}), 404
    timeline_scenes = _build_scenes_from_timeline(config, project_id)
    scenes = timeline_scenes or [ensure_i2v_defaults(sanitize_obj(s)) for s in (config.get("scenes", []) or [])]
    gate = run_preflight_checks(config, scenes)
    return jsonify({"ok": gate.get("ok", False), "preflight": gate})


@utils_bp.route("/api/projects/<project_id>/preflight/fix", methods=["POST"])
def preflight_fix(project_id):
    config = pm.get_project(project_id)
    if not config:
        return jsonify({"error": "Project not found"}), 404

    data = sanitize_obj(request.get_json(silent=True) or {})
    action = sanitize_text(data.get("action", "")).strip().lower()
    if not action:
        return jsonify({"error": "action is required"}), 400

    scenes = [ensure_i2v_defaults(sanitize_obj(x)) for x in (config.get("scenes", []) or [])]
    subtitle_limit = int(config.get("subtitle_char_limit", 56) or 56)
    changed = False

    if action == "trim_subtitle":
        for scene in scenes:
            script = sanitize_text(scene.get("script", ""))
            if len(script) > subtitle_limit:
                cut = max(1, subtitle_limit - 1)
                scene["script"] = script[:cut].rstrip() + "…"
                changed = True
            dialogues = scene.get("dialogues", []) or []
            if isinstance(dialogues, list):
                for d in dialogues:
                    if not isinstance(d, dict):
                        continue
                    d_text = sanitize_text(d.get("text", ""))
                    if len(d_text) > subtitle_limit:
                        cut = max(1, subtitle_limit - 1)
                        d["text"] = d_text[:cut].rstrip() + "…"
                        changed = True
    elif action == "normalize_duration":
        for scene in scenes:
            duration = float(scene.get("duration", 5.0) or 5.0)
            clamped = max(1.0, min(20.0, duration))
            if abs(clamped - duration) > 1e-6:
                scene["duration"] = round(clamped, 2)
                changed = True
    elif action == "fill_narration_stub":
        for idx, scene in enumerate(scenes):
            script = sanitize_text(scene.get("script", ""))
            dialogues = scene.get("dialogues", []) or []
            has_dialogue = any(sanitize_text((d or {}).get("text", "")).strip() for d in dialogues if isinstance(d, dict))
            if not script.strip() and not has_dialogue:
                scene["script"] = _default_script_for_scene(idx, os.path.basename(scene.get("image", "")))
                changed = True
    elif action == "lower_bgm":
        bgm_volume = float(config.get("bgm_volume", 0.15) or 0.15)
        if bgm_volume > 0.35:
            config["bgm_volume"] = 0.15
            changed = True
    else:
        return jsonify({"error": "Unsupported action"}), 400

    if not changed:
        gate = run_preflight_checks(config, scenes)
        return jsonify({"ok": True, "changed": False, "preflight": gate, "history": _history_summary(project_id)})

    _auto_snapshot(project_id, f"preflight_fix_{action}")
    updates = {"scenes": scenes}
    if action == "lower_bgm":
        updates["bgm_volume"] = config.get("bgm_volume", 0.15)
    pm.update_project(project_id, updates)
    sync_result = _sync_scenes_to_timeline(project_id)
    latest = pm.get_project(project_id) or {}
    gate = run_preflight_checks(latest, latest.get("scenes", []) or [])
    return jsonify(
        {
            "ok": True,
            "changed": True,
            "preflight": gate,
            "timeline_sync": sync_result,
            "history": _history_summary(project_id),
            "operation": {"action": "preflight_fix_applied", "fix_action": action},
        }
    )



