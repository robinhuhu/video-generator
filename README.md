# Video Generator (VideoForge)

A local-first short-video generation tool for image-to-video workflows, script narration, subtitles, timeline editing, and export.

## 中文说明

这是一个本地优先（local-first）的视频生成工具，适合“图文转视频 / 分镜脚本转视频”的工作流。  
你可以在网页中完成分镜编辑、配音、字幕、时间轴调整、质检修复和最终导出。

### 主要功能（中文）

- 批量导入分镜文本，并自动匹配本地图片素材。
- 支持 TTS 配音、字幕生成、字幕重排与一键质检修复。
- 支持 I2V 候选工作流、失败回退策略与质量检查。
- 支持时间轴字幕编辑、A/B 试听、导出成片与剪映草稿。

### 快速开始（中文）

1. 安装依赖：`pip install -r requirements.txt`
2. 启动服务：`python app.py`
3. 打开浏览器访问：`http://127.0.0.1:5000`

### 开源分享注意事项（中文）

- 仓库已默认忽略运行产物（`projects/**/output`、音视频缓存、临时目录等）。
- 本地 `FFmpeg` 二进制默认不入库（`bin/` 已忽略）。
- 字体/BGM 二进制默认不入库，仅保留说明文件（`resource/*/README.md`）。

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
