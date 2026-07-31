"""Asynchronous image candidate generation for story-video scenes."""
from __future__ import annotations

import base64
import io
import os
import threading
import uuid
from datetime import datetime
from typing import Any, Dict, List

import requests
from PIL import Image, ImageDraw
from services.story_image_prompt import build_story_image_prompt
from services.story_video_schema import normalize_story_video_config, validate_story_video_patch


PROVIDERS = [
    {
        "id": "demo_placeholder",
        "name": "演示占位图（本地）",
        "description": "用于验证分镜与选图流程，不是 AI 生成图片。",
        "requires_endpoint": False,
        "requires_api_key": False,
    },
    {
        "id": "remote_http",
        "name": "自定义图片服务（HTTP）",
        "description": "对接自建或第三方图片生成服务；密钥只保留在当前任务内存中。",
        "requires_endpoint": True,
        "requires_api_key": False,
    },
    {
        "id": "openai_images",
        "name": "OpenAI GPT Image 2",
        "description": "使用 GPT Image 2 生成竖版插画；API Key 仅用于本次后台任务。",
        "requires_endpoint": False,
        "requires_api_key": True,
        "default_model": "gpt-image-2",
        "supports_reference_images": False,
    },
]


class ImageGenerationError(ValueError):
    pass


def provider_meta() -> List[Dict[str, Any]]:
    return PROVIDERS


def _safe_id(value: str) -> str:
    return "".join(ch for ch in str(value) if ch.isalnum() or ch in {"_", "-"})[:80] or "scene"


def _write_demo_image(path: str, scene_number: int, candidate_number: int) -> None:
    width, height = 768, 1365
    color_sets = [(42, 65, 115), (117, 74, 128), (29, 105, 98), (128, 92, 42)]
    primary = color_sets[(scene_number + candidate_number) % len(color_sets)]
    image = Image.new("RGB", (width, height), primary)
    draw = ImageDraw.Draw(image)
    for step in range(9):
        inset = 35 + step * 38
        alpha = max(0, 120 - step * 12)
        shade = tuple(min(255, value + alpha) for value in primary)
        draw.rounded_rectangle((inset, inset + 80, width - inset, height - inset), radius=38, outline=shade, width=5)
    draw.rounded_rectangle((68, 110, width - 68, 325), radius=28, fill=(255, 255, 255))
    draw.text((105, 155), "DEMO IMAGE", fill=primary, font=None)
    draw.text((105, 205), f"Scene {scene_number:02d} / Candidate {candidate_number}", fill=(45, 45, 55), font=None)
    draw.text((105, 255), "Replace this with your image model output", fill=(90, 90, 100), font=None)
    image.save(path, "PNG", optimize=True)


def _decode_remote_response(response: requests.Response) -> List[bytes]:
    try:
        payload = response.json()
    except ValueError as exc:
        raise ImageGenerationError("图片服务未返回 JSON") from exc
    items = payload.get("images") or payload.get("data") or []
    if not isinstance(items, list) or not items:
        raise ImageGenerationError("图片服务响应中没有 images/data")
    files = []
    for item in items:
        if not isinstance(item, dict):
            continue
        encoded = item.get("b64_json") or item.get("base64") or item.get("image_base64")
        if encoded:
            try:
                files.append(base64.b64decode(encoded))
                continue
            except (ValueError, TypeError):
                raise ImageGenerationError("图片服务返回的 base64 无效")
        url = item.get("url") or item.get("image_url")
        if url:
            asset_response = requests.get(str(url), timeout=90)
            asset_response.raise_for_status()
            files.append(asset_response.content)
    if not files:
        raise ImageGenerationError("图片服务响应中没有可下载的图片")
    return files


def _reference_images(project: Dict[str, Any], reference_asset_ids: List[str]) -> List[Dict[str, str]]:
    """Expose selected project assets as small data payloads to capable providers.

    Absolute local paths are never transmitted to a remote provider.
    """
    assets = project.get("assets", {}) or {}
    result: List[Dict[str, str]] = []
    for asset_id in reference_asset_ids[:3]:
        asset = assets.get(asset_id, {}) if isinstance(assets, dict) else {}
        path = str(asset.get("path", "")) if isinstance(asset, dict) else ""
        if not path or not os.path.isfile(path) or os.path.getsize(path) > 2 * 1024 * 1024:
            continue
        try:
            with open(path, "rb") as file:
                encoded = base64.b64encode(file.read()).decode("ascii")
            result.append({"asset_id": asset_id, "base64": encoded})
        except OSError:
            continue
    return result


class ImageJobManager:
    """A small in-process worker for local-first development.

    Provider secrets are intentionally kept only in ``_secrets`` and are not
    written into project JSON files.
    """

    def __init__(self):
        self._secrets: Dict[str, Dict[str, Any]] = {}
        self._threads: Dict[str, threading.Thread] = {}
        self._lock = threading.Lock()

    def start(self, pm, project_id: str, scene_ids: List[str], candidate_count: int, provider: str, provider_config: Dict[str, Any]) -> Dict[str, Any]:
        if provider not in {item["id"] for item in PROVIDERS}:
            raise ImageGenerationError("不支持的图片生成服务")
        if provider == "remote_http" and not str(provider_config.get("endpoint", "")).strip():
            raise ImageGenerationError("自定义图片服务需要 endpoint")
        if provider == "openai_images" and not str(provider_config.get("api_key", "")).strip():
            raise ImageGenerationError("OpenAI 图片服务需要 API Key")
        job_id = f"imgjob_{uuid.uuid4().hex[:10]}"
        job = {
            "id": job_id, "type": "image_generation", "status": "queued", "provider": provider,
            "scene_ids": scene_ids, "candidate_count": candidate_count, "completed_scenes": 0,
            "failed_scenes": [], "created_at": datetime.now().isoformat(), "updated_at": datetime.now().isoformat(),
        }
        self._update_job(pm, project_id, job_id, job, append=True)
        with self._lock:
            self._secrets[job_id] = dict(provider_config or {})
            thread = threading.Thread(target=self._run, args=(pm, project_id, job_id), daemon=True)
            self._threads[job_id] = thread
            thread.start()
        return job

    def _update_job(self, pm, project_id: str, job_id: str, patch: Dict[str, Any], append: bool = False) -> Dict[str, Any]:
        project = pm.get_project(project_id)
        if not project:
            raise ImageGenerationError("项目不存在")
        story_video = project.get("story_video", {}) or {}
        jobs = list(story_video.get("jobs", []) or [])
        if append:
            jobs.append(patch)
            job = patch
        else:
            job = next((item for item in jobs if item.get("id") == job_id), None)
            if not job:
                raise ImageGenerationError("图片任务不存在")
            job.update(patch)
        job["updated_at"] = datetime.now().isoformat()
        story_video["jobs"] = jobs[-100:]
        pm.update_project(project_id, {"story_video": story_video})
        return job

    def _run(self, pm, project_id: str, job_id: str) -> None:
        try:
            project = pm.get_project(project_id)
            job = next(item for item in project["story_video"].get("jobs", []) if item.get("id") == job_id)
            self._update_job(pm, project_id, job_id, {"status": "running", "started_at": datetime.now().isoformat()})
            secrets = self._secrets.get(job_id, {})
            scene_ids = job.get("scene_ids", [])
            for scene_number, scene_id in enumerate(scene_ids, start=1):
                try:
                    self._generate_for_scene(pm, project_id, job, scene_id, scene_number, secrets)
                    latest = pm.get_project(project_id)
                    latest_job = next(item for item in latest["story_video"].get("jobs", []) if item.get("id") == job_id)
                    self._update_job(pm, project_id, job_id, {"completed_scenes": int(latest_job.get("completed_scenes", 0)) + 1})
                except Exception as exc:  # Keep remaining scenes running when one provider request fails.
                    latest = pm.get_project(project_id)
                    latest_job = next(item for item in latest["story_video"].get("jobs", []) if item.get("id") == job_id)
                    failed = list(latest_job.get("failed_scenes", []) or [])
                    failed.append({"scene_id": scene_id, "error": str(exc)})
                    self._update_job(pm, project_id, job_id, {"failed_scenes": failed})
            latest = pm.get_project(project_id)
            latest_job = next(item for item in latest["story_video"].get("jobs", []) if item.get("id") == job_id)
            status = "completed" if not latest_job.get("failed_scenes") else "completed_with_errors"
            self._update_job(pm, project_id, job_id, {"status": status, "finished_at": datetime.now().isoformat()})
            # Candidate generation is finished; the next user decision is
            # reviewing/selecting pictures rather than waiting for a job.
            latest = pm.get_project(project_id)
            if latest:
                story_video = normalize_story_video_config(latest.get("story_video"))
                if story_video.get("workflow_stage") == "image_generation":
                    story_video["workflow_stage"] = "image_review"
                    pm.update_project(project_id, {"story_video": validate_story_video_patch(story_video)})
        except Exception as exc:
            try:
                self._update_job(pm, project_id, job_id, {"status": "failed", "error": str(exc), "finished_at": datetime.now().isoformat()})
            except Exception:
                pass
        finally:
            with self._lock:
                self._secrets.pop(job_id, None)
                self._threads.pop(job_id, None)

    def _generate_for_scene(self, pm, project_id: str, job: Dict[str, Any], scene_id: str, scene_number: int, config: Dict[str, Any]) -> None:
        project = pm.get_project(project_id)
        scenes = project.get("scenes", []) or []
        scene_index = next((index for index, scene in enumerate(scenes) if scene.get("story_scene_id") == scene_id), -1)
        if scene_index < 0:
            raise ImageGenerationError("分镜不存在")
        scene = scenes[scene_index]
        output_dir = os.path.join(pm.projects_dir, project_id, "images", "generated", _safe_id(job["id"]))
        os.makedirs(output_dir, exist_ok=True)
        count = int(job.get("candidate_count", 1))
        compiled = build_story_image_prompt(scene, project.get("story_video", {}) or {})
        files: List[bytes] = []
        if job["provider"] == "remote_http":
            headers = {"Content-Type": "application/json"}
            api_key = str(config.get("api_key", "")).strip()
            if api_key:
                headers["Authorization"] = f"Bearer {api_key}"
            payload = {
                "prompt": compiled["prompt"], "negative_prompt": compiled["negative_prompt"],
                "style_id": compiled["style_id"], "character_profiles": compiled["character_profiles"],
                "reference_images": _reference_images(project, compiled["reference_asset_ids"]),
                "n": count, "size": "1024x1536", "scene_id": scene_id,
            }
            response = requests.post(str(config["endpoint"]), json=payload, headers=headers, timeout=180)
            response.raise_for_status()
            files = _decode_remote_response(response)[:count]
        elif job["provider"] == "openai_images":
            headers = {"Content-Type": "application/json", "Authorization": f"Bearer {str(config['api_key']).strip()}"}
            payload = {
                "model": str(config.get("model", "gpt-image-2")).strip() or "gpt-image-2",
                "prompt": compiled["prompt"], "n": count, "size": "1024x1536",
            }
            quality = str(config.get("quality", "")).strip().lower()
            if quality in {"low", "medium", "high"}:
                payload["quality"] = quality
            response = requests.post("https://api.openai.com/v1/images/generations", json=payload, headers=headers, timeout=180)
            response.raise_for_status()
            files = _decode_remote_response(response)[:count]
        candidates = list(scene.get("image_candidates", []) or [])
        for candidate_number in range(1, count + 1):
            candidate_id = f"img_{uuid.uuid4().hex[:10]}"
            path = os.path.join(output_dir, f"{_safe_id(scene_id)}_{candidate_id}.png")
            if job["provider"] == "demo_placeholder":
                _write_demo_image(path, scene_number, candidate_number)
            else:
                content = files[candidate_number - 1] if candidate_number <= len(files) else None
                if not content:
                    break
                with open(path, "wb") as image_file:
                    image_file.write(content)
            candidates.append({
                "id": candidate_id, "path": path, "provider": job["provider"], "job_id": job["id"],
                "prompt": compiled["prompt"], "negative_prompt": compiled["negative_prompt"], "style_id": compiled["style_id"],
                "status": "ready", "created_at": datetime.now().isoformat(),
                "kind": "demo" if job["provider"] == "demo_placeholder" else "generated",
            })
        scene["image_candidates"] = candidates
        scenes[scene_index] = scene
        pm.update_project(project_id, {"scenes": scenes})


image_job_manager = ImageJobManager()
