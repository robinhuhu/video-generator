# -*- coding: utf-8 -*-
"""
Example script: generate a short video from prepared local images.

Environment variables:
- VG_BASE_URL (default: http://127.0.0.1:5000)
- VG_IMAGES_DIR (required)
- VG_CREATOR_USERNAME (default: @creator)
- VG_PROJECTS_DIR (default: ./projects)
"""
import os
import sys
import time

import requests

BASE = os.environ.get("VG_BASE_URL", "http://127.0.0.1:5000").strip()
IMAGES_DIR = os.environ.get("VG_IMAGES_DIR", "").strip()
CREATOR_USERNAME = os.environ.get("VG_CREATOR_USERNAME", "@creator").strip() or "@creator"
PROJECTS_DIR = os.environ.get("VG_PROJECTS_DIR", "./projects").strip() or "./projects"


def build_scenes():
    defs = [
        ("cover_image_zh.png", 10, "开场：这是一次一分钟的项目说明视频。"),
        ("scene_02.png", 12, "第二段：介绍核心流程与目标。"),
        ("scene_03.png", 12, "第三段：展示关键能力与配置方式。"),
        ("scene_04.png", 12, "第四段：说明质量检查与修复策略。"),
        ("scene_05.png", 10, "结尾：总结与下一步实践建议。"),
    ]
    scenes = []
    for img, dur, script in defs:
        img_path = os.path.join(IMAGES_DIR, img).replace("\\", "/")
        scenes.append(
            {
                "image": img_path,
                "script": script,
                "duration": dur,
                "ken_burns": "focus_follow",
                "transition": "dissolve",
                "transition_duration": 0.5,
                "visual_mode": "static",
                "fallback_image": img_path,
                "i2v_status": "idle",
                "i2v_prompt": "",
                "i2v_motion_preset": "slow_push",
                "i2v_candidates": [],
                "i2v_selected": "",
            }
        )
    return scenes


def main():
    if not IMAGES_DIR:
        raise SystemExit("Please set VG_IMAGES_DIR.")

    print("=" * 56)
    print("Short Video Generation Example")
    print("=" * 56)

    print("\n[1/5] Creating project...")
    r = requests.post(
        f"{BASE}/api/projects",
        json={
            "title": "一分钟项目演示",
            "bgm_volume": 0.10,
            "render_profile": "publish",
        },
        timeout=30,
    )
    if r.status_code != 200:
        print(f"FAIL create: {r.status_code} {r.text[:200]}")
        sys.exit(1)
    project_id = r.json()["id"]
    print(f"   OK: project {project_id}")

    print("\n[2/5] Applying style pack...")
    requests.post(
        f"{BASE}/api/projects/{project_id}/style-pack/apply",
        json={"pack_id": "news_report"},
        timeout=30,
    )

    print("\n[3/5] Setting scenes...")
    scenes = build_scenes()
    overlays = [{"type": "news_header", "brand": "AI Daily", "show_date": True}]
    r = requests.put(
        f"{BASE}/api/projects/{project_id}",
        json={"scenes": scenes, "overlays": overlays},
        timeout=30,
    )
    if r.status_code != 200:
        print(f"FAIL update: {r.status_code} {r.text[:200]}")
        sys.exit(1)
    print(f"   OK: {len(scenes)} scenes configured")

    print("\n[4/5] Starting generation...")
    r = requests.post(
        f"{BASE}/api/projects/{project_id}/generate",
        json={
            "render_profile": "publish",
            "video_title": "一分钟项目演示",
            "creator_username": CREATOR_USERNAME,
            "subtitle_mode": "karaoke",
        },
        timeout=30,
    )
    if r.status_code not in (200, 202):
        print(f"FAIL generate: {r.status_code} {r.text[:500]}")
        sys.exit(1)

    print("\n[5/5] Waiting for completion...")
    max_wait = 600
    start_time = time.time()
    while time.time() - start_time < max_wait:
        time.sleep(5)
        rs = requests.get(f"{BASE}/api/projects/{project_id}/status", timeout=20)
        if rs.status_code != 200:
            continue
        status = rs.json()
        pct = status.get("progress", 0)
        print(f"   {pct}% - {status.get('message', status.get('status', 'unknown'))}")
        state = status.get("status")
        if state == "done":
            output = os.path.join(PROJECTS_DIR, project_id, "output", "final.mp4")
            print(f"\nDONE! Output: {output}")
            return
        if state in ("error", "failed"):
            print(f"\nFAILED: {status.get('error', 'unknown')}")
            sys.exit(1)

    print("\nTIMEOUT after 10 minutes")


if __name__ == "__main__":
    main()
