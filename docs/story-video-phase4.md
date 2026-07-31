# 文案转分镜短视频：阶段 4

阶段 4 复用既有 FFmpeg 渲染队列、缓存、取消、重试按钮和质量检查，新增故事视频的独立输出通道，避免预览覆盖正式成片。

## 渲染模式

| 模式 | 输出 | 配置 |
| --- | --- | --- |
| 快速预览 | `output/story_preview_720p.mp4` | 720×1280、draft 编码档、默认静音 |
| 正式渲染 | `output/story_final_1080p.mp4` | 1080×1920、publish 编码档、默认静音 |

旁白和字幕在故事渲染工作台中默认关闭，符合先确认画面再进入后期的流程；可显式勾选后复用已有 TTS 与字幕能力。

## API

| Method | Path | 说明 |
| --- | --- | --- |
| POST | `/api/projects/:id/story-video/render` | 提交 `preview` 或 `final` 渲染任务 |
| GET | `/api/projects/:id/story-video/render/status` | 获取共享队列状态和两个故事输出的可用性 |
| GET | `/api/projects/:id/story-video/render/:mode/download` | 下载预览或正式成片 |

取消任务继续使用通用接口 `/api/projects/:id/generate/cancel`。重新点击预览或正式渲染即为安全重试；场景缓存会复用未变化的镜头，图片编辑参数变化会使相应片段失效并重渲。

## 输出与缓存

故事渲染通过 `output_variant` 传入共享 Worker。预览在合成完成后转码为 720×1280；正式版保留原始 1080×1920。`image_transform`、候选图片选择和分镜内容均在缓存签名内，因此预览和正式版与编辑器状态一致。
