from services import video_engine


def test_uploaded_voiceover_audio_filter_applies_trim_gain_and_fades(tmp_path, monkeypatch):
    voiceover = tmp_path / "voiceover.mp3"
    voiceover.write_bytes(b"audio")
    captured = []
    monkeypatch.setattr(video_engine, "run_ffmpeg", lambda command: captured.append(command))

    video_engine._merge_audio_tracks(
        "ffmpeg",
        [{"duration": 8.0}],
        None,
        0.15,
        str(tmp_path / "mixed.m4a"),
        voiceover_path=str(voiceover),
        voiceover_offset_sec=0.5,
        voiceover_volume=1.25,
        voiceover_trim_start_sec=1.0,
        voiceover_trim_end_sec=5.0,
        voiceover_fade_in_sec=0.4,
        voiceover_fade_out_sec=0.8,
    )

    assert len(captured) == 1
    filter_graph = captured[0][captured[0].index("-filter_complex") + 1]
    assert "atrim=start=1.0:end=5.0" in filter_graph
    assert "afade=t=in:st=0:d=0.4" in filter_graph
    assert "afade=t=out:st=3.2:d=0.8" in filter_graph
    assert "adelay=500|500" in filter_graph
    assert "volume=1.25" in filter_graph
