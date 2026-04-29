"""
Batch-repair text fields in legacy project config files.

Usage:
  python scripts/repair_project_texts.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from services.text_sanitizer import sanitize_obj, sanitize_text


def _repair_script_fields(data: dict) -> int:
    fixed = 0
    scenes = data.get("scenes", []) if isinstance(data, dict) else []
    if not isinstance(scenes, list):
        return fixed

    for scene in scenes:
        if not isinstance(scene, dict):
            continue
        if "script" in scene and isinstance(scene["script"], str):
            new_text = sanitize_text(scene["script"])
            if new_text != scene["script"]:
                scene["script"] = new_text
                fixed += 1

        dialogues = scene.get("dialogues", [])
        if isinstance(dialogues, list):
            for item in dialogues:
                if not isinstance(item, dict):
                    continue
                if "text" in item and isinstance(item["text"], str):
                    new_text = sanitize_text(item["text"])
                    if new_text != item["text"]:
                        item["text"] = new_text
                        fixed += 1
    return fixed


def main():
    root = ROOT / "projects"
    fixed = 0
    scanned = 0
    script_field_fixed = 0

    for config_path in root.glob("*/config.json"):
        scanned += 1
        raw = config_path.read_text(encoding="utf-8")
        data = json.loads(raw)
        cleaned = sanitize_obj(data)
        script_field_fixed += _repair_script_fields(cleaned)
        new_raw = json.dumps(cleaned, ensure_ascii=False, indent=2)
        if new_raw != raw:
            config_path.write_text(new_raw, encoding="utf-8")
            fixed += 1
            print(f"fixed: {config_path}")

    print(f"scanned={scanned}, fixed={fixed}, script_field_fixed={script_field_fixed}")


if __name__ == "__main__":
    main()
