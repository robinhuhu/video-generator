# 文案转分镜短视频：阶段 3

阶段 3 为每个分镜图片增加非破坏性编辑。原始上传图或生成候选图不会被覆盖；编辑结果只保存到 `scene.image_transform`，可随时恢复默认值。

## 编辑参数

| 字段 | 范围 | 作用 |
| --- | --- | --- |
| `scale` | 0.5～3.0 | 放大/缩小，形成裁剪效果 |
| `position_x` / `position_y` | -100～100 | 横向与纵向画面位置 |
| `focus_x` / `focus_y` | 0～100 | 焦点位置，用于编辑器预览和后续运镜扩展 |
| `brightness` | -0.5～0.5 | 亮度 |
| `contrast` | 0.5～1.8 | 对比度 |
| `saturation` | 0～2.0 | 饱和度 |

网页编辑器展示 9:16 预览及安全区虚线。点击预览可设置焦点，并将该位置移向画面中心。

## API

| Method | Path | 说明 |
| --- | --- | --- |
| GET | `/api/projects/:id/story-video/scenes/:sceneId/image-transform` | 读取规范化的编辑参数 |
| PUT | `/api/projects/:id/story-video/scenes/:sceneId/image-transform` | 保存局部或完整编辑参数，并同步时间线 |

## 渲染保证

变换参数被写入时间线视频片段和素材元数据，同时加入 FFmpeg 场景缓存键。任何编辑都会使对应片段失效并按新的缩放、位置和滤镜重新渲染；未修改的片段仍可复用缓存。

项目 JSON 现使用原子替换写入，避免图片后台任务与前端轮询同时进行时出现半写入的配置文件。
