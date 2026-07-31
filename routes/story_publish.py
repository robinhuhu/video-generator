"""Douyin-oriented publish package routes for story videos."""
import os

from flask import Blueprint, jsonify, send_file

# template_engine is imported for the shared route test fixture convention.
from routes.helpers import pm, template_engine
from services.story_publish import build_story_publish_package, inspect_story_publish


story_publish_bp = Blueprint("story_publish", __name__)


@story_publish_bp.route("/api/projects/<project_id>/story-video/publish-package", methods=["GET"])
def inspect_publish_package(project_id):
    project = pm.get_project(project_id)
    if not project:
        return jsonify({"error": "Project not found"}), 404
    return jsonify({"ok": True, "publish": inspect_story_publish(project, pm.get_story_final_output_path(project_id))})


@story_publish_bp.route("/api/projects/<project_id>/story-video/publish-package", methods=["POST"])
def build_publish_package(project_id):
    project = pm.get_project(project_id)
    if not project:
        return jsonify({"error": "Project not found"}), 404
    try:
        result = build_story_publish_package(project, pm.get_story_final_output_path(project_id), os.path.join(pm.projects_dir, project_id, "output"))
    except (ValueError, RuntimeError, FileNotFoundError) as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify({"ok": True, "publish": result, "download_url": f"/api/projects/{project_id}/story-video/publish-package/download"})


@story_publish_bp.route("/api/projects/<project_id>/story-video/publish-package/download", methods=["GET"])
def download_publish_package(project_id):
    if not pm.get_project(project_id):
        return jsonify({"error": "Project not found"}), 404
    zip_path = os.path.join(pm.projects_dir, project_id, "output", "story_publish_package.zip")
    if not os.path.isfile(zip_path):
        return jsonify({"error": "发布包尚未生成"}), 404
    return send_file(zip_path, mimetype="application/zip", as_attachment=True, download_name=f"story_publish_{project_id}.zip")
