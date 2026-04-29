import os
import sys
import zipfile
from pathlib import Path

import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from services.jianying_draft import export_jianying_draft, JIANYING_AVAILABLE


@pytest.mark.skipif(not JIANYING_AVAILABLE, reason="pyJianYingDraft not installed")
def test_export_jianying_draft_creates_zip(tmp_path):
    image_path = tmp_path / "cover.png"
    Image.new("RGB", (1080, 1920), (32, 48, 64)).save(image_path)

    scenes = [
        {
            "image": str(image_path),
            "duration": 3.0,
            "script": "第一幕测试字幕",
            "transition": "fade",
            "transition_duration": 0.5,
        }
    ]
    config = {
        "resolution": [1080, 1920],
        "fps": 30,
        "font_size": 56,
        "subtitle_style": "impact",
        "bgm_volume": 0.15,
    }

    result = export_jianying_draft(
        project_id="test_project",
        project_name="unit_test",
        project_output_dir=str(tmp_path / "output"),
        scenes=scenes,
        subtitle_events=[],
        config=config,
        bgm_path="",
    )

    assert os.path.isdir(result["draft_dir"])
    assert os.path.isfile(result["zip_path"])
    assert result["manifest"]["scene_count"] == 1
    assert result["manifest"]["subtitle_count"] == 1

    with zipfile.ZipFile(result["zip_path"], "r") as zf:
        names = set(zf.namelist())
        assert any(name.endswith("draft_content.json") for name in names)
        assert any(name.endswith("video_generator_manifest.json") for name in names)
