"""
Project manager for video-generator.
Manages per-project folders, uploads, and config persistence.
"""
import json
import os
import shutil
import uuid
import copy
import time
from datetime import datetime
from typing import Dict, List, Optional
from services.text_sanitizer import sanitize_obj


PROJECTS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "projects")


def _default_timeline() -> Dict:
    return {
        "video_tracks": [{"id": "v1", "clips": []}],
        "audio_tracks": [
            {"id": "a1", "kind": "narration", "clips": []},
            {"id": "a2", "kind": "bgm", "clips": []},
        ],
        "subtitle_tracks": [{"id": "s1", "kind": "karaoke", "items": []}],
    }


class ProjectManager:
    """Manage video projects and project file layout."""

    def __init__(self, projects_dir: str = PROJECTS_DIR):
        self.projects_dir = projects_dir
        os.makedirs(projects_dir, exist_ok=True)

    def create_project(self, name: str = "") -> Dict:
        project_id = uuid.uuid4().hex[:12]
        if not name:
            name = f"project_{datetime.now().strftime('%Y%m%d_%H%M%S')}"

        project_dir = os.path.join(self.projects_dir, project_id)
        os.makedirs(project_dir)
        os.makedirs(os.path.join(project_dir, "images"))
        os.makedirs(os.path.join(project_dir, "i2v"))
        os.makedirs(os.path.join(project_dir, "audio"))
        os.makedirs(os.path.join(project_dir, "output"))

        config = {
            "id": project_id,
            "name": name,
            "created_at": datetime.now().isoformat(),
            "resolution": [1080, 1920],
            "fps": 30,
            "tts_voice": "zh-CN-YunxiNeural",
            "tts_rate": "+0%",
            "tts_fallback_enabled": True,
            "tts_fallback_voices": ["xiaoxiao", "yunxi"],
            "i2v_fallback_to_static": True,
            "bgm_path": "",
            "bgm_volume": 0.15,
            "render_profile": "publish",
            "audio_config": {
                "sample_rate": 48000,
                "lufs_target": -16.0,
                "true_peak_db": -1.5,
                "limiter_ceiling": 0.95,
            },
            "asr_config": {
                "provider": "vibevoice",
                "source_audio": "final",
                "audio_path": "",
                "max_chars_per_line": 24,
                "write_scene_scripts": False,
                "vibevoice": {
                    "mode": "service",
                    "service_url": "",
                    "command": "",
                    "hotwords": [],
                },
            },
            "subtitle_diff_state": {
                "rows": [],
                "confirmed_keys": [],
                "pending_only": False,
                "updated_at": "",
            },
            "subtitle_char_limit": 56,
            "subtitle_style": "default",
            "subtitle_font": "yahei",
            "video_title": "",
            "video_title_font": "yahei",
            "video_title_x_pct": 50,
            "video_title_y_pct": 8,
            "video_title_font_size": 44,
            "video_title_width_pct": 92,
            "video_title_padding": 14,
            "creator_username": "",
            "ducking_config": {
                "enabled": False,
                "ducking_db": -12.0,
                "attack_ms": 120,
                "release_ms": 250,
                "threshold_db": -28.0,
                "ratio": 6.0,
            },
            "template_refs": {},
            "template_overrides": {},
            "resolved_templates": {},
            "assets": {},
            "timeline": _default_timeline(),
            "scene_groups": [],
            "execution_history": [],
            "last_render_scene_signatures": [],
            "last_rendered_at": "",
            "scenes": [],
            "story_video": {},
        }

        config = self._ensure_project_schema(config)
        self._save_config(project_id, config)
        return config

    def get_project(self, project_id: str) -> Optional[Dict]:
        config_path = os.path.join(self.projects_dir, project_id, "config.json")
        if not os.path.isfile(config_path):
            return None
        with open(config_path, "r", encoding="utf-8") as f:
            config = json.load(f)
        config = self._ensure_project_schema(config)
        return config

    def list_projects(self) -> List[Dict]:
        projects = []
        if not os.path.isdir(self.projects_dir):
            return projects

        for name in os.listdir(self.projects_dir):
            config = self.get_project(name)
            if not config:
                continue
            projects.append(
                {
                    "id": config["id"],
                    "name": config["name"],
                    "created_at": config["created_at"],
                    "scene_count": len(config.get("scenes", [])),
                }
            )

        return sorted(projects, key=lambda x: x["created_at"], reverse=True)

    def update_project(self, project_id: str, updates: Dict) -> Dict:
        config = self.get_project(project_id)
        if not config:
            raise ValueError(f"Project not found: {project_id}")

        config.update(sanitize_obj(updates))
        config["id"] = project_id
        config = self._ensure_project_schema(config)
        self._save_config(project_id, config)
        return config

    def list_assets(self, project_id: str) -> Dict:
        config = self.get_project(project_id)
        if not config:
            raise ValueError(f"Project not found: {project_id}")
        return config.get("assets", {})

    def register_asset(self, project_id: str, asset: Dict) -> Dict:
        config = self.get_project(project_id)
        if not config:
            raise ValueError(f"Project not found: {project_id}")

        clean = sanitize_obj(asset or {})
        asset_id = clean.get("id") or f"asset_{uuid.uuid4().hex[:8]}"
        clean["id"] = asset_id
        clean.setdefault("created_at", datetime.now().isoformat())
        clean.setdefault("metadata", {})

        assets = config.get("assets", {})
        assets[asset_id] = clean
        config["assets"] = assets
        self._save_config(project_id, self._ensure_project_schema(config))
        return clean

    def delete_asset(self, project_id: str, asset_id: str, remove_file: bool = False) -> bool:
        config = self.get_project(project_id)
        if not config:
            raise ValueError(f"Project not found: {project_id}")

        assets = config.get("assets", {})
        asset = assets.pop(asset_id, None)
        if not asset:
            return False

        if remove_file:
            path = asset.get("path")
            cover = asset.get("cover")
            for candidate in (path, cover):
                if candidate and os.path.isfile(candidate):
                    try:
                        os.remove(candidate)
                    except OSError:
                        pass

        config["assets"] = assets
        self._save_config(project_id, self._ensure_project_schema(config))
        return True

    def get_timeline(self, project_id: str) -> Dict:
        config = self.get_project(project_id)
        if not config:
            raise ValueError(f"Project not found: {project_id}")
        return config.get("timeline", _default_timeline())

    def update_timeline(self, project_id: str, timeline: Dict) -> Dict:
        config = self.get_project(project_id)
        if not config:
            raise ValueError(f"Project not found: {project_id}")

        config["timeline"] = sanitize_obj(timeline or {})
        config = self._ensure_project_schema(config)
        self._save_config(project_id, config)
        return config["timeline"]

    def get_manifest(self, project_id: str) -> Dict:
        config = self.get_project(project_id)
        if not config:
            raise ValueError(f"Project not found: {project_id}")
        return {
            "schema_version": 1,
            "project_id": config.get("id", ""),
            "name": config.get("name", ""),
            "created_at": config.get("created_at", ""),
            "exported_at": datetime.now().isoformat(),
            "assets": config.get("assets", {}),
            "timeline": config.get("timeline", _default_timeline()),
            "scene_groups": config.get("scene_groups", []),
            "import_issues": config.get("import_issues", []),
            "scenes": config.get("scenes", []),
            "template_refs": config.get("template_refs", {}),
            "template_overrides": config.get("template_overrides", {}),
            "story_video": config.get("story_video", {}),
        }

    def import_manifest(self, project_id: str, manifest: Dict) -> Dict:
        config = self.get_project(project_id)
        if not config:
            raise ValueError(f"Project not found: {project_id}")
        payload = sanitize_obj(manifest or {})
        updates = {
            "assets": payload.get("assets", config.get("assets", {})),
            "timeline": payload.get("timeline", config.get("timeline", _default_timeline())),
            "scene_groups": payload.get("scene_groups", config.get("scene_groups", [])),
            "import_issues": payload.get("import_issues", config.get("import_issues", [])),
            "scenes": payload.get("scenes", config.get("scenes", [])),
            "template_refs": payload.get("template_refs", config.get("template_refs", {})),
            "template_overrides": payload.get("template_overrides", config.get("template_overrides", {})),
            "story_video": payload.get("story_video", config.get("story_video", {})),
        }
        config.update(updates)
        config = self._ensure_project_schema(config)
        self._save_config(project_id, config)
        return config

    def create_snapshot(self, project_id: str, label: str = "") -> Dict:
        config = self.get_project(project_id)
        if not config:
            raise ValueError(f"Project not found: {project_id}")
        history = config.get("history", {"undo": [], "redo": []})
        snapshot = {
            "id": f"snap_{uuid.uuid4().hex[:8]}",
            "label": (label or "").strip() or "manual",
            "created_at": datetime.now().isoformat(),
            "state": self._snapshot_state(config),
        }
        undo_list = history.get("undo", [])
        undo_list.append(snapshot)
        history["undo"] = undo_list[-20:]
        history["redo"] = []
        config["history"] = history
        self._save_config(project_id, config)
        return snapshot

    def list_snapshots(self, project_id: str) -> Dict:
        config = self.get_project(project_id)
        if not config:
            raise ValueError(f"Project not found: {project_id}")
        history = config.get("history", {"undo": [], "redo": []})
        return {
            "undo_count": len(history.get("undo", [])),
            "redo_count": len(history.get("redo", [])),
            "latest_undo": history.get("undo", [])[-1] if history.get("undo", []) else None,
            "latest_redo": history.get("redo", [])[-1] if history.get("redo", []) else None,
        }

    def undo_snapshot(self, project_id: str) -> Dict:
        config = self.get_project(project_id)
        if not config:
            raise ValueError(f"Project not found: {project_id}")
        history = config.get("history", {"undo": [], "redo": []})
        undo_list = history.get("undo", [])
        if not undo_list:
            raise ValueError("No undo snapshot available")

        target = undo_list.pop()
        current_snapshot = {
            "id": f"snap_{uuid.uuid4().hex[:8]}",
            "label": "auto_before_undo",
            "created_at": datetime.now().isoformat(),
            "state": self._snapshot_state(config),
        }
        redo_list = history.get("redo", [])
        redo_list.append(current_snapshot)
        history["redo"] = redo_list[-20:]
        history["undo"] = undo_list

        restored = self._restore_state(config, target.get("state", {}))
        restored["history"] = history
        self._save_config(project_id, restored)
        return restored

    def redo_snapshot(self, project_id: str) -> Dict:
        config = self.get_project(project_id)
        if not config:
            raise ValueError(f"Project not found: {project_id}")
        history = config.get("history", {"undo": [], "redo": []})
        redo_list = history.get("redo", [])
        if not redo_list:
            raise ValueError("No redo snapshot available")

        target = redo_list.pop()
        current_snapshot = {
            "id": f"snap_{uuid.uuid4().hex[:8]}",
            "label": "auto_before_redo",
            "created_at": datetime.now().isoformat(),
            "state": self._snapshot_state(config),
        }
        undo_list = history.get("undo", [])
        undo_list.append(current_snapshot)
        history["undo"] = undo_list[-20:]
        history["redo"] = redo_list

        restored = self._restore_state(config, target.get("state", {}))
        restored["history"] = history
        self._save_config(project_id, restored)
        return restored

    def save_uploaded_image(self, project_id: str, filename: str, file_data) -> str:
        images_dir = os.path.join(self.projects_dir, project_id, "images")
        os.makedirs(images_dir, exist_ok=True)

        safe_name = f"{uuid.uuid4().hex[:8]}_{filename}"
        save_path = os.path.join(images_dir, safe_name)
        file_data.save(save_path)
        return save_path

    def save_uploaded_bgm(self, project_id: str, filename: str, file_data) -> str:
        audio_dir = os.path.join(self.projects_dir, project_id, "audio")
        os.makedirs(audio_dir, exist_ok=True)

        safe_name = f"bgm_{uuid.uuid4().hex[:8]}_{filename}"
        save_path = os.path.join(audio_dir, safe_name)
        file_data.save(save_path)
        return save_path

    def save_uploaded_voiceover(self, project_id: str, filename: str, file_data) -> str:
        """Persist one full-length narration track for the story-video workflow."""
        audio_dir = os.path.join(self.projects_dir, project_id, "audio")
        os.makedirs(audio_dir, exist_ok=True)
        safe_name = f"voiceover_{uuid.uuid4().hex[:8]}_{filename}"
        save_path = os.path.join(audio_dir, safe_name)
        file_data.save(save_path)
        return save_path

    def get_output_path(self, project_id: str) -> str:
        output_dir = os.path.join(self.projects_dir, project_id, "output")
        os.makedirs(output_dir, exist_ok=True)
        return os.path.join(output_dir, "final.mp4")

    def get_previous_output_path(self, project_id: str) -> str:
        output_dir = os.path.join(self.projects_dir, project_id, "output")
        os.makedirs(output_dir, exist_ok=True)
        return os.path.join(output_dir, "previous_final.mp4")

    def get_story_preview_output_path(self, project_id: str) -> str:
        output_dir = os.path.join(self.projects_dir, project_id, "output")
        os.makedirs(output_dir, exist_ok=True)
        return os.path.join(output_dir, "story_preview_720p.mp4")

    def get_story_final_output_path(self, project_id: str) -> str:
        output_dir = os.path.join(self.projects_dir, project_id, "output")
        os.makedirs(output_dir, exist_ok=True)
        return os.path.join(output_dir, "story_final_1080p.mp4")

    def get_story_preview_quality_report_path(self, project_id: str) -> str:
        output_dir = os.path.join(self.projects_dir, project_id, "output")
        os.makedirs(output_dir, exist_ok=True)
        return os.path.join(output_dir, "story_preview_quality_report.json")

    def get_story_final_quality_report_path(self, project_id: str) -> str:
        output_dir = os.path.join(self.projects_dir, project_id, "output")
        os.makedirs(output_dir, exist_ok=True)
        return os.path.join(output_dir, "story_final_quality_report.json")

    def get_audio_dir(self, project_id: str) -> str:
        audio_dir = os.path.join(self.projects_dir, project_id, "audio")
        os.makedirs(audio_dir, exist_ok=True)
        return audio_dir

    def get_subtitle_path(self, project_id: str) -> str:
        return os.path.join(self.projects_dir, project_id, "output", "subtitle.ass")

    def get_quality_report_path(self, project_id: str) -> str:
        output_dir = os.path.join(self.projects_dir, project_id, "output")
        os.makedirs(output_dir, exist_ok=True)
        return os.path.join(output_dir, "quality_report.json")

    def get_previous_quality_report_path(self, project_id: str) -> str:
        output_dir = os.path.join(self.projects_dir, project_id, "output")
        os.makedirs(output_dir, exist_ok=True)
        return os.path.join(output_dir, "previous_quality_report.json")

    def delete_project(self, project_id: str) -> bool:
        project_dir = os.path.join(self.projects_dir, project_id)
        if os.path.isdir(project_dir):
            shutil.rmtree(project_dir)
            return True
        return False

    def _save_config(self, project_id: str, config: Dict):
        config_path = os.path.join(self.projects_dir, project_id, "config.json")
        config = sanitize_obj(self._ensure_project_schema(config))
        # Background media jobs and HTTP reads can overlap. Write to a sibling
        # file and atomically replace the config so readers never see a
        # truncated JSON document.
        temp_path = f"{config_path}.{uuid.uuid4().hex}.tmp"
        with open(temp_path, "w", encoding="utf-8") as f:
            json.dump(config, f, ensure_ascii=False, indent=2)
        for attempt in range(12):
            try:
                os.replace(temp_path, config_path)
                break
            except PermissionError:
                if attempt == 11:
                    raise
                time.sleep(0.025)

    def _ensure_project_schema(self, config: Dict) -> Dict:
        config = sanitize_obj(config or {})
        config.setdefault("assets", {})
        config.setdefault("scene_groups", [])
        config.setdefault("execution_history", [])
        config.setdefault("tts_fallback_enabled", True)
        config.setdefault("tts_fallback_voices", ["xiaoxiao", "yunxi"])
        config.setdefault("i2v_fallback_to_static", True)
        audio_cfg = config.get("audio_config", {}) or {}
        if not isinstance(audio_cfg, dict):
            audio_cfg = {}
        audio_cfg.setdefault("sample_rate", 48000)
        audio_cfg.setdefault("lufs_target", -16.0)
        audio_cfg.setdefault("true_peak_db", -1.5)
        audio_cfg.setdefault("limiter_ceiling", 0.95)
        config["audio_config"] = audio_cfg
        asr_cfg = config.get("asr_config", {}) or {}
        if not isinstance(asr_cfg, dict):
            asr_cfg = {}
        asr_cfg.setdefault("provider", "vibevoice")
        asr_cfg.setdefault("source_audio", "final")
        asr_cfg.setdefault("audio_path", "")
        asr_cfg.setdefault("max_chars_per_line", 24)
        asr_cfg.setdefault("write_scene_scripts", False)
        vv = asr_cfg.get("vibevoice", {}) or {}
        if not isinstance(vv, dict):
            vv = {}
        vv.setdefault("mode", "service")
        vv.setdefault("service_url", "")
        vv.setdefault("command", "")
        vv.setdefault("hotwords", [])
        asr_cfg["vibevoice"] = vv
        config["asr_config"] = asr_cfg
        diff_state = config.get("subtitle_diff_state", {}) or {}
        if not isinstance(diff_state, dict):
            diff_state = {}
        diff_state.setdefault("rows", [])
        diff_state.setdefault("confirmed_keys", [])
        diff_state.setdefault("pending_only", False)
        diff_state.setdefault("updated_at", "")
        if not isinstance(diff_state.get("rows"), list):
            diff_state["rows"] = []
        if not isinstance(diff_state.get("confirmed_keys"), list):
            diff_state["confirmed_keys"] = []
        config["subtitle_diff_state"] = diff_state
        config.setdefault("last_render_scene_signatures", [])
        config.setdefault("last_rendered_at", "")
        config.setdefault("import_issues", [])
        config.setdefault("project_versions", [])
        # Kept separate from legacy scenes/timeline until the storyboard phase
        # creates an explicit mapping between the two representations.
        from services.story_video_schema import normalize_story_video_config
        config["story_video"] = normalize_story_video_config(config.get("story_video"))
        history = config.get("history", {}) or {}
        if not isinstance(history, dict):
            history = {}
        history.setdefault("undo", [])
        history.setdefault("redo", [])
        config["history"] = history
        timeline = config.get("timeline", {}) or {}

        default = _default_timeline()
        for track_key in ("video_tracks", "audio_tracks", "subtitle_tracks"):
            current = timeline.get(track_key)
            if not isinstance(current, list) or len(current) == 0:
                timeline[track_key] = default[track_key]

        for track in timeline.get("video_tracks", []):
            track.setdefault("id", f"v_{uuid.uuid4().hex[:6]}")
            track.setdefault("clips", [])
        for track in timeline.get("audio_tracks", []):
            track.setdefault("id", f"a_{uuid.uuid4().hex[:6]}")
            track.setdefault("kind", "narration")
            track.setdefault("clips", [])
        for track in timeline.get("subtitle_tracks", []):
            track.setdefault("id", f"s_{uuid.uuid4().hex[:6]}")
            track.setdefault("kind", "karaoke")
            track.setdefault("items", [])

        config["timeline"] = timeline
        return config

    def _snapshot_state(self, config: Dict) -> Dict:
        snapshot_fields = {
            "assets": copy.deepcopy(config.get("assets", {})),
            "timeline": copy.deepcopy(config.get("timeline", _default_timeline())),
            "scene_groups": copy.deepcopy(config.get("scene_groups", [])),
            "import_issues": copy.deepcopy(config.get("import_issues", [])),
            "project_versions": copy.deepcopy(config.get("project_versions", [])),
            "scenes": copy.deepcopy(config.get("scenes", [])),
            "template_refs": copy.deepcopy(config.get("template_refs", {})),
            "template_overrides": copy.deepcopy(config.get("template_overrides", {})),
            "bgm_path": config.get("bgm_path", ""),
            "bgm_volume": config.get("bgm_volume", 0.15),
            "ducking_config": copy.deepcopy(config.get("ducking_config", {})),
            "asr_config": copy.deepcopy(config.get("asr_config", {})),
            "subtitle_diff_state": copy.deepcopy(config.get("subtitle_diff_state", {})),
            "story_video": copy.deepcopy(config.get("story_video", {})),
        }
        return snapshot_fields

    def _restore_state(self, config: Dict, state: Dict) -> Dict:
        restored = copy.deepcopy(config)
        for key in (
            "assets",
            "timeline",
            "scene_groups",
            "import_issues",
            "project_versions",
            "scenes",
            "template_refs",
            "template_overrides",
            "bgm_path",
            "bgm_volume",
            "ducking_config",
            "asr_config",
            "subtitle_diff_state",
            "story_video",
        ):
            if key in state:
                restored[key] = copy.deepcopy(state[key])
        return self._ensure_project_schema(restored)
