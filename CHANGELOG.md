# CHANGELOG

[简体中文](CHANGELOG.md) | [English](CHANGELOG.en.md)

## Unreleased

## v1.14.0 — 2026-12-20

### Changed

- Context 在生成或刷新项目文档时复用有序文件清单，识别根目录构建标记时只检查该目录下的文件。

### Fixed

- Codebase Audit 对同一轮审计的写入加锁，避免并发保存时丢失任务进度。遇到 `lock busy` 时，等当前操作结束并核对进度后再重试。
- 按需安装只读取选中的 Skill 及其依赖。安装器先备齐文件再替换旧版，替换失败时尝试回滚。若回滚受阻，会保留备份并提示路径。
- 打包脚本先生成便携目录并校验版本 ZIP。构建或校验失败时，旧目录和旧 ZIP 保持原样。
- 修复 macOS 和 Linux 从 Git 检出后无法直接运行 `./install.sh` 和 `./release.sh` 的问题。

## v1.13.2 — 2026-11-30

### Fixed

- 修复 Codebase Audit 在含反斜杠转义的技术文档中扫描 Markdown 链接过慢的问题。审计交接预览现在会将转义的右方括号按字面处理，并列出仍需迁移的真实链接。

## v1.13.1 — 2026-11-30

### Fixed

- Codebase Audit 支持已完成审计的归档交接。下一轮接手固定入口前，可预览并保存旧轮正文和证据。
- Planning 增加历史编号与关闭链检查，重开任务可跨里程碑连续归档，并与 Runtime 0.1.3 的自动收口对齐。
- Docs 提供只读清理预览，列出文件归属、入链、可恢复性、已被替代的资料及可核实的临时副本。

## v1.13.0 — 2026-11-30

### Added

- 补齐用户指南、功能清单、版本与升级说明、进阶使用参考及贡献者文档的完整英文对照，并在中英文文档之间提供切换。
- Planning 随包提供 `check_plan.py`，只读检查未填模板、活跃任务链接、重复状态与就绪验收。看板摘要引用状态的维护位置。

### Changed

- 英文阅读路径链接到对应英文正文及章节；保留协议要求的原始结构标签，并明确历史记录与 Agent 内部契约的语言。
- Skill 安装与导出包含英文使用参考；版本 zip 增加英文变更日志，与包内英文安装说明互链。

### Fixed

- Context 按 Git 工作树收集证据，保留未提交源码并支持超限清单分页核对。终端建议优先取项目执行环境。
- 统一日常和收尾阶段的全量验证条件，补充长测试续跑、局部修复的保留项、工作区漂移恢复及仓库工单入口。
- 版本变更与部署回执触发功能清单的当前值核对。审计查询显示快照时间、基线与范围，结合后续修复记录判断剩余问题。

---

## v1.12.1 — 2026-11-09

### Changed

- 明确验证职责分工：Auto Fix 负责按实际影响选择验证范围，项目规范定义具体命令与必跑门禁，Context 的 AGENTS 模板仅保留简要默认约束；刷新预览发现人工规则将丢失时先跳过该文件。
- 明确修复和提交不自动授权构建部署包、发布或部署，避免为执行内嵌测试而调用发布打包入口。

### Fixed

- Auto Fix 不再将 strict 或共享基础设施分类直接映射为全仓回归；扩大到全仓须记录明确要求或覆盖不足的证据，所有档位均可复用有效验证，覆盖充分后停止追加或重复命令。
- 对齐 Planning、Commands 与 Runtime 的自动执行交接要求，提供任务声明参考；新建 HARNESS 使用带状态的命令表，候选命令不会自动获得执行资格，既有人工确认区保持原样。

---

## v1.12.0 — 2026-10-23

### Added

- Docs 增加首次全量盘点、日常增量同步和可反复执行的全量复核流程，记录基线与覆盖范围，保留功能 ID，明确待确认、已移除和未完成的处理规则。
- Auto Fix 增加绑定当前改动指纹的 `DocumentationCheck`，成功完成及提交前核对文档更新或无需更新的依据；旧成功运行缺少该检查时撤销过期完成结论并要求补验。

### Changed

- 功能清单模板和本仓库功能目录按使用场景组织，用普通语言说明用途、范围、限制与入口，工程 ID 和验证证据按需展开；保留原有 35 个功能 ID，新增功能盘点工作流项，当前开发版与发行范围分别统计。
- Planning 执行包在就绪前声明功能文档影响、必要写入范围和验收方式，完成前记录处理结果；影响产品支持的里程碑收口前全量复核功能清单。

---

## v1.11.8 — 2026-09-16

### Changed

- 版本 zip 改为分发可直接使用的 `skills/`，保留 Skill 所需的运行脚本、模板和参考资料，以及专用安装说明、VERSION 和 CHANGELOG。源码、源码安装器及仓库维护文档由对应版本的源码归档提供，不再重复打入 Skill 包；解压后直接复制 Skill 目录安装。
- 中英文 README 明确区分“源码＋脚本安装”和“dist 包直接复制安装”，补充宿主目录、单 Skill 依赖和升级说明；发布包回归验证完整资源、版本一致性及脱离源码仓库后的运行入口。

---

## v1.11.7 — 2026-09-16

### Added

- 增加 Context 文件安全与证据完整性、Audit 修复重验、Auto Fix 验证失效及提交恢复的回归测试。

### Changed

- Auto Fix 状态升级为 SchemaVersion 3，分离内容指纹与暂存状态，持久化验证依赖绑定和授权提交回执。旧状态撤销旧完成结论并要求重新验证、审查；已提交但没有可靠回执的旧运行需先核对提交，再建立新运行。
- Git Workflow 使用通用 TaskChangedFiles 与任务基线检查提交归属；Context 和 Git Workflow 复用既有 doc/ 或 docs/ 文档根。
- Commands 按记录保留未确认缺口；移动项目按具体设备需求执行可用测试；Audit 仅在用户明确要求时读取 LESSONS.md。

### Fixed

- Auto Fix 将新验证绑定当前内容，并在 final-verify、report 和 commit 重查完成门禁，拒绝过期验证、失败审查及失败验证。已知失败不能通过阶段切换、旧通过记录或 skipped 清除；客观跳过必须记录阻塞证据、替代验证和剩余风险，最终最多为 DONE_WITH_CONCERNS。
- Auto Fix 支持相同内容暂存、合法提交后恢复及提交回执写入前中断恢复；按 Git 有效权限位检查内容，显式权限位变化会使旧审查失效。
- Audit 的 resolved 必须关联真实历史确认记录，保留原问题依据，并提供新快照和通过的修复验证；渲染及完成前重新检查，后续漂移会撤销解决结论。
- Context 指纹覆盖 packages/ 工作区、隐藏工程配置及完整文件内容，拒绝引用快照未覆盖的证据；明确的 Unknown、低置信度和空列表不再被离线 Profile 填成事实。
- Context 刷新在写入前复核预览时的文件内容与身份，拒绝覆盖确认期间的用户修改。
- Planning 快照纳入既有 dirty 文件内容与索引指纹；同一任务重开后再次归档使用独立 closure 编号，并修正验证示例掩盖早期失败的问题。

### Security

- Context 初始化与刷新拒绝符号链接等非普通输出文件，缺失文件采用排他创建，阻止悬空软链接越界写入和创建竞争覆盖。

---

## v1.11.6 — 2026-09-08

### Fixed

- Audit 调用链要求逐条提供调用、调度或数据传递证据，将初始化等前置条件单独列出，避免把生命周期先后关系误写为连续调用。
- 跨模块复核增加未知入口与调用关系检查；未找到公开接口的上层调用时，明确验证边界，不推断业务自动触发，也不因此否定合法调用条件下已证实的接口缺陷。

---

## v1.11.5 — 2026-09-07

### Added

- Codebase Audit 新增 `batch`、`validate-outputs` 和 `render-output`，支持通过 UTF-8 JSON 文件或 stdin 批量登记证据、校验路径并生成紧凑审计文档。

### Changed

- Audit 新运行优先批量保存 Task、Finding 和文档元数据，自动生成导航与快照引用，减少重复手写 patch；旧单项命令和手写产物保持兼容。
- Audit 状态命令支持摘要返回，同次工作区校验复用 Git 身份检查，减少重复进程调用与上下文开销；跨模块复核仍为必经门禁。

### Fixed

- 结构化 Audit 运行完成前检查当前 Revision 已生成文档且内容未被外部修改；生成器保护既有手写产物，支持按文件原子替换与中断后重试。

---

## v1.11.4 — 2026-09-07

### Changed

- 发布 zip 现在包含仓库 `docs/` 使用与维护文档，同时排除内部 `docs/audit/` 工作产物。

### Fixed

- export 改为先在临时目录构建并原子替换，构建失败时保留上一份可用 bundle。
- Context 非交互 `refresh` 在未传入 `--force` 时保持纯预览，不再提前创建缺失文件；仓库证据被截断时拒绝复用可能过期的语义分析。
- Codebase Audit 允许当前运行更新既有审计输出，并在 task 或 Finding 变化后使旧的跨模块复核失效。
- Auto Fix 在 `final-verify` 后进入 report 或 commit 前重新校验工作区差异，拒绝使用过期验证证据。

---

## v1.11.3 — 2026-09-04

### Changed

- `dev-harness-planning` 新增 `🟢 待执行` 状态与执行包完整性门禁，输出可供新对话或外部执行工作流使用的模型无关计划产物，但不负责任务领取或执行编排。
- Planning 任务模板补充权威上下文、代码与测试入口、不变量、已确认决策和停止条件，使新对话无需继承规划聊天历史即可执行单个任务。

---

## v1.11.2 — 2026-08-31

### Added

- `dev-harness-auto-fix` 新增与授权模式正交的 `fast / standard / strict` 验证档位、两次风险评估、结构化验证计划和 SchemaVersion 2 状态契约。

### Changed

- Auto Fix 根据生产代码、测试、文档和共享基础设施的实际影响使证据失效；允许从已证明义务推导验证复用，并在差异未变化时用 hash 终检代替重复耗时命令。
- 独立审查改为按风险启用；只有审查基础设施不可用时才能降级自审，审查失败不得被覆盖。

### Fixed

- Auto Fix 状态写入按 `mkdir / create / fsync / replace` 阶段报告稳定错误；权限拒绝立即返回 `state_write_denied`，临时文件名冲突仅有限重试。

---

## v1.11.1 — 2026-08-25

### Changed

- `dev-harness-planning` 将 Dashboard 收敛为唯一活跃计划入口；任务文件只维护执行详情，既有 `TaskDetails.md` 迁移后仅保留兼容跳转，避免多份可变状态导致 AI 读取漂移。
- 领取、恢复、迁移和收口任务时增加临时规划快照与漂移门禁，核对 `HEAD`、Dashboard、任务路径、内容哈希和既有工作区变化后再继续。

---

## v1.11.0 — 2026-08-25

### Added

- `dev-harness-planning` 新增 `tasks/<Task-ID>.md` 活跃任务分片与 `archive/<milestone>/` 完成任务归档模板，使 AI 可以只加载当前任务详情。
- 大型旧版单体 `TaskDetails.md` 新增按需迁移参考，覆盖任务范围台账、状态回退、里程碑缺失、仓库级入站链接和移动后相对链接校验。

### Changed

- Planning 的 `TaskDetails.md` 收敛为活跃任务入口；单体详情超过 1,000 行、100 KB 或 20 个任务正文时，在继续追加前执行兼容迁移。
- 完成任务在记录最终验收证据后退出活跃索引；Dashboard 最多保留五项最近完成摘要，编辑过程继续由 Git 历史承担。
- 8 个 Skill 统一补充输出语言契约：用户未指定语言时，中文项目和新建文档默认使用自然简体中文；刷新既有文档时沿用主体语言。
- 面向读者的标题、表格、验证结论、最终报告、提交说明和发布文案优先采用中国开发团队常用表达；路径、命令、API、协议、必要缩写和内部枚举保持稳定。

---

## v1.10.0 — 2026-08-20

### Added

- `dev-harness-codebase-audit` 新增明确的 Engineering Audit Scope：面向用户拥有或明确授权的代码仓库，聚焦工程质量、行为正确性和跨模块一致性，并与 penetration testing / offensive security workflow 清晰分离。
- Codebase Audit 新增运行级 `output_language` 约定：默认生成自然中文审计文档，只有用户显式要求全英文时才生成英文文档；内部状态枚举保持稳定，中文仅作为显示层。

### Changed

- Codebase Audit 的运行时验证明确限定为本地、确定性、最小复现，围绕项目声明行为验证触发条件、状态变化、错误传播和高影响操作的实际结果。
- Finding 合并增加 identity gate：Candidate 默认独立保留，只有根因、职责归属、修复边界及单一修复效果均一致时才合并，并继续在 Cross-module Reconciliation 中完成端到端复核、矛盾处理和 Severity / Confidence 重排。
- Audit references、templates 与示例改用工程质量语义和自然中文表达，保留 Audit Snapshot、Finding Registry、Evidence / Counter-evidence、状态机、workspace drift、fail-closed 与只审计不修改业务源码等既有能力。

---

## v1.9.1 — 2026-08-19

### Changed

- Capability Catalog、文档治理、Context、Planning、Audit、Retro 与 Bugfix 模板统一采用自然中文表达，避免把 `observable capability`、`leaf capability`、`owner`、`promote` 等概念逐词翻译成生硬术语。
- Context 新生成文档使用“代码风格示例”“核心业务流程”“编译与启动问题排查”“新增功能的一般流程”等标题，并兼容识别和迁移旧标题。

### Fixed

- `dev-harness-docs` 增加中文术语约束和防直译测试，明确“可观测性”仅用于日志、指标和链路追踪，不用于描述产品功能。

---

## v1.9.0 — 2026-08-19

### Added

- `dev-harness-docs` 新增条件性 Capability Catalog 契约与自包含模板：复用已有范围 SSOT，缺失时按现有产品目录选择落点，并分离产品状态、适用范围、交付基线、验证级别和证据。

### Changed

- Codebase Audit 将文档可发现性纳入 Dashboard、Report 与完成口径；继续保持 `<docs-root>/audit/**` 写入边界，缺少文档中心入口时显式交给 Docs Refresh，根 README 快捷链接保持可选。

---

## v1.8.1 — 2026-08-19

### Fixed

- 将 `dev-harness-docs` 的 OpenAI 展示名与实际 Skill 名统一，并通过安装产物测试锁定该元数据，避免它单独显示为 `Dev Harness Docs`。

---

## v1.8.0 — 2026-08-18

### Added

- 新增 `dev-harness-codebase-audit`：基于 Canonical Context 动态分区大型代码库，使用 Git 私有状态持久化 AuditSnapshot、任务与 Finding，并将版本化产物限制在既有 `<docs-root>/audit/`。
- Codebase Audit runtime 新增 workspace/context drift、输出路径、防 symlink escape、Finding 状态与 confirmed evidence 校验，以及 init/resume/status/task/finding/cross-module/complete CLI。
- 安装、单 Skill 安装、export 与 release archive 纳入 Audit runtime、references 和 templates。
- 新增 `docs/README.md` 文档中心，并将 VNext 方案作为 v1.8.0 的设计依据纳入导航。

### Changed

- 顶层定位收敛为 Consistency / Evidence / Continuity 驱动的 Project Contract，不再只以 Bugfix 为叙事，也不扩展为通用 AI Skills 百科。
- Retro 改为仅显式触发，使用 FACT / POLICY / LESSON 与 Promotion Candidates；installer 和其他 Skill 不再无条件注入或读取 `LESSONS.md` 硬规则。
- HARNESS 验证接口补齐 `test`，并支持简单单值命令与多 Platform / Variant 命令记录。
- Context、Commands 与 Git Workflow 的平台/默认值说明下沉为按需 references；Planning refresh 明确保留 Task ID 和有证据的完成状态。
- 明确当前范围由 V1 / VNext 边界文档维护、未来候选由 V2 Backlog 维护，设计记录不再充当活动任务清单。

### Removed

- 移除已由当前代码、测试和专题文档承接的 `docs/superpowers` 实施计划与设计草案，历史决策继续由 Git 记录保留。

---

## v1.7.0 — 2026-08-04

### Added

- `dev-harness-docs` 新增 `Update` 操作：只把代码、配置或成功验证证明的可复用事实同步进现有文档；生成最小更新计划、保留人工章节与格式，未验证项进入待确认，不依赖外部文档包。
- 信息架构参考新增"已验证事实更新纪律"；gstack 等外部文档包明确为可选重量级通道（全量内容生成、发布审计），日常事实同步默认走内置 Update。

---

## v1.6.0 — 2026-08-03

### Added

- 新增 `dev-harness-docs`，复用项目已有 `doc/` 或 `docs/` 根目录，提供文档索引、渐进式导航、SSOT、归档与链接验证工作流。
- 内置文档中心、维护规则和导航模板，并附带信息架构与安全迁移参考；安装与发布包保持 skill 自包含。

### Changed

- `dev-harness-planning` 改为先解析项目文档根目录，再生成 `plan/Dashboard.md` 与 `plan/TaskDetails.md`，避免创建第二套文档树。

---

## v1.5.1 — 2026-07-22

### Context 文档去噪与语义校验

- README 使用真实项目名作为一级标题，过滤运行时目录和无依据的通用目录占位描述，并支持语义分析提供真实 `core_modules` 职责。
- AGENTS/HARNESS 不再写入内部证据审计字段、无意义的 `- Unknown` 列表、绝对工作目录或与项目无关的 SDK/C++ 模板术语。
- Python 依赖安装与构建语义分离；无独立编译或打包步骤时 build 明确为 `N/A`。
- 证据引用新增行号范围校验；带强约束词的结论要求精确行证据，安装命令不得声明为 build 命令。
- 补充 Python 应用启动、数据库初始化、并发锁/重试、外部调用和服务安装入口的高风险识别。

---

## v1.5.0 — 2026-07-16

### 通用 AI 语义识别

- 新增框架无关的 `evidence` 命令，输出仓库清单、分析字段契约、截断状态和快照指纹。
- 新增 AI Semantic Analysis JSON 协议；未知语言或框架无需先增加硬编码 profile 即可生成项目类型、架构、调用链、风险边界和命令候选。
- 所有非 `Unknown` 结论必须携带仓库内证据路径与 high/medium/low 置信度，并在 AGENTS/HARNESS 中保留证据台账。
- 低置信度结论自动转入人工确认；无证据命令、仓库外路径、未知字段和过期快照在写入前拒绝。
- 内置 WPF、Qt、Harmony、Win32、FastAPI 等 profile 调整为兼容回退和专业风险增强，不再作为项目识别白名单。
- 安装包新增 `evidence.py` 与 `semantic.py` 运行时，并覆盖安装后 evidence/analysis 调用。

---

## v1.4.0 — 2026-07-16

### Context 安全刷新与 FastAPI 支持

- 新增 `refresh` 固定 Markdown 章节刷新，不注入管理标记，并保留其他用户章节、编码、换行和文件权限。
- `scan` 改为只创建缺失文件，即使传入 `--force` 也不会覆盖已有上下文文档。
- 新增项目自有 Git、代码、发布和 changelog 规范索引，并对冲突引用给出人工确认项。
- 新增 FastAPI 项目识别，基于依赖和源码证据发现 ASGI 入口、router/service/core 调用链及高风险边界。
- 自动生成 FastAPI 的 Python 编译检查、uvicorn 运行命令和 pytest quick/bugfix/full 候选。

### 构建与验证契约

- 将 `HARNESS.md` 明确为构建、验证和执行环境的唯一事实源。
- 安装包新增 Git workflow 默认模板与 Context 固定章节刷新运行时。

### Auto-fix 可执行契约

- 新增 `auto-fix/runtime.py`，提供 WorkspaceSnapshot、工作区归属校验、稳定 diff hash、Git 私有状态文件和阶段状态机。
- 新增 analyze / fix / commit / unattended 四种授权模式；fix 不再隐式提交，Issue 回写、push、PR、发布仍需独立授权。
- dirty worktree 允许保留：快照时已有修改归用户所有；本轮只允许修改和精确暂存 AutoFixChangedFiles，检测到已有修改漂移或未声明变更即停止。
- 根因判断改为 Claim / Prediction / Probe / Observation / Status 可证伪结构；连续假设失败时返回 NEEDS_CONTEXT/BLOCKED。
- 回归测试成为写模式默认门禁，要求修复前 RED、修复后 GREEN；客观无法自动化时显式降级为 DONE_WITH_CONCERNS。
- review 与最终验证绑定 diff hash；实现变化会清空旧 Review/Verify 证据。
- 安装包现包含 auto-fix runtime，并新增运行时、契约及安装产物测试。

---

## v1.3.0 — 2026-07-10

### 新增规划阶段 skill 模板

- 新增 `dev-harness-planning`，用于在进入实现前生成任务看板与任务详情。
- 新增 `planning/templates/Dashboard.template.md` 与 `planning/templates/TaskDetails.template.md`，随安装包一起导出。
- 调整 `install.py`，确保 planning skill 与其模板能被安装和打包。
- 将 context 相关模板迁移到 `context/templates/`，安装后保持 skill-local 目录结构。
- 更新 README / 英文文档 / 模板说明，并补充安装测试覆盖 planning 模板。

---

## v1.2.0 — 2026-06-01

### 扩展多语言项目支持与安全拦截

**新增：**
- **Go 后端项目**：支持上下文分析与验证闭环，并增加 CGO 边界与核心并发逻辑（Goroutines 泄露）的自动拦截。
- **Flutter 跨端客户端**：支持项目结构分析、框架约束加载，并强化 Platform Channels 与原生代码边界的修改确认。
- **Node.js 前端工具链与插件**：支持包含 `plugin.json` 插件类的分析，加入跨 Workspace 依赖覆盖与生命周期钩子篡改的拦截网。
- **Retro 经验沉淀**：新增 L001 通用防越界规则，阻止 AI 错误修改全局安装目录下的产物。

**调整：**
- 移除了 `dev-harness-auto-fix` 中原有的“仅限 Qt/Harmony”硬阻断，现根据读取到的语言标识动态挂载风险拦截规则。
- 补充并更新了 `commands` 脚本中 Go 和 Node.js 对应的自动化测试指令及门控状态。
- 更新了 README 项目支持矩阵。

---

## v1.1.0 — 2026-05-18

### 内联 bugfix 四阶段并删除 pilot（skill 数 10 → 5）

**破坏性变更**：移除独立 skill `dev-harness-repro`、`dev-harness-triage`、`dev-harness-regression`、`dev-harness-verify` 以及 `dev-harness-pilot`。

- 流程细则迁至仓库 `internal/bugfix-flow/*.md`，安装时复制到 `dev-harness-auto-fix` 的 `references/bugfix-flow/`。
- auto-fix 在执行到对应步骤时**按需读取**参考文件，不再作为宿主可发现的独立 skill。
- pilot 的三条分支（初始化→context，修 bug→auto-fix）本身冗余，一并移除。
- 可安装 skill 数由 10 降为 **5**（commands / context / git-workflow / auto-fix / retro）。

**升级**：重新运行 `./install.sh --ide cursor`（或等价命令）。可手动删除旧目录 `skills/dev-harness-repro` 等以免残留。

---

## v1.0.1 — 2026-05-18

### 上下文工程优化（基于 context-engineering 分析）

**① 防止 Context Flooding**
所有 skill preamble 由全量 `cat LESSONS.md` 改为 Python 过滤 Top 10 高频规则（按触发次数倒序），无 Python 环境时 fallback 到 `cat`。防止 LESSONS.md 增长后挤占 AI 上下文窗口。

**② Inline Planning Pattern（auto-fix）**
`dev-harness-auto-fix` Step 0.7 新增执行计划输出，列明 8 步链路、项目画像、可用状态和审查模式，供用户在进入 Step 1 前确认方向。

**③ Trust Level 标注**
`AGENTS.template.md` 新增 §1b「文件信任等级」，三级区分：✅ 可信源码 / ⚠️ 需核实配置与外部文档 / ❌ 不可信用户内容，防止 prompt injection。

---

## v1.0.0 — 2026-05-14

首个正式版本发布。

### Skills

- `dev-harness-pilot` — 入口 skill，根据目标路由到对应 skill
- `dev-harness-context` — 扫描仓库，生成 `README.md`、`ARCHITECTURE.md`、`HARNESS.md`、`AGENTS.md`
- `dev-harness-commands` — 统一 `build / quick / bugfix / full` 命令入口
- `dev-harness-repro` — 复现条件收敛
- `dev-harness-triage` — 调用链追踪与根因定位
- `dev-harness-regression` — 回归覆盖与测试锚点定义
- `dev-harness-verify` — 分层验证命令与完成证据
- `dev-harness-git-workflow` — 分支命名校验、commit message 生成、调试残留拦截（Conventional Commits 规范）
- `dev-harness-auto-fix` — 全流程自动修复：bug 描述 / issue URL → 根因 → 修复 → 审查 → 提交
- `dev-harness-retro` — 任务复盘，提取 AI 犯错规则写入 `LESSONS.md`

### 扫描器

- `context/cli.py`：项目类型检测使用通配模式和动态命名空间推断，不依赖特定项目名称
- `platform_profiles.py`：Harmony 打包脚本检测使用 `buildScript/*_package.py` glob
- 当前优先支持栈：WPF、Harmony、Win32、Qt（含 Shared C++ Core）

### 工程基础

- `VERSION` 文件作为版本单一事实源
- `install.py` 安装/导出时自动向每个 SKILL.md frontmatter 注入 `bundle_version`
- `release.py` / `release.bat` / `release.sh`：一键打包 `dev-harness-vX.Y.Z.zip`
- 支持平台：Cursor、Codex CLI、OpenCode、Antigravity
- 测试：14 个 unittest，覆盖扫描器核心路径

### 文档

- `docs/HARNESS_GUIDE.md`：通用使用指南
- `docs/GIT_WORKFLOW.md`：Conventional Commits 分支与提交规范参考
