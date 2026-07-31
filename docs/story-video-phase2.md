# 文案转分镜短视频：阶段 2

阶段 2 增加“图片候选版本”而非直接覆盖分镜图片。每一张生成图或上传图都保留在 `scene.image_candidates`，只有用户显式选择候选后才会写入 `scene.image` 并同步时间线。

## 当前提供方

| ID | 用途 |
| --- | --- |
| `demo_placeholder` | 本地生成带明显 `DEMO IMAGE` 标识的占位图，用于验证完整素材流程；不是 AI 成图。 |
| `remote_http` | 对接自建或第三方图片服务。请求发送 `prompt`、`n`、`size`、`scene_id`，响应需返回 `images` 或 `data` 数组，数组项支持 `b64_json`、`base64`、`image_base64`、`url` 或 `image_url`。 |

`remote_http` 的 API Key 只随当前后台任务保存在内存中，不进入 `projects/<id>/config.json`、分镜导出 JSON 或日志。

## API

| Method | Path | 说明 |
| --- | --- | --- |
| GET | `/api/story-video/image-providers` | 获取当前提供方能力 |
| POST | `/api/projects/:id/story-video/image-jobs` | 提交批量候选图任务，返回 `202` |
| GET | `/api/projects/:id/story-video/image-jobs` | 查询历史图片任务 |
| GET | `/api/projects/:id/story-video/image-jobs/:jobId` | 轮询任务进度与失败分镜 |
| POST | `/api/projects/:id/story-video/scenes/:sceneId/image/select` | 选择候选图并同步时间线 |
| POST | `/api/projects/:id/story-video/scenes/:sceneId/image/upload` | 上传并直接选中一张人工图片 |

## 下一阶段衔接

阶段 3 将在候选图之上保存非破坏性编辑参数（裁剪、缩放、位移、焦点、滤镜），并把这些参数用于预览与最终渲染。
