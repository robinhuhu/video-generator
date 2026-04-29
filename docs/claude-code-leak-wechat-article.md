# Claude Code 源码泄露后，我认真看了看：真正吓人的，不是“能写代码”，而是它已经像一套 AI 操作系统了

这两天，`instructkr/claude-code` 这个仓库在技术圈传得很快。

先把话说清楚，它不是 Anthropic 官方开源项目，更准确地说，它是一个基于 2026 年 3 月 31 日泄露事件整理出来的源码镜像。README 里写得很直白：Claude Code 的完整 TypeScript 源码，因为 npm 包里的 source map 暴露，被人顺藤摸瓜拿到了。

所以这篇不是在夸“官方终于开源”，也不是教大家围观八卦。我更感兴趣的是另一件事:

如果这份代码大体可信，那它等于把很多人一直在猜的事情，直接摊开了。

Claude Code 到底是不是一个“会调工具的大模型壳子”？

看完以后，我的答案很明确，不是。至少从这份代码暴露出来的结构看，它已经不是一个单点 agent 了，它更像一套围绕模型构建出来的 AI 开发操作系统，而且很多模块并不是点缀，是已经工程化落地的东西。

先说我看完最直观的感受。很多人以为这类产品的核心不过是三件事：接 API、读文件、跑命令。真去看目录结构，你会发现完全不是那个量级。仓库 README 里给的数据是大约 1900 个文件、50 多万行 TypeScript，运行时是 Bun，终端 UI 用 React + Ink。这里面当然有界面代码、有兼容层、有历史包袱，但整体规模已经说明一件事：这不是一个“prompt 工程项目”，它是个完整产品。

更重要的是，它把能力分层做得很明显。

最底下一层是 tool system。这个是我觉得最值得看的一层，因为它决定了模型到底能做什么。README 里列出来的工具已经很多了，除了大家熟悉的 Bash、Read、Write、Edit、Grep、Glob、WebFetch、WebSearch 这些基础工具，还有 `AgentTool`、`SkillTool`、`MCPTool`、`LSPTool`、`TaskCreateTool`、`SendMessageTool`、`TeamCreateTool`、`EnterPlanModeTool`、`EnterWorktreeTool`、`CronCreateTool` 这些更像“系统能力”的东西。

这意味着什么？

意味着 Claude Code 的设计目标，从一开始就不是“帮你改一行代码”，而是要让模型在一个受控环境里，像操作系统进程一样去调度能力。它能做文件编辑，也能开子 agent；能临时规划，也能切工作树；能接 MCP，也能做任务和团队级协作。你把这些拼起来看，它长得就不像一个聊天机器人，反而像一个把模型包在里面的执行框架。

这还不是最有意思的。

很多人平时能感知到的是 `/commit`、`/review` 这种斜杠命令，觉得那不过是几个快捷指令。可从代码结构看，command system 其实是产品层。README 里列了 `/commit`、`/review`、`/compact`、`/mcp`、`/config`、`/doctor`、`/memory`、`/skills`、`/tasks`、`/diff`、`/context`、`/resume`、`/share`、`/desktop`、`/mobile` 这些命令。它不是“会话里顺手加几个 slash command”，它是在认真把 agent 产品化。

你可以把它理解成，tools 是四肢，commands 是用户真正摸到的那层交互界面。模型不只是接一句自然语言然后硬解，它有一套明确的命令入口，有诊断模式，有恢复会话，有 memory 管理，有成本查看，有主题切换，甚至还有跨桌面端和移动端的 handoff。说白了，这种设计不是“模型驱动一切”，而是模型被塞进了一个成熟的 CLI 产品框架里。

我个人特别在意的一个信号，是 MCP 在这个系统里的位置。

MCP 现在很多产品都在喊，动不动就说“支持 MCP 生态”。但支持有两种，一种是外面插个转接头，能连就算支持；另一种是从系统架构里把 MCP 当成一等公民。Claude Code 这份代码更像后者。

一方面，README 把 `MCPTool` 单独列成核心工具，服务层里还有 `services/mcp/`。另一方面，`src/skills/loadSkillsDir.ts` 里直接引入了 `registerMCPSkillBuilders`，而 `src/skills/mcpSkillBuilders.ts` 做的事情更耐人寻味: 它不是简单“连接 MCP server”，而是在给 MCP 技能发现注册构建器。换句话说，MCP 在这里不只是一个远程函数调用接口，它还能被纳入 skill 体系，成为模型可调度的能力来源。

这件事很关键。

因为它说明官方思路并不是“本地工具一套，MCP 工具一套，分开用”，而是想把两者尽量揉到同一个能力编排框架里。对模型来说，最终看到的是一组可以被描述、被授权、被调用、被约束的能力；至于能力来自本地实现、插件、还是 MCP server，重要，但没那么重要。系统层做的就是把它们抹平。

再往上一层，是很多人嘴上常说、但其实没几家做得特别扎实的 skills。

这个部分我专门看了 `loadSkillsDir.ts` 和插件命令加载逻辑。一个挺有意思的细节是，skill 不是写死在程序里的魔法配置，它本质上是 Markdown 驱动的可复用工作流。代码里明确支持从不同来源加载 skills，比如用户设置、项目目录、策略设置、插件，甚至 MCP。skill 还可以带 frontmatter，定义 `allowed-tools`、`model`、`effort`、`hooks`、`context`、`agent`、`paths`、`shell` 这些元信息。

这就不是“提示词模板”那么简单了。

它已经接近一种声明式工作流格式。你写的不只是提示词，你写的是:

这个技能叫什么，
给谁用，
什么时候该用，
能动哪些工具，
是否允许模型调用，
需要什么执行上下文，
甚至能不能带 shell 注入和参数替换。

`createSkillCommand()` 那段逻辑尤其能说明问题。系统会把 skill 的目录注入为 `Base directory for this skill`，还会替换 `${CLAUDE_SKILL_DIR}`、`${CLAUDE_SESSION_ID}` 这样的变量。如果不是 MCP 来源的 skill，它甚至还能执行 prompt 里的 shell 片段。你可以把它理解成，skill 在 Claude Code 里并不是“写作风格包”，而是一个半结构化、可组合、可带执行语义的能力单元。

这也是为什么我越来越觉得，未来很多 AI 产品的竞争，不会只在模型本身，而是在这种“能力封装格式”上。谁能把 prompt、工具权限、上下文、变量、脚本、路径约束封成一种好用的技能单元，谁就更像平台。

再说插件。

很多人会把 plugins 和 skills 混在一起看，但从这份代码暴露出来的实现看，插件比 skills 更重，它是分发单元，skill 更像插件里的一个能力形态。

`src/utils/plugins/loadPluginCommands.ts` 里有一整套把 Markdown 文件转成命令或 skill 的逻辑。插件里的 Markdown 可以解析 frontmatter，抽 description，配置 allowed tools，处理参数替换，替换 `${CLAUDE_PLUGIN_ROOT}`、`${CLAUDE_PLUGIN_DATA}`、`${CLAUDE_SKILL_DIR}`、`${CLAUDE_SESSION_ID}` 这些变量，甚至还能把用户配置注入进去。目录里如果出现 `SKILL.md`，系统会把整个目录当成一个 skill 来处理，而不是普通命令文件。

这说明插件系统不是“安装一个 npm 包，注册几个 JS hook”那种思路，它很大一部分是内容驱动和约定驱动的。对生态开发者来说，门槛更低，但系统又没有因此变弱，反而更容易扩展。

更关键的一点在 `src/plugins/builtinPlugins.ts`。这份代码里直接写了 built-in plugin 的概念，而且定义得非常清楚：内置插件和 bundled skills 不一样，前者会出现在 `/plugin` UI 里，用户可以启用或禁用，还能提供多个组件，比如 skills、hooks、MCP servers。看到这里基本就能确定，Anthropic 内部并不是把 Claude Code 当成一个封闭黑盒，而是已经在按“平台 + 内建生态”的路子走。

说得再直白一点，skills 是招式，plugins 是装备包，MCP 是外接能力总线。它们不是同一层东西，但在 Claude Code 里明显已经被编排成一个体系了。

然后就是很多人最兴奋的那部分，多 agent。

这块最容易被拿去做营销，因为“多 agent 协同”听起来太好讲故事了。问题是很多产品所谓多 agent，本质上只是开几个并发请求，做个分工海报。Claude Code 暴露出来的实现，不太像这种样子。

README 里先列了 `AgentTool`、`SendMessageTool`、`TeamCreateTool`、`TeamDeleteTool`。再去看 `src/coordinator/coordinatorMode.ts`，里面的系统提示词已经把 coordinator 的职责写得很明白了：协调者负责帮助用户、指挥 worker 做研究、实现和验证、综合结果，再跟用户沟通；worker 不是拿来读个文件回报一下的，而是要承担 research、implementation、verification 这些明确阶段性的工作。

而且它不只是“允许开子 agent”，它连工作方法都写进系统提示词了，比如:

研究阶段尽量并行，
协调者自己必须先理解 worker 的结果，再写具体 prompt，
不要把“基于你的发现继续修”这种偷懒式理解外包给 worker，
验证要真的去证明代码能工作，而不是走个过场，
如果方向错了，要能中止 worker 再继续。

这个味道就非常像一个真正的 agent orchestration runtime，不像演示稿。

还有一个细节很有代表性。`getCoordinatorUserContext()` 会把 worker 能用的工具、可访问的 MCP server、甚至 scratchpad 目录，作为上下文交给协调模式。也就是说，这个系统不是单纯“多开几个 Claude 实例”，而是会认真管理不同 agent 的能力边界、共享知识方式和协作协议。

说白了，Anthropic 真正在做的，可能不是“让一个模型变聪明”，而是“让一组有边界、有工具、有上下文分工的模型工人可控地合作”。

这就引出另一个我觉得比多 agent 更重要的点：权限系统。

其实一个能跑 shell、读写文件、开子 agent、调用 MCP 的系统，如果权限没做好，根本没法大规模给真实开发者用。README 里专门提到 `src/hooks/toolPermission/` 会在每次工具调用时做权限检查，能弹确认，也能按不同 permission mode 自动处理，比如 `default`、`plan`、`auto`、`bypassPermissions` 这些。

这件事听起来没那么炫，但它其实最值钱。

因为它说明 Claude Code 的产品逻辑不是“先让模型能干再说”，而是“默认把危险动作装进一个权限容器里”。这也是为什么我一直觉得，真正能落地到生产环境的 agent 产品，最后拼的往往不是模型答得多像人，而是谁更懂授权、审计、隔离、回滚、恢复会话、限制作用域这些工程问题。

另外还有几个零碎信息，我觉得也很能说明官方到底在往哪走。

比如 bridge 系统。README 显示 `src/bridge/` 里专门有 VS Code、JetBrains 的双向通信桥，还有权限回调、JWT、session runner。这意味着 CLI 不是孤岛，它明显想和 IDE 形成一个统一会话层。

比如 memory。目录里有 `memdir/`，服务层有自动 memory 提取和团队 memory 同步，命令层也有 `/memory`。这说明“长期记忆”不是一句 marketing，而是已经分成了持久存储、自动抽取、团队同步这些子问题。

再比如 feature flags。代码里用了 Bun 的 `feature('...')` 做构建时裁剪，像 `VOICE_MODE`、`PROACTIVE`、`BRIDGE_MODE`、`AGENT_TRIGGERS` 这些标志都出现了。这个信息很有意思，因为它说明官方内部可能长期在灰度很多能力，只是普通用户未必看得到全貌。

所以，如果非要让我用一句话概括，这次泄露真正透露出的，不是“Claude Code 也会读写文件，也会调 bash”，这些大家早猜到了。

真正重要的是，Anthropic 已经把 Claude Code 做成了一套层次非常分明的系统:

底层是 tool runtime，
中间是 commands、skills、plugins、MCP、bridge、memory 这些能力组织层，
更上面是 coordinator 和 worker 的多 agent 协作框架，
外围再套权限、策略、feature flag、会话恢复这些工程护栏。

这就解释了为什么这类产品一旦做起来，迭代速度会非常快。因为它不是每次都重新造功能，而是在一个已经存在的操作系统里继续加设备、加协议、加工作流。

当然，也要泼一点冷水。

看到泄露代码，不等于看到全部真相。第一，这个仓库本身不是官方维护的，可信度虽然看起来不低，但仍然应该把它当成“高价值样本”，不是官方白皮书。第二，源码里出现的模块，不等于它们全部对外开放，也不等于所有能力都成熟上线了。第三，任何从泄露中获得的信息，讨论产品方向可以，拿去做不当用途就完全是另一回事了。

但即便把这些折扣都打上，我还是觉得这份代码足够说明一个趋势:

下一代 AI 编程产品，核心竞争力已经不只是模型，不只是上下文窗口，也不只是会不会调几个工具。

真正的竞争力，是能不能把工具系统、命令系统、技能系统、插件系统、MCP、权限、记忆、多 agent 协调这些东西，做成一个彼此咬合、彼此约束、还能持续扩展的平台。

Claude Code 现在露出来的轮廓，基本就是这个方向。

它最值得警惕的地方，不是“太聪明”。

而是它已经越来越像一个开发环境本身了。

---

参考链接：

- GitHub 仓库整理页：https://github.com/instructkr/claude-code
- 技能加载实现：https://raw.githubusercontent.com/instructkr/claude-code/main/src/skills/loadSkillsDir.ts
- MCP 技能构建注册：https://raw.githubusercontent.com/instructkr/claude-code/main/src/skills/mcpSkillBuilders.ts
- 插件命令加载实现：https://raw.githubusercontent.com/instructkr/claude-code/main/src/utils/plugins/loadPluginCommands.ts
- 内置插件注册实现：https://raw.githubusercontent.com/instructkr/claude-code/main/src/plugins/builtinPlugins.ts
- 多 agent 协调模式实现：https://raw.githubusercontent.com/instructkr/claude-code/main/src/coordinator/coordinatorMode.ts
