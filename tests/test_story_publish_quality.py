import json

from services import story_publish


def _project():
    return {"story_video": {"source": {"title": "雨天的车站", "copy": "一个温暖的故事。"}, "visual": {"style_preset_id": "warm_picture_book"}}}


def test_publish_inspection_requires_technical_and_quality_checks(tmp_path, monkeypatch):
    final_path = tmp_path / "story_final_1080p.mp4"
    final_path.write_bytes(b"video")
    (tmp_path / "story_final_quality_report.json").write_text(json.dumps({"passed": True}), encoding="utf-8")
    monkeypatch.setattr(
        story_publish,
        "probe_media",
        lambda path: {
            "format": {"duration": "32.4"},
            "streams": [
                {"codec_type": "video", "codec_name": "h264", "width": 1080, "height": 1920, "avg_frame_rate": "30/1"},
                {"codec_type": "audio", "codec_name": "aac"},
            ],
        },
    )
    inspected = story_publish.inspect_story_publish(_project(), str(final_path))
    assert inspected["ready"] is True
    assert inspected["technical"] == {"width": 1080, "height": 1920, "fps": 30.0, "video_codec": "h264", "audio_codec": "aac"}


def test_publish_inspection_blocks_bad_release_metadata(tmp_path, monkeypatch):
    final_path = tmp_path / "story_final_1080p.mp4"
    final_path.write_bytes(b"video")
    monkeypatch.setattr(
        story_publish,
        "probe_media",
        lambda path: {"format": {"duration": "12"}, "streams": [{"codec_type": "video", "codec_name": "vp9", "width": 720, "height": 1280, "avg_frame_rate": "12/1"}]},
    )
    inspected = story_publish.inspect_story_publish(_project(), str(final_path))
    assert inspected["ready"] is False
    assert inspected["checks"]["vertical_resolution_ok"] is False
    assert inspected["checks"]["audio_stream_ok"] is False
    assert inspected["checks"]["quality_report_ready"] is False
