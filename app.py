"""
视频生成工具 - Flask 主应用 (Entry Point)
"""
from flask import Flask, render_template

from routes import register_blueprints

# Re-export shared state and helpers for test compatibility
# Tests access these via importlib.import_module("app")
from routes.helpers import (
    pm,
    template_engine,
    generation_status,
    _build_scenes_from_timeline,
    _apply_timeline_audio_to_scenes,
    _timeline_subtitle_events,
    _sync_scenes_to_timeline,
    _quality_report_path,
    _resolve_font_preset,
    _resolve_subtitle_style,
    _auto_snapshot,
    _history_summary,
    _quality_score_from_checks,
    _changed_fields,
    _append_timeline_item,
    _find_timeline_item,
    _compute_video_track_end,
    _resolve_scene_selected_video,
    _normalize_intro_outro_vars,
    _resolve_asset_path,
    _scene_time_overlap,
    _ms_to_ass_time_local,
    _generate_timeline_subtitle_ass,
    _parse_storyboard,
    _split_storyboard_part,
    _extract_storyboard_options,
    _looks_like_storyboard_image_ref,
    _is_text_card_ref,
    _scan_image_dirs,
    _match_image,
    _suggest_image_candidates,
    _default_script_for_scene,
    _generate_video_worker,
    SUBTITLE_STYLE_PRESETS,
    FONT_PRESETS,
    STYLE_PACKS,
    SHORT_VIDEO_EFFECT_PRESETS,
)

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 50 * 1024 * 1024  # 50MB

register_blueprints(app)


@app.route("/")
def index():
    return render_template("index.html")


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5555, debug=True)
