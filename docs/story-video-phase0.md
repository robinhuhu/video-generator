# 文案转分镜短视频：阶段 0 技术基线

## 目标

在既有 Flask + FFmpeg 视频生成器上，为“文案 → 分镜图片 → 可编辑素材 → 短视频”建立稳定的数据契约和 API 边界。本阶段不调用图片模型、不渲染新的视频模板，也不改动现有 `scenes`、`timeline` 和导出流程。

## 现有能力与复用方式

| 现有模块 | 阶段 0 结论 | 后续用途 |
| --- | --- | --- |
| `ProjectManager` | 保持 JSON 项目存储方式 | 承载 `story_video` 配置域，保留无数据库 MVP 路径 |
| `routes/scenes.py` | 不改动接口 | 阶段 1 将 AI 分镜映射为兼容的 scene |
| `routes/timeline.py` | 不改动接口 | 阶段 3 将确认图片同步为视频轨片段 |
| `services/video_engine.py` | 保持 FFmpeg 成片能力 | 阶段 4 接入静态图运镜、字幕和音频 |
| TTS/字幕/剪映草稿 | 不改动接口 | 阶段 5 作为配音、字幕和交付能力复用 |

## 项目数据契约

每个项目新增顶层 `story_video`。它独立于已有 `scenes` 与 `timeline`，从而不会破坏旧项目；旧项目在读取时自动迁移到默认值。

```json
{
  "schema_version": 1,
  "workflow_stage": "draft",
  "source": {
    "title": "",
    "copy": "",
    "platform": "douyin",
    "target_duration_sec": 60,
    "ratio": "9:16",
    "resolution": [1080, 1920],
    "fps": 30
  },
  "visual": {
    "style_preset_id": "handdrawn_diary",
    "character_profiles": [],
    "reference_asset_ids": []
  },
  "storyboard": {"version": 0, "scene_ids": []},
  "render": {"template_id": "story_default"},
  "jobs": []
}
```

`storyboard.scene_ids` 只保存未来新增分镜的稳定 ID；阶段 1 将承担与旧 `scenes` 数组之间的映射，避免以数组下标作为长期标识。

## API（阶段 0）

| Method | Path | 用途 |
| --- | --- | --- |
| GET | `/api/story-video/meta` | 读取支持的风格、比例、平台、工作流阶段和当前能力开关 |
| GET | `/api/projects/:id/story-video` | 读取项目的文案短视频配置 |
| PUT | `/api/projects/:id/story-video` | 局部更新配置并自动生成可撤销快照 |

更新接口验证比例、分辨率、时长、风格、工作流阶段和资源 ID 的基本合法性。它只接受配置，不接受或触发图片模型 API Key。

## 后续阶段接口边界

- 阶段 1：`/storyboard/plan`，只生成/编辑分镜计划；确认前不生成图片。
- 阶段 2：`/image-jobs` 与 `/assets`，异步生成、版本选择、上传、替换和失败重试。
- 阶段 3：`/scene-editor`，保存非破坏性的裁剪、位移、缩放、焦点与字幕编辑参数。
- 阶段 4：`/render-jobs`，提供预览与正式渲染，复用已有队列和 FFmpeg 输出。
- 阶段 5：复用现有 TTS、字幕、BGM、质检和剪映草稿导出。

## 目录职责

```text
services/story_video_schema.py  数据契约、默认值、校验与风格元数据
routes/story_video.py           文案转视频工作流配置 API
projects/<id>/config.json       项目持久化；当前 MVP 不引入数据库
```

当需要多用户、跨设备访问和并发 Worker 时，再将该配置迁移到 PostgreSQL，并保留 JSON manifest 的导入导出能力。
