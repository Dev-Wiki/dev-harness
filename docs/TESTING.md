# TESTING

[简体中文](TESTING.md) | [English](TESTING.en.md)

用于约定 bugfix harness 的分层验证方式。目标不是“多跑测试”，而是让 AI 和人工都知道每条命令分别证明什么。

## dev-harness 仓库自身验证

本仓库使用 Python 标准库 `unittest`，完整回归入口为：

```bash
python -m unittest discover -s tests -v
```

发布前另外执行 `git diff --check`。Codebase Audit runtime、安装/export/release 完整性和 VNext 跨 Skill 契约均包含在完整回归中。

关键边界由以下测试覆盖：

- Skill 发布包：归档仅包含完整 `skills/` 和发布说明，资源与导出产物一致、各 Skill 版本一致；中英文安装说明包含当前版本，互相切换及其他文档链接可在包内解析；解压复制后在隔离 Python 环境中执行 Context 扫描及 Auto Fix、Audit 命令入口。见 `tests/test_install.py`。
- Context 证据完整性：workspace 源码、隐藏工程配置与完整文件内容纳入指纹，排除目录不能作为 AI 证据，Unknown、低置信度和空值不被回填。见 `tests/test_context_evidence_integrity.py`。
- Context 写入保护：预览后的人工修改、文件替换、权限或链接变化拒绝覆盖；缺失文件独占创建，写入错误保留原文件，编码、换行与权限保持。见 `tests/test_context_write_safety.py`。
- 规范发现：复用权威 `doc/` 或 `docs/` 根，保留有效索引优先级，冲突和越界链接需拒绝或人工处理。见 `tests/test_contract_discovery.py`。
- Auto Fix 生命周期：依赖变化使证据失效、文档变化合理复用、终态重复检查、旧状态重验、精确暂存与提交恢复、Git 文本与权限语义、客观 skip 及已知失败不可被跳过掩盖。见 `tests/test_auto_fix_lifecycle.py`。
- Auto Fix 功能文档门禁：缺失或过期的检查、虚构不适用、未修改的已更新声明、清单路径或 ID 不合法时拒绝成功收口；合法更新、无需更新和旧运行补验分别验证。见 `tests/test_auto_fix_documentation.py`。
- Audit 解决证据：真实历史确认问题导入、新快照下通过验证、原确认依据保留、渲染与完成门禁、再次漂移失效。见 `tests/test_audit_resolution.py`。

Planning 的文档约定见 `tests/test_planning_contract.py`。只读检查器的行为回归见 [test_planning_check.py](../tests/test_planning_check.py)，覆盖空模板、真实待验项、任务链接、重复编号和就绪条件。变更归档或漂移规则时，还应在临时仓库按 [Planning](../planning/SKILL.md) 演练完成、重开、再次归档以及同名已有修改发生变化的情形。

功能清单维护流程的行为验证使用独立临时项目：首次全量盘点，应用实际功能与行为变更后增量同步，再对同一实现连续执行两次全量复核。核对旧 ID 保留、新功能查重、数量准确、未实现候选未升级、证据类型真实和覆盖结论完整；覆盖受阻时不得覆盖上一轮完整盘点记录。它是 Agent 根据实现与证据执行的功能盘点流程，不是静态代码自动识别全部功能的 CLI。流程入口见 [功能清单维护](../dev-harness-docs/references/capability-maintenance.md)。

## 1. 分层命名约定

推荐至少保留三层验证：

- `test:quick`
  最快反馈层，只验证当前改动最关键的基本正确性
- `test:bugfix`
  本次问题专属层，必须能覆盖对应 bug 场景
- `test:full`
  完整回归层，用于有明确全量验证要求或较小范围不足以覆盖风险的任务

如果项目不是 Node.js，也可以映射成其他命令形式，例如：

- `make test-quick`
- `pytest -m quick`
- `dotnet test --filter Quick`

关键不是命令名，而是职责固定。

## 2. 每层至少需要证明什么

### `test:quick`

- 当前改动没有立刻破坏基础路径
- 反馈时间尽量短
- 可用于高频本地迭代

### `test:bugfix`

- 明确覆盖本次问题的输入、状态或交互
- 断言必须直指问题，不得只测“周边差不多”
- 修复后应长期保留

### `test:full`

- 覆盖主干回归风险
- 在用户明确要求、项目契约规定当前任务需要，或有证据表明较小验证集合不足时运行；提交动作本身不触发全量
- 不要求最快，但要有明确边界

默认先做专项和受影响模块验证，沿依赖与接口关系确认范围。`strict`、高风险或共享基础设施分类不自动等于全仓回归；执行全仓前记录要求来源或覆盖缺口，以及较小范围为何不足。覆盖充分后停止扩展，并复用依赖、环境及有效期仍满足要求的结果。完整判定规则见 [验证细则](../internal/bugfix-flow/verify.md#验证范围与全仓回归)。

## 3. 失败输出的最低要求

无论哪层失败，至少要能看到：

- 执行的命令
- 失败 case 名称
- 输入样本或上下文标识
- 预期结果
- 实际结果
- 错误码、异常栈、日志或 trace id

## 4. 推荐实施方式

项目接入 harness 时，优先做这几件事：

1. 为 quick / bugfix / full 各定义一个统一入口
2. 让 bugfix case 能单独运行
3. 把失败输出做成可读格式
4. 在 README 或开发文档中明确这些命令

## 5. 验证证据要求

任何“测试通过”“修复完成”“harness 生效”的说法，都必须基于对当前改动仍有效的验证证据：

- 新验证在当前内容上执行；复用已有执行时，核对其依赖绑定仍有效，受影响的证据必须重新取得
- 检查完整输出
- 明确通过数量或退出码
- 重新审查当前完整 diff，并在完成前核对工作区与最终内容

未执行的检查应保留为验证缺口，不能计为通过。Auto Fix 的客观 skip 仅允许 `DONE_WITH_CONCERNS`，已有失败须由对应检查的新通过结果消除；证据绑定、复用和终态规则见 [Auto Fix 契约](../auto-fix/SKILL.md)。

没有证据，不得声称完成。
