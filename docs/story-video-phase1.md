# 文案转分镜短视频：阶段 1

阶段 1 提供本地、无需 API Key 的“文案 → 可编辑分镜”闭环。它不会生成图片；用户确认分镜后，阶段 2 才会将 `visual_prompt` 提交给可配置的图片生成服务。

## 用户流程

1. 在网页“文案转分镜”工作台输入标题、目标时长、风格和文案。
2. 点击“生成分镜草案”。规划器按自然句子切分，过长句在逗号等自然停顿处分镜。
3. 逐镜编辑画面字幕、旁白、图片提示词和时长；可以调整顺序或删除。
4. 点击“确认并写入分镜”。系统将分镜保存到项目、同步到既有时间线，并保留同 ID 分镜已关联的图片或 I2V 候选。

## API

| Method | Path | 说明 |
| --- | --- | --- |
| POST | `/api/projects/:id/story-video/storyboard/plan` | 只生成草案，不写入项目 |
| POST | `/api/projects/:id/story-video/storyboard/apply` | 保存草案并同步时间线 |
| GET | `/api/projects/:id/story-video/storyboard` | 导出可编辑的分镜 JSON |
| POST | `/api/projects/:id/story-video/storyboard/import` | 导入分镜 JSON |

## 分镜字段

- `id`：稳定的分镜 ID。阶段 2、3 依赖它保留已生成图片和编辑参数。
- `caption`：画面字幕，同时映射到既有 `scene.script`。
- `narration`：后续 TTS 的独立旁白文本。
- `visual_prompt`：后续图片模型的提示词；阶段 1 可人工修改。
- `duration`：建议时长，范围为 1.5～20 秒。

当前规划器是 `local_rule_based_v1`，用来保证离线可用与可测试性。阶段 2 可在不改变 API 和数据结构的情况下新增 LLM 规划器。
