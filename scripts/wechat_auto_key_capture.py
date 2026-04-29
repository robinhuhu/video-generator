#!/usr/bin/env python3
"""
Auto-capture and verify WeChat Backup.db dbKey candidates via Frida hooks.

Usage:
  python scripts/wechat_auto_key_capture.py ^
    --backup-db "G:\\...\\Backup.db"

Optional:
  --pid 4744
  --duration 180
"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import struct
import sys
import time
from pathlib import Path

try:
    import frida
except Exception as exc:  # pragma: no cover
    raise SystemExit(
        "Missing dependency: frida\n"
        "Install with: python -m pip install frida"
    ) from exc


KEY_SIZE = 32
PAGE_SIZE = 4096
DEFAULT_ITER = 64000


def verify_key(enc_db: Path, key_hex: str) -> bool:
    key_hex = key_hex.strip().replace(" ", "")
    if len(key_hex) != 64:
        return False
    try:
        key = bytes.fromhex(key_hex)
    except Exception:
        return False

    blob = enc_db.read_bytes()
    if len(blob) < PAGE_SIZE:
        return False

    salt = blob[:16]
    page1 = blob[16:PAGE_SIZE]

    derived = hashlib.pbkdf2_hmac("sha1", key, salt, DEFAULT_ITER, KEY_SIZE)
    mac_salt = bytes([b ^ 0x3A for b in salt])
    mac_key = hashlib.pbkdf2_hmac("sha1", derived, mac_salt, 2, KEY_SIZE)

    mac = hmac.new(mac_key, digestmod="sha1")
    mac.update(page1[:-32])
    mac.update(struct.pack("<I", 1))
    return mac.digest() == page1[-32:-12]


def pick_weixin_pid(device: "frida.core.Device") -> int:
    procs = [p for p in device.enumerate_processes() if p.name.lower() == "weixin.exe"]
    if not procs:
        raise RuntimeError("No Weixin.exe process found. Start and log in WeChat first.")
    # Choose the largest pid as a simple heuristic when multiple instances exist.
    return sorted(procs, key=lambda p: p.pid)[-1].pid


def main() -> None:
    p = argparse.ArgumentParser(description="Auto-capture and verify WeChat Backup.db key candidates")
    p.add_argument("--backup-db", required=True, help="Path to Backup.db")
    p.add_argument("--pid", type=int, help="Target Weixin.exe PID (optional)")
    p.add_argument("--duration", type=int, default=180, help="Capture duration in seconds")
    p.add_argument("--all-pids", action="store_true", help="Attach to all Weixin.exe processes")
    args = p.parse_args()

    backup_db = Path(args.backup_db)
    if not backup_db.exists():
        raise SystemExit(f"Backup.db not found: {backup_db}")

    js_path = Path(__file__).with_name("frida_wechat_key_probe.js")
    if not js_path.exists():
        raise SystemExit(f"JS probe not found: {js_path}")

    device = frida.get_local_device()
    all_weixin = [p for p in device.enumerate_processes() if p.name.lower() == "weixin.exe"]
    if args.all_pids:
        pids = [p.pid for p in all_weixin]
        if not pids:
            raise SystemExit("No Weixin.exe process found.")
    else:
        pids = [args.pid if args.pid else pick_weixin_pid(device)]

    print(f"[INFO] Attaching to Weixin.exe PID(s)={pids}")

    sessions = []
    scripts = []
    for pid in pids:
        try:
            session = device.attach(pid)
            script = session.create_script(js_path.read_text(encoding="utf-8"))
            sessions.append(session)
            scripts.append(script)
        except Exception as e:
            print(f"[WARN] attach pid={pid} failed: {e}")

    seen: set[str] = set()
    start = time.time()

    def on_message(message, _data):
        nonlocal seen
        if message.get("type") != "send":
            print(f"[FRIDA] {message}")
            return
        payload = message.get("payload", {})
        mtype = payload.get("type")
        if mtype == "log":
            print(f"[{payload.get('level','info').upper()}] {payload.get('msg','')}")
            return
        if mtype != "candidate":
            return

        key_hex = str(payload.get("key_hex", "")).lower().strip()
        if len(key_hex) != 64:
            return
        if key_hex in seen:
            return
        seen.add(key_hex)

        src = payload.get("source", "unknown")
        print(f"[CANDIDATE] {src} {key_hex}")
        if verify_key(backup_db, key_hex):
            print(f"[OK] VERIFIED dbKey: {key_hex}")
            print("[INFO] Capture finished.")
            for sc in scripts:
                try:
                    sc.unload()
                except Exception:
                    pass
            for se in sessions:
                try:
                    se.detach()
                except Exception:
                    pass
            sys.exit(0)
        else:
            print("[NO] HMAC mismatch")

    for sc in scripts:
        sc.on("message", on_message)
        sc.load()

    print("[INFO] Now click WeChat: 聊天记录迁移与备份 -> 管理备份列表")
    print(f"[INFO] Waiting up to {args.duration}s ...")

    while time.time() - start < args.duration:
        time.sleep(0.2)

    for sc in scripts:
        try:
            sc.unload()
        except Exception:
            pass
    for se in sessions:
        try:
            se.detach()
        except Exception:
            pass
    print("[INFO] Timeout. No verified key found.")
    sys.exit(1)


if __name__ == "__main__":
    main()
