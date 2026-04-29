"""
VibeVoice-ASR bridge helpers.

This module intentionally keeps integration lightweight:
- Prefer local HTTP ASR service (recommended for production integration).
- Optionally execute a custom local command via env/config.

Output is normalized into a stable segment schema:
{
  "speaker": "SPEAKER_01",
  "start_sec": 0.0,
  "end_sec": 3.2,
  "text": "..."
}
"""
from __future__ import annotations

import json
import os
import re
import subprocess
from typing import Any, Dict, List

import requests


def _sanitize_text(value: Any) -> str:
    return str(value or "").strip()


_PUNCT_STRONG_SPLIT_RE = re.compile(r"(?<=[\u3002\uff01\uff1f!?;\uff1b])")
_PUNCT_SOFT_SPLIT_RE = re.compile(r"(?<=[\uff0c,\u3001\uff1a:])")
_TOKEN_RE = re.compile(r"[A-Za-z0-9_+\-]+|[^\sA-Za-z0-9_+\-]")
_CONNECTOR_END_RE = re.compile(
    r"(?:"
    r"\u7684|\u4e86|\u5728|\u5e76|\u5e76\u4e14|\u4f46|\u4f46\u662f|\u56e0\u4e3a|\u6240\u4ee5|"
    r"\u7136\u540e|\u4e8e\u662f|\u6216\u8005|\u800c\u4e14|"
    r"and|or|but|so|because|then|however|therefore"
    r")$",
    re.IGNORECASE,
)


def _char_width(ch: str) -> float:
    if "\u4e00" <= ch <= "\u9fff":
        return 1.0
    if ch.isspace():
        return 0.3
    if ch.isalpha() or ch.isdigit():
        return 0.55
    return 0.5


def _text_width(text: str) -> float:
    return sum(_char_width(ch) for ch in text or "")


def _width_wrap(text: str, max_chars: int) -> List[str]:
    text = _sanitize_text(text)
    if not text:
        return []
    out: List[str] = []
    cur = ""
    cur_len = 0.0
    for tk in _TOKEN_RE.findall(text):
        width = _text_width(tk)
        if cur and cur_len + width > float(max_chars):
            out.append(cur.strip())
            cur = tk
            cur_len = width
        else:
            cur += tk
            cur_len += width
    if cur.strip():
        out.append(cur.strip())
    return out


def _split_for_subtitle(text: str, max_chars: int = 24) -> List[str]:
    text = _sanitize_text(text)
    if not text:
        return []

    # Stage-1: split by strong punctuation (sentence boundaries).
    chunks = [c.strip() for c in _PUNCT_STRONG_SPLIT_RE.split(text) if c.strip()]

    # Stage-2: if still too long, split by soft punctuation.
    soft_chunks: List[str] = []
    for chunk in chunks:
        if _text_width(chunk) <= float(max_chars):
            soft_chunks.append(chunk)
            continue
        parts = [p.strip() for p in _PUNCT_SOFT_SPLIT_RE.split(chunk) if p.strip()]
        soft_chunks.extend(parts or [chunk])

    # Stage-3: width wrapping fallback.
    wrapped: List[str] = []
    for chunk in soft_chunks:
        if _text_width(chunk) <= float(max_chars):
            wrapped.append(chunk)
        else:
            wrapped.extend(_width_wrap(chunk, max_chars=max_chars) or [chunk])

    # Stage-4: connector repair, avoid ending with weak connectors.
    out: List[str] = []
    i = 0
    while i < len(wrapped):
        cur = wrapped[i].strip()
        if i < len(wrapped) - 1 and _CONNECTOR_END_RE.search(cur):
            nxt = wrapped[i + 1].strip()
            merged = f"{cur}{nxt}"
            if _text_width(merged) <= float(max_chars) * 1.35:
                out.append(merged)
                i += 2
                continue
        if cur:
            out.append(cur)
        i += 1
    return out


def _normalize_segments(raw: Any) -> List[Dict[str, Any]]:
    if isinstance(raw, dict):
        if isinstance(raw.get("segments"), list):
            raw = raw.get("segments", [])
        elif isinstance(raw.get("result"), list):
            raw = raw.get("result", [])
        elif isinstance(raw.get("data"), list):
            raw = raw.get("data", [])
        else:
            raw = [raw]
    if not isinstance(raw, list):
        return []

    normalized: List[Dict[str, Any]] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        text = _sanitize_text(item.get("text") or item.get("content") or item.get("sentence"))
        if not text:
            continue
        start = float(item.get("start_sec", item.get("start", item.get("start_time", 0.0))) or 0.0)
        end = float(item.get("end_sec", item.get("end", item.get("end_time", start + 2.0))) or (start + 2.0))
        if end <= start:
            end = start + 0.2
        speaker = _sanitize_text(item.get("speaker") or item.get("spk") or item.get("speaker_id") or "SPEAKER_01")
        normalized.append(
            {
                "speaker": speaker,
                "start_sec": max(0.0, start),
                "end_sec": max(0.0, end),
                "text": text,
            }
        )
    normalized.sort(key=lambda x: float(x.get("start_sec", 0.0)))
    return normalized


def run_vibevoice_asr(audio_path: str, options: Dict[str, Any] | None = None) -> Dict[str, Any]:
    """
    Run ASR and return normalized segments.

    options:
      - mode: "service" (default) | "command"
      - service_url: local HTTP endpoint, expects JSON with segments-like payload
      - timeout_sec: int
      - hotwords: list[str]
      - command: custom command string that prints JSON to stdout
    """
    options = options or {}
    if not audio_path or not os.path.isfile(audio_path):
        raise ValueError("audio file not found")

    mode = _sanitize_text(options.get("mode") or "service").lower()
    timeout_sec = int(options.get("timeout_sec", 180) or 180)
    hotwords = options.get("hotwords") or []
    if not isinstance(hotwords, list):
        hotwords = []
    hotwords = [_sanitize_text(x) for x in hotwords if _sanitize_text(x)]

    if mode == "command":
        cmd = _sanitize_text(options.get("command") or os.environ.get("VIBEVOICE_ASR_CMD", ""))
        if not cmd:
            raise RuntimeError("VIBEVOICE_ASR_CMD is empty")
        proc = subprocess.run(
            cmd.format(audio_path=audio_path),
            shell=True,
            capture_output=True,
            text=True,
            timeout=timeout_sec,
            check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"vibevoice command failed: {proc.stderr.strip() or proc.stdout.strip()}")
        payload = json.loads(proc.stdout.strip() or "{}")
        segments = _normalize_segments(payload)
        return {"segments": segments, "source": "command", "raw": payload}

    service_url = _sanitize_text(options.get("service_url") or os.environ.get("VIBEVOICE_ASR_SERVICE_URL", ""))
    if not service_url:
        raise RuntimeError("VibeVoice-ASR service url is not configured")
    resp = requests.post(
        service_url,
        json={"audio_path": audio_path, "hotwords": hotwords},
        timeout=timeout_sec,
    )
    if resp.status_code >= 400:
        raise RuntimeError(f"vibevoice service error: {resp.status_code} {resp.text[:240]}")
    payload = resp.json()
    segments = _normalize_segments(payload)
    return {"segments": segments, "source": "service", "raw": payload}


def segments_to_subtitle_items(segments: List[Dict[str, Any]], max_chars: int = 24) -> List[Dict[str, Any]]:
    """
    Convert ASR segments into timeline subtitle items.
    Long text is split and distributed over original segment duration.
    """
    items: List[Dict[str, Any]] = []
    max_chars = max(8, min(48, int(max_chars or 24)))
    for seg in segments or []:
        text = _sanitize_text(seg.get("text", ""))
        if not text:
            continue
        start = float(seg.get("start_sec", 0.0) or 0.0)
        end = float(seg.get("end_sec", start + 2.0) or (start + 2.0))
        if end <= start:
            end = start + 0.2
        speaker = _sanitize_text(seg.get("speaker", "SPEAKER_01"))
        lines = _split_for_subtitle(text, max_chars=max_chars) or [text]
        total = len(lines)
        dur = max(0.2, end - start)
        for i, line in enumerate(lines):
            st = start + dur * (i / total)
            ed = start + dur * ((i + 1) / total)
            if ed <= st:
                ed = st + 0.12
            items.append(
                {
                    "start": round(st, 3),
                    "end": round(ed, 3),
                    "text": line,
                    "speaker": speaker,
                    "source": "vibevoice_asr",
                }
            )
    items.sort(key=lambda x: float(x.get("start", 0.0)))
    return items


def reflow_subtitle_items(
    items: List[Dict[str, Any]],
    *,
    max_chars: int = 24,
    min_dur_ms: int = 120,
) -> List[Dict[str, Any]]:
    """
    Reflow existing timeline subtitle items:
    - semantic split by punctuation/connectors
    - weighted duration allocation by text width
    - minimum duration protection
    """
    max_chars = max(8, min(48, int(max_chars or 24)))
    min_dur_sec = max(0.08, min(2.0, float(min_dur_ms or 120) / 1000.0))
    out: List[Dict[str, Any]] = []

    for item in items or []:
        if not isinstance(item, dict):
            continue
        text = _sanitize_text(item.get("text", ""))
        if not text:
            continue
        st = float(item.get("start", 0.0) or 0.0)
        ed = float(item.get("end", st + 1.5) or (st + 1.5))
        if ed <= st:
            ed = st + min_dur_sec
        lines = _split_for_subtitle(text, max_chars=max_chars) or [text]
        speaker = _sanitize_text(item.get("speaker", ""))
        source = _sanitize_text(item.get("source", "manual_reflow")) or "manual_reflow"

        total_dur = max(min_dur_sec, ed - st)
        weights = [max(1.0, _text_width(line)) for line in lines]
        weight_sum = max(1.0, sum(weights))
        line_durs = [max(min_dur_sec, total_dur * (w / weight_sum)) for w in weights]
        dur_sum = sum(line_durs)
        if dur_sum > total_dur:
            scale = total_dur / dur_sum
            line_durs = [max(min_dur_sec, d * scale) for d in line_durs]

        cursor = st
        for idx, line in enumerate(lines):
            rem_lines = len(lines) - idx - 1
            line_dur = line_durs[idx]
            max_end = ed - (rem_lines * min_dur_sec)
            line_end = min(max_end, cursor + line_dur)
            if line_end <= cursor:
                line_end = cursor + min_dur_sec
            out.append(
                {
                    "start": round(max(0.0, cursor), 3),
                    "end": round(max(0.0, line_end), 3),
                    "text": line,
                    "speaker": speaker,
                    "source": source,
                }
            )
            cursor = line_end

    out.sort(key=lambda x: float(x.get("start", 0.0)))
    for i in range(len(out) - 1):
        cur = out[i]
        nxt = out[i + 1]
        if float(cur["end"]) > float(nxt["start"]):
            cur["end"] = round(max(float(cur["start"]) + min_dur_sec, float(nxt["start"]) - 0.02), 3)
            if float(cur["end"]) > float(nxt["start"]):
                nxt["start"] = round(float(cur["end"]) + 0.02, 3)
                if float(nxt["end"]) <= float(nxt["start"]):
                    nxt["end"] = round(float(nxt["start"]) + min_dur_sec, 3)
    return out
