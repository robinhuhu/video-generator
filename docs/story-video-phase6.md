# 文案转分镜短视频：阶段 6

阶段 6 面向抖音发布交付，新增“发布包”而不是让创作者自行整理成片与文案。

完成 1080P 正式渲染后，在故事工作台点击“生成发布包”。系统会：

- 复制正式竖版成片；
- 从成片开头提取 `cover.jpg`；
- 从项目文案生成 `发布文案.txt`（标题、摘要与话题建议）；
- 打包为 ZIP，方便直接传到手机或交给运营同事。

接口：

| 方法 | 路径 | 用途 |
| --- | --- | --- |
| GET | `/api/projects/:id/story-video/publish-package` | 查看成片、标题与发布条件 |
| POST | `/api/projects/:id/story-video/publish-package` | 构建发布包 |
| GET | `/api/projects/:id/story-video/publish-package/download` | 下载 ZIP |

发布包存放在项目 `output/story_publish_package/`，ZIP 位于 `output/story_publish_package.zip`。内容包括 `story_final_1080p.mp4`、`cover.jpg`、`发布文案.txt` 和构建清单。
