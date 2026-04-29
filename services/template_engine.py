"""
Template engine for managing reusable subtitle/transition/pacing/intro-outro presets.
"""
import copy
import json
import os
import uuid
from datetime import datetime
from typing import Dict, List, Optional


TEMPLATE_TYPES = ("subtitle", "transition", "pacing", "intro_outro")


class TemplateEngine:
    def __init__(self, storage_dir: Optional[str] = None):
        root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.storage_dir = storage_dir or os.path.join(root_dir, "template_presets")
        for t in TEMPLATE_TYPES:
            os.makedirs(os.path.join(self.storage_dir, t), exist_ok=True)
        self._seed_defaults()

    def list_templates(self, template_type: Optional[str] = None) -> List[Dict]:
        if template_type and template_type not in TEMPLATE_TYPES:
            raise ValueError(f"Unsupported template type: {template_type}")

        result = []
        scan_types = [template_type] if template_type else list(TEMPLATE_TYPES)

        for t in scan_types:
            dir_path = os.path.join(self.storage_dir, t)
            if not os.path.isdir(dir_path):
                continue
            for name in os.listdir(dir_path):
                if not name.endswith(".json"):
                    continue
                path = os.path.join(dir_path, name)
                try:
                    with open(path, "r", encoding="utf-8") as f:
                        item = json.load(f)
                        result.append(item)
                except Exception:
                    continue

        result.sort(key=lambda x: x.get("updated_at", ""), reverse=True)
        return result

    def get_template(self, template_id: str, template_type: Optional[str] = None) -> Optional[Dict]:
        if template_type:
            path = self._template_path(template_type, template_id)
            return self._load_template(path)

        for t in TEMPLATE_TYPES:
            path = self._template_path(t, template_id)
            template = self._load_template(path)
            if template:
                return template
        return None

    def create_template(self, payload: Dict) -> Dict:
        template_type = payload["type"]
        if template_type not in TEMPLATE_TYPES:
            raise ValueError(f"Unsupported template type: {template_type}")

        template_id = payload.get("id") or f"{template_type}_{uuid.uuid4().hex[:8]}"
        if self.get_template(template_id):
            raise ValueError(f"Template id already exists: {template_id}")

        now = datetime.now().isoformat()
        item = {
            "id": template_id,
            "name": payload["name"],
            "type": template_type,
            "version": int(payload.get("version", 1)),
            "tags": payload.get("tags", []),
            "base_template_id": payload.get("base_template_id"),
            "config": payload.get("config", {}),
            "created_at": now,
            "updated_at": now,
            "enabled": bool(payload.get("enabled", True)),
        }
        self._save_template(item)
        return item

    def update_template(self, template_id: str, updates: Dict) -> Optional[Dict]:
        current = self.get_template(template_id)
        if not current:
            return None

        if "type" in updates and updates["type"] != current["type"]:
            raise ValueError("Template type cannot be changed")

        for field in ("name", "tags", "base_template_id", "config", "enabled", "version"):
            if field in updates:
                current[field] = updates[field]

        current["updated_at"] = datetime.now().isoformat()
        self._save_template(current)
        return current

    def resolve_template_configs(self, template_refs: Dict, overrides: Optional[Dict] = None) -> Dict:
        refs = template_refs or {}
        ov = overrides or {}

        resolved_refs = {}
        resolved_templates = {}

        for template_type, template_id in refs.items():
            if template_type not in TEMPLATE_TYPES:
                raise ValueError(f"Unsupported template type: {template_type}")

            item = self.get_template(template_id, template_type)
            if not item:
                raise ValueError(f"Template not found: {template_type}/{template_id}")

            config = copy.deepcopy(item.get("config", {}))
            type_override = ov.get(template_type, {})
            if type_override:
                if not isinstance(type_override, dict):
                    raise ValueError(f"Override must be object for type: {template_type}")
                config.update(type_override)

            resolved_refs[template_type] = template_id
            resolved_templates[template_type] = config

        return {
            "template_refs": resolved_refs,
            "resolved_templates": resolved_templates,
        }

    def _template_path(self, template_type: str, template_id: str) -> str:
        return os.path.join(self.storage_dir, template_type, f"{template_id}.json")

    def _load_template(self, path: str) -> Optional[Dict]:
        if not os.path.isfile(path):
            return None
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)

    def _save_template(self, item: Dict):
        path = self._template_path(item["type"], item["id"])
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(item, f, ensure_ascii=False, indent=2)

    def _seed_defaults(self):
        defaults = [
            {
                "id": "subtitle_cn_karaoke_v1",
                "name": "CN Karaoke Clean",
                "type": "subtitle",
                "version": 1,
                "tags": ["cn", "karaoke", "clean"],
                "base_template_id": None,
                "config": {
                    "font_name": "Microsoft YaHei",
                    "font_size": 56,
                    "margin_l": 40,
                    "margin_r": 40,
                    "margin_v": 180,
                    "max_chars_per_line": 14,
                    "karaoke_mode": True,
                },
                "enabled": True,
            },
            {
                "id": "transition_smooth_story_v1",
                "name": "Smooth Story",
                "type": "transition",
                "version": 1,
                "tags": ["smooth", "story"],
                "base_template_id": None,
                "config": {
                    "default_transition": "fade",
                    "default_transition_duration": 0.8,
                    "allowed_transitions": ["fade", "dissolve", "slideup", "radial"],
                },
                "enabled": True,
            },
            {
                "id": "pacing_balanced_v1",
                "name": "Balanced Pace",
                "type": "pacing",
                "version": 1,
                "tags": ["balanced"],
                "base_template_id": None,
                "config": {
                    "min_scene_sec": 1.8,
                    "max_scene_sec": 12.0,
                    "speech_factor": 1.05,
                    "dialogue_turn_bonus": 0.2,
                    "transition_guard_sec": 0.4,
                    "mode": "balanced",
                },
                "enabled": True,
            },
            {
                "id": "intro_outro_brand_minimal_v1",
                "name": "Brand Minimal",
                "type": "intro_outro",
                "version": 1,
                "tags": ["brand", "minimal"],
                "base_template_id": None,
                "config": {
                    "intro": {"enabled": True, "duration_sec": 2.0},
                    "outro": {"enabled": True, "duration_sec": 2.5},
                },
                "enabled": True,
            },
        ]

        now = datetime.now().isoformat()
        for item in defaults:
            existing = self.get_template(item["id"], item["type"])
            if existing:
                continue
            seeded = copy.deepcopy(item)
            seeded["created_at"] = now
            seeded["updated_at"] = now
            self._save_template(seeded)
