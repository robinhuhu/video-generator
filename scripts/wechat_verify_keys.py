#!/usr/bin/env python3
"""
Fast verification for Windows WeChat Backup.db dbKey candidates.

It checks the first page HMAC only (no full decryption), so it's quick.
"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import struct
from pathlib import Path

KEY_SIZE = 32
PAGE_SIZE = 4096
DEFAULT_ITER = 64000


def normalize_hex(s: str) -> str:
    return s.strip().replace(" ", "").replace("\t", "")


def parse_key_hex(s: str) -> bytes:
    c = normalize_hex(s)
    if len(c) != 64:
        raise ValueError(f"expect 64 hex chars, got {len(c)}")
    return bytes.fromhex(c)


def verify_key(enc_db: Path, key: bytes) -> bool:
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


def load_candidates(path: Path) -> list[str]:
    lines: list[str] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        t = raw.strip()
        if not t or t.startswith("#"):
            continue
        lines.append(t)
    return lines


def main() -> None:
    p = argparse.ArgumentParser(description="Verify dbKey candidates for WeChat Backup.db")
    p.add_argument("--backup-db", required=True, help="Path to Backup.db")
    p.add_argument("--key-hex", help="Single 64-hex candidate")
    p.add_argument("--keys-file", help="Text file with one candidate per line")
    args = p.parse_args()

    if not args.key_hex and not args.keys_file:
        raise SystemExit("Provide --key-hex or --keys-file")

    db = Path(args.backup_db)
    if not db.exists():
        raise SystemExit(f"Backup.db not found: {db}")

    candidates: list[str] = []
    if args.key_hex:
        candidates.append(args.key_hex)
    if args.keys_file:
        candidates.extend(load_candidates(Path(args.keys_file)))

    found = False
    for c in candidates:
        try:
            key = parse_key_hex(c)
        except Exception as e:
            print(f"[INVALID] {c} ({e})")
            continue
        ok = verify_key(db, key)
        if ok:
            found = True
            print(f"[OK] {normalize_hex(c)}")
        else:
            print(f"[NO] {normalize_hex(c)}")

    if not found:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

