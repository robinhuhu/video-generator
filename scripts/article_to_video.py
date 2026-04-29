# -*- coding: utf-8 -*-
"""
1-Minute Condensed Video Generation Script (News Report Style + Avatar Sticker)
"""
import requests
import json
import time
import os
import sys

BASE = "http://127.0.0.1:5000"
IMAGES_DIR = r"F:\Obsidian\robin\wechat\imgs"

def build_scenes():
    """Build 1-minute condensed scenes."""
    defs = [
        ("cover_image_zh.png", 10, "很多人天天发保姆级提示词，效果却不好。其实真正的AI高手，根本不纠结怎么遣词造句。"),
        ("klarna_crash_zh.png", 14, "某公司上AI客服，一月处理百万对话，但很快撤了。因为遇到纠纷它只会退款关单，这就是意图缺失。"),
        ("stack_pyramid_zh.png", 12, "AI工程师的技术栈是个三层蛋糕。最上面是提示词，中间是上下文，最底下是意图和规矩。高手重点全在后两层。"),
        ("workflow_steps_zh.png", 14, "干活有三板斧。第一、调研和写代码分开。第二、定死验收合同，测试全绿才收手。第三、把不能违背的规矩刻在它脑门上。"),
        ("context_funnel_zh.png", 10, "一句话，喂精准的料，画好边界定好优先级，拿硬指标验收，这才是真正值钱的AI核心思维。"),
    ]

    # kb_cycle and tr_cycle for focus follow style
    kb_cycle = ["focus_follow", "focus_follow", "focus_follow", "focus_follow", "focus_follow"]
    tr_cycle = ["dissolve", "dissolve", "dissolve", "dissolve", "dissolve"]

    scenes = []
    for i, (img, dur, script) in enumerate(defs):
        img_path = os.path.join(IMAGES_DIR, img).replace("\\", "/")
        scenes.append({
            "image": img_path,
            "script": script,
            "duration": dur,
            "ken_burns": kb_cycle[i % len(kb_cycle)],
            "transition": tr_cycle[i % len(tr_cycle)],
            "transition_duration": 0.5,
            "visual_mode": "static",
            "fallback_image": img_path,
            "i2v_status": "idle",
            "i2v_prompt": "",
            "i2v_motion_preset": "slow_push",
            "i2v_candidates": [],
            "i2v_selected": "",
        })
    return scenes


def main():
    print("=" * 60)
    print("1-Minute Condensed Video Generation")
    print("=" * 60)

    # 1. Create project
    print("\n[1/5] Creating project...")
    r = requests.post(f"{BASE}/api/projects", json={
        "title": "成为世界级AI工程师",
        "bgm_volume": 0.10,
        "render_profile": "publish",
        # Default subtitle_char_limit will be used (56) so it wraps correctly
    })
    if r.status_code != 200:
        print(f"FAIL create: {r.status_code} {r.text[:200]}")
        sys.exit(1)
    project_id = r.json()["id"]
    print(f"   OK: project {project_id}")

    # 2. Apply style pack (news_report adds focus_follow defaults and news_header overlay)
    print("\n[2/5] Applying news_report style pack...")
    r = requests.post(f"{BASE}/api/projects/{project_id}/style-pack/apply", json={
        "pack_id": "news_report",
    })
    print(f"   Style pack applied: {r.status_code}")

    # 3. Set scenes directly and inject sticker overlay
    print("\n[3/5] Setting compressed scenes & sticker overlay...")
    scenes = build_scenes()
    
    # We want both the news_header from the style pack and our custom sticker
    overlays = [
        {
            "type": "news_header",
            "brand": "AI Daily",
            "show_date": True
        },
        {
            "type": "sticker",
            "path": os.path.join(IMAGES_DIR, "stack_pyramid_zh.png").replace("\\", "/"),
            "position": "bottom_right",
            "size_pct": 20,
            "opacity": 0.95
        }
    ]

    r = requests.put(f"{BASE}/api/projects/{project_id}", json={
        "scenes": scenes,
        "overlays": overlays,
    })
    if r.status_code != 200:
        print(f"FAIL update: {r.status_code} {r.text[:200]}")
        sys.exit(1)
    print(f"   OK: {len(scenes)} scenes and {len(overlays)} overlays configured")

    # 4. Start video generation
    print("\n[4/5] Starting video generation (this takes ~2 mins)...")
    r = requests.post(f"{BASE}/api/projects/{project_id}/generate", json={
        "render_profile": "publish",
        "video_title": "为什么跟AI说话总像对牛弹琴？",
        "creator_username": "@robin_tech",
        "subtitle_mode": "karaoke",
    })
    if r.status_code not in (200, 202):
        print(f"FAIL generate: {r.status_code} {r.text[:500]}")
        sys.exit(1)

    gen_result = r.json()
    print(f"   Started: {gen_result.get('status', gen_result)}")

    # 5. Poll status
    print("\n[5/5] Waiting for completion...")
    max_wait = 600
    start_time = time.time()
    last_pct = -1
    while time.time() - start_time < max_wait:
        time.sleep(5)
        try:
            r = requests.get(f"{BASE}/api/projects/{project_id}/status")
            if r.status_code != 200:
                continue
            status = r.json()
            pct = status.get("progress", 0)
            state = status.get("status", "unknown")
            if pct != last_pct:
                elapsed = int(time.time() - start_time)
                print(f"   [{elapsed}s] {pct}% - {status.get('message', state)}")
                last_pct = pct
            if state == "done":
                # Look up the real output path using the download URL format or projects dir
                output = os.path.join(r"E:\code\video-generator\projects", project_id, "output", "final.mp4")
                print(f"\n{'=' * 60}")
                print(f"DONE! Output: {output}")
                print(f"Time: {int(time.time() - start_time)}s")
                print(f"{'=' * 60}")
                return
            elif state in ("error", "failed"):
                print(f"\nFAILED: {status.get('error', 'unknown')}")
                sys.exit(1)
        except Exception as e:
            print(f"   Poll error: {e}")

    print("\nTIMEOUT after 10 minutes")

if __name__ == "__main__":
    main()
