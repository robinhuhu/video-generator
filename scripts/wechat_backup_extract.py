#!/usr/bin/env python3
"""
Extract data from a Windows WeChat backup directory:
  Backup.db + BAK_0_TEXT + BAK_x_MEDIA

This script implements the Backup.db decryption flow described in reverse-engineering
writeups, then exports table data and text-segment previews for further analysis.

Example:
  python scripts/wechat_backup_extract.py ^
    --backup-dir "G:\\weixin\\WeChat Files\\robingpdi\\BackupFiles\\android_4730b5fffe0ed3bdc28ae2badfd5a996" ^
    --key-hex "66 32 64 ... 63" ^
    --out-dir "E:\\code\\video-generator\\tmp\\wechat_extract"
"""

from __future__ import annotations

import argparse
import base64
import csv
import hashlib
import hmac
import json
import sqlite3
import struct
import zlib
from pathlib import Path
from typing import Iterable, Sequence


KEY_SIZE = 32
PAGE_SIZE = 4096
DEFAULT_ITER = 64000
SQLITE_HEADER = b"SQLite format 3\x00"


def parse_key_hex(value: str) -> bytes:
    cleaned = value.replace(" ", "").replace("\n", "").replace("\r", "")
    if len(cleaned) % 2 != 0:
        raise ValueError("key-hex length must be even")
    key = bytes.fromhex(cleaned)
    if len(key) != KEY_SIZE:
        raise ValueError(f"key must be {KEY_SIZE} bytes, got {len(key)}")
    return key


def decrypt_backup_db(enc_path: Path, out_path: Path, password: bytes) -> None:
    try:
        from Crypto.Cipher import AES
    except Exception as exc:  # pragma: no cover
        raise SystemExit(
            "Missing dependency: pycryptodome\n"
            "Install with: python -m pip install pycryptodome"
        ) from exc

    blob = enc_path.read_bytes()
    if len(blob) < PAGE_SIZE:
        raise RuntimeError("Backup.db too small")

    salt = blob[:16]
    page1 = blob[16:PAGE_SIZE]

    key = hashlib.pbkdf2_hmac("sha1", password, salt, DEFAULT_ITER, KEY_SIZE)
    mac_salt = bytes([b ^ 0x3A for b in salt])
    mac_key = hashlib.pbkdf2_hmac("sha1", key, mac_salt, 2, KEY_SIZE)

    mac = hmac.new(mac_key, digestmod="sha1")
    mac.update(page1[:-32])
    mac.update(struct.pack("<I", 1))
    if mac.digest() != page1[-32:-12]:
        raise RuntimeError("dbKey verification failed (HMAC mismatch)")

    pages = [page1]
    for i in range(PAGE_SIZE, len(blob), PAGE_SIZE):
        pages.append(blob[i : i + PAGE_SIZE])

    with out_path.open("wb") as f:
        f.write(SQLITE_HEADER)
        for p in pages:
            iv = p[-48:-32]
            cipher = AES.new(key, AES.MODE_CBC, iv)
            f.write(cipher.decrypt(p[:-48]))
            f.write(p[-48:])


def list_tables(conn: sqlite3.Connection) -> list[str]:
    rows = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
    ).fetchall()
    return [r[0] for r in rows]


def get_columns(conn: sqlite3.Connection, table: str) -> list[str]:
    rows = conn.execute(f'PRAGMA table_info("{table}")').fetchall()
    return [r[1] for r in rows]


def pick_column(cols: Sequence[str], candidates: Iterable[str]) -> str | None:
    low = {c.lower(): c for c in cols}
    for c in candidates:
        if c.lower() in low:
            return low[c.lower()]
    return None


def export_table_csv(conn: sqlite3.Connection, table: str, out_csv: Path) -> None:
    cur = conn.execute(f'SELECT * FROM "{table}"')
    names = [d[0] for d in cur.description]
    with out_csv.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(names)
        w.writerows(cur.fetchall())


def safe_utf8_preview(data: bytes, limit: int = 120) -> str:
    text = data.decode("utf-8", errors="ignore").replace("\x00", "")
    text = " ".join(text.split())
    return text[:limit]


def maybe_zlib_preview(data: bytes, limit: int = 120) -> str:
    try:
        dec = zlib.decompress(data)
    except Exception:
        return ""
    text = dec.decode("utf-8", errors="ignore").replace("\x00", "")
    text = " ".join(text.split())
    return text[:limit]


def main() -> None:
    parser = argparse.ArgumentParser(description="Extract Windows WeChat backup files.")
    parser.add_argument("--backup-dir", required=True, help="Directory with Backup.db / BAK_*")
    parser.add_argument("--key-hex", required=True, help="32-byte dbKey in hex (spaces allowed)")
    parser.add_argument("--out-dir", required=True, help="Output directory")
    parser.add_argument("--max-segments", type=int, default=5000, help="Max text segments to dump")
    args = parser.parse_args()

    backup_dir = Path(args.backup_dir)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    enc_db = backup_dir / "Backup.db"
    dec_db = out_dir / "Backup.dec.db"

    if not enc_db.exists():
        raise SystemExit(f"Backup.db not found: {enc_db}")

    key_bytes = parse_key_hex(args.key_hex)
    decrypt_backup_db(enc_db, dec_db, key_bytes)

    conn = sqlite3.connect(str(dec_db))
    conn.row_factory = sqlite3.Row

    tables = list_tables(conn)
    (out_dir / "tables.txt").write_text("\n".join(tables), encoding="utf-8")

    if "Session" in tables:
        export_table_csv(conn, "Session", out_dir / "sessions.csv")

    if "MsgSegments" in tables:
        cols = get_columns(conn, "MsgSegments")
        file_col = pick_column(cols, ["FileName", "File", "FilePath"])
        off_col = pick_column(cols, ["Offset", "Start", "StartOffset"])
        len_col = pick_column(cols, ["Len", "Length", "DataLen"])
        sid_col = pick_column(cols, ["SessionId", "SessionID", "Talker", "StrTalker"])
        msg_col = pick_column(cols, ["MsgId", "MsgID", "LocalId", "CreateTime"])

        if not (file_col and off_col and len_col):
            raise RuntimeError(f"MsgSegments missing key columns: {cols}")

        sql_cols = [file_col, off_col, len_col]
        for c in [sid_col, msg_col]:
            if c:
                sql_cols.append(c)
        sql = (
            f'SELECT rowid as _rid, {", ".join([f"""\"{c}\"""" for c in sql_cols])} '
            f'FROM "MsgSegments" ORDER BY rowid LIMIT ?'
        )
        rows = conn.execute(sql, (args.max_segments,)).fetchall()

        with (out_dir / "segments_preview.csv").open(
            "w", newline="", encoding="utf-8-sig"
        ) as f_csv, (out_dir / "segments_preview.jsonl").open(
            "w", encoding="utf-8"
        ) as f_jsonl:
            w = csv.writer(f_csv)
            w.writerow(
                [
                    "rowid",
                    "file",
                    "offset",
                    "length",
                    "session",
                    "msg_ref",
                    "hex_head",
                    "utf8_preview",
                    "zlib_utf8_preview",
                    "base64_head_128",
                ]
            )

            for r in rows:
                rid = int(r["_rid"])
                seg_file = str(r[file_col])
                off = int(r[off_col])
                seg_len = int(r[len_col])
                session_ref = str(r[sid_col]) if sid_col else ""
                msg_ref = str(r[msg_col]) if msg_col else ""

                p = backup_dir / seg_file
                raw = b""
                if p.exists() and seg_len > 0 and off >= 0:
                    with p.open("rb") as sf:
                        sf.seek(off)
                        raw = sf.read(seg_len)

                hex_head = raw[:32].hex()
                utf8_preview = safe_utf8_preview(raw)
                zlib_preview = maybe_zlib_preview(raw)
                b64_head = base64.b64encode(raw[:128]).decode("ascii") if raw else ""

                w.writerow(
                    [
                        rid,
                        seg_file,
                        off,
                        seg_len,
                        session_ref,
                        msg_ref,
                        hex_head,
                        utf8_preview,
                        zlib_preview,
                        b64_head,
                    ]
                )
                f_jsonl.write(
                    json.dumps(
                        {
                            "rowid": rid,
                            "file": seg_file,
                            "offset": off,
                            "length": seg_len,
                            "session": session_ref,
                            "msg_ref": msg_ref,
                            "hex_head": hex_head,
                            "utf8_preview": utf8_preview,
                            "zlib_utf8_preview": zlib_preview,
                            "base64_head_128": b64_head,
                        },
                        ensure_ascii=False,
                    )
                    + "\n"
                )

    conn.close()
    print(f"Done. Output dir: {out_dir}")
    print(f"Decrypted DB: {dec_db}")
    print("Files: tables.txt, sessions.csv(if exists), segments_preview.csv/jsonl(if exists)")


if __name__ == "__main__":
    main()
