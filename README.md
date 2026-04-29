# Video Generator (VideoForge)

A local-first short-video generation tool for image-to-video workflows, script narration, subtitles, timeline editing, and export.

## What it does

- Batch import storyboard lines and auto-match local images.
- Generate narration (TTS), subtitles, and final rendered video.
- Supports I2V candidate workflow, fallback strategies, and quality checks.
- Includes timeline subtitle editor, reflow/QC repair, and A/B preview tools.
- Exports final video and Jianying draft assets.

## Project Structure

- `app.py`: Flask app entry.
- `routes/`: HTTP APIs (generation, projects, timeline, scenes, templates).
- `services/`: core engines (TTS, subtitles, render pipeline, quality gate, presets).
- `static/` and `templates/`: frontend UI.
- `template_presets/`: reusable presets.
- `scripts/`: utility scripts.
- `tests/`: API and service tests.
- `docs/`: product and implementation notes.

## Quick Start

1. Install dependencies:
   - `pip install -r requirements.txt`
2. Run server:
   - `python app.py`
3. Open in browser:
   - `http://127.0.0.1:5000`

## Notes for Open-Source Sharing

- Runtime artifacts (`projects/**/output`, media files, temp caches) are ignored.
- Local FFmpeg binaries under `bin/` are ignored by default.
- Fonts/BGM binaries are ignored; keep only metadata/readme under `resource/`.

## License

Please add your preferred open-source license before public release.
