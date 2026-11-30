---
name: dev-harness-commands
description: Use when you need to standardize build, test, quick, bugfix, and full verification entry points for an existing client project without rewriting its toolchain
---

# dev-harness-commands

负责把已有客户端项目里的构建、测试和验证入口收敛成统一的 harness 命令约定。

## 适用场景

- 项目已经能构建或测试，但入口分散
- AI 不知道该跑哪个命令验证改动
- 同一个项目里存在多套脚本、多个构建方式或多平台命令
- 需要把项目映射成稳定的 `build / test / quick / bugfix / full` 五类入口

## 输入要求

至少需要以下输入：

- 目标仓库根目录
- 真实存在的构建文件、脚本文件或命令入口
- 当前项目的最小验证方式

若项目没有任何可执行命令，必须明确报缺，不得伪造命令。

## 按需平台指导

- 多平台、设备和 Variant 的映射格式见 [references/platform-command-mapping.md](references/platform-command-mapping.md)。
- Windows shell、原生工具链和控制台编码问题见 [references/windows-shell.md](references/windows-shell.md)。
- 仓库已有长时间运行的测试入口，且需要分段、暂停或续跑时，见[分段回归与证据复用](references/long-regression.md)。

这些 reference 只提供识别与记录方法，不能代替仓库证据。未加载相关平台时不要读取。

## 输出契约

除非用户明确要求英文，否则新建且未指定语言的文档默认使用简体中文；更新既有文档时沿用其主体语言。标题、表格、说明、验证结论和最终报告应使用中国开发团队常用的自然中文，不做生硬逐字翻译。路径、命令、代码符号、API、协议、产品名、必要缩写和以下内部字段或枚举保持原样；首次出现且容易误解时，可补充简短中文解释。此规则只约束本次新建或更新的内容，不借机翻译无关正文。

新建或整理人工确认区时，使用一个 `## 已确认命令（人工维护）` 二级标题与顶层 Markdown 表格，至少包含 `用途 / 命令 / 状态` 列。命令单元格只放一段行内代码；说明、条件和证据使用独立列或表外文字。状态使用 `candidate / confirmed / missing`，不会因为位于“已确认命令”标题下就自动获得执行资格。

多平台、多设备或多 Variant 项目可以增加记录，但须能由 Platform / Variant 唯一选择。既有单值字段继续供人工工作流读取；交给 Runtime 自动执行前，将本次所需且有证据的入口整理为表格，不根据旧列表标题或自动识别结果批量确认命令。保留原条件、证据与编码格式，迁移不能借机扩大命令权限。

```markdown
| 用途 | 命令 | 状态 |
|---|---|---|
| test | `node --test` | confirmed |
| build | `Unknown` | missing |
```

这里的 `node --test` 仅为格式示例，不能替代目标仓库证据。当前 Runtime 声明要求每个用途唯一、命令从仓库根运行，并至少有一个 `test / quick / bugfix / full` 用途；它不会按额外的平台列选择重复用途。自动执行使用 literal argv，不执行 `source`、环境赋值、管道、重定向、`&&` 或 shell 展开；需要这些条件时，先记录仓库已有且等价的独立入口，并确认 Adapter 的工具链和依赖可用，无法确认则保留缺口。

每条命令记录至少包含：

- **用途（Purpose）**：`build / test / quick / bugfix / full`
- **命令（Command）**：真实可执行入口，缺失时为 `Missing`，不适用时为 `N/A`
- **工作目录（WorkingDirectory）**：仓库相对工作目录
- **平台 / 构建变体（Platform / Variant）**：适用平台和构建 Variant；简单项目可省略
- **前置条件（Preconditions）**：工具链、依赖、凭据等前置条件
- **设备要求（DeviceRequirement）**：`none / device-required / manual-only`
- **终端 / 环境（Shell / Environment）**：仅在确有要求时记录
- **证据（Evidence）**：真实文件、配置或成功执行证据
- **状态（Status）**：`candidate / confirmed / missing`

兼容的单值字段仍为 **BuildCommand**、**TestCommand**、**QuickCommand**、**BugfixCommand** 和 **FullCommand**；同时报告 **MissingCommands**。它们不替代表格形式的 Runtime 执行契约。

## 统一命名约定

`harness:build`、`harness:test`、`harness:quick`、`harness:bugfix`、`harness:full` 是稳定语义层，不要求项目重写工具链或采用统一脚本语法。平台标签不能替代 `DeviceRequirement`，打包、签名和发布链不能冒充本地 `full`。

## 顺序化步骤

1. 扫描真实构建入口、测试入口和本地脚本
2. 判断哪些命令可以安全映射为 `build / test / quick / bugfix / full`
3. 把映射结果写入 `HARNESS.md` 的 `## 已确认命令（人工维护）`；不得写入 `harness.detected-commands` 托管候选块
4. 报告缺失项和不可自动推断项
5. 若命令不存在，只能标记 `Unknown`（未知）或 `Missing`（缺失），不得编造

刷新时，从 AGENTS、CONTRIBUTING、当前任务及其引用的专项规范查找“每次提交”“UI 收尾”“合并”“发布”等验证触发条件，与 HARNESS 逐条比较同一阶段的要求。发布时另有全量门禁、日常开发只需专项，两者可以同时成立。若同一阶段结论相反，列出双方的文件、章节、原条件与受影响命令。仓库已指定权威来源时遵循其决定，并把其他入口改为引用的建议交给对应文档维护者。归属仍不清楚时只标出有争议的触发条件，继续记录其余命令。维护映射本身不会触发执行。

## 缺口与停止条件

- 仓库不可访问、整体证据被截断或没有任何可识别的验证入口时，停止并报告全局缺口。
- 某条命令需要私有环境但无法验证时，仅将该记录保留为 `candidate` 并说明前置条件，不影响其他已确认记录。
- 无法判断 quick 与 full 的职责边界时，仅保持相应记录未确认；先保存可确认的 build/test/bugfix。
- 没有独立构建步骤时可将 build 记为 `N/A`；不存在的验证入口为 `Missing`。缺少构建不等于缺少所有验证能力。

单条记录的缺口不得升级为整个映射任务停止，也不得靠推断把它提升为 `confirmed`。下游根据当前任务实际需要的命令决定是否受阻。

## 交接边界

- 可作为 `dev-harness-context` 生成 `HARNESS.md` 后的补强能力
- 只维护人工确认命令；不得覆盖 Context 在托管块中生成的自动识别候选
- 为 auto-fix 内联 verify 阶段提供 build / test / quick / bugfix / full 的命令基础
- Codebase Audit 发现验证命令缺口时可路由到本 Skill，但 Audit 不得自行猜测或确认命令
- 不负责 UI 自动化
- 不负责直接改写项目 CI
