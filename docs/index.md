# Documentation

先看[项目复盘与行动准则](project-lessons.md)，了解哪些投入有效、哪些已经停止，以及什么证据值得重开。

## V0.8 · 企业上下文统一管理（规划中）

- [产品需求与五阶段路线图](../PRD.md)从集成 OpenViking 官方 SDK、持续接收企业上下文，逐步推进到上游贡献、Context Connectors 共建和生态合作申请。
- [整体架构](architecture/README.md)说明引擎和 AGL 的职责分工。[验收口径](prd-coverage.md#v08-验收口径)分开列出 SDK 集成与逐源同步的交付条件。
- [早期选型](../research/open-source-intake.md)和 [2026-12-22 规划交接](handoffs/2026-12-22-v0.8-scope.md)保留按 PR 编号联查的历史方案。当前顺序以 PRD 为准。

## V0.7.0 · 跨会话复核 GitHub PR

- [把安装提示发给 Agent](../README.md#把这段话发给你的智能体) 或按[操作步骤](../skills/agl-handoff/references/github.md)接入单仓库。
- [20 张公开 PR 的对照](testing/v0.7/README.md)列出逐单依据、实际成本和部分重跑问题。[工程交接](handoffs/2026-12-20-v0.7-delivery.md)记录回归范围。
- [与现成工具比较](competitive-assessment.md)说明什么时候沿用 GitHub，什么时候值得试用 AGL。
- [产品需求](archive/prd-v0.7.md) 定义首条真实流程、交付件、验收条件和暂缓项。
- [整体架构](architecture/v0.7.md) 说明五类来源如何接入，哪些组件直接复用，AGL 如何处理、分析和分发上下文。
- [验收口径](prd-coverage.md#v07-验收口径) 列出五项要求。[规划交接](handoffs/2026-12-20-v0.7-scope.md)记录开发前确定的边界。

## V0.6.0 企业上下文管理 · 跨岗位交接

- [按工单步骤安装](../skills/agl-handoff/references/install.md)后，在新会话里用工单号接手。支持项目技能的客户端可使用 [AGL 工单交接技能](../skills/agl-handoff/SKILL.md)。
- [竞品、效果与性能](competitive-assessment.md) 对照记忆库、知识检索、工作流和自建接口，列出实测值、缺口和适用条件。
- [企业接入指南](../starter/README.md) 说明如何复跑模拟对照、映射原系统字段并给 Agent 配置只读工具。
- [分发与验收记录](handoffs/2026-12-20-enterprise-starter.md) 说明如何从源码构建 Windows x64 离线包，以及哪些环节仍需在企业内验证。
- [V0.6 产品需求](archive/prd-v0.6.md) 和[实现架构](architecture/v0.6.md) 保留工单交接的接入约定。
- [交接样例](../examples/context_handoff.py) 展示宿主如何重读工单、按版本提交和核实接单。
- [逐项验收](prd-coverage.md#v060-交付与验收) 对照五项要求和企业接入责任。
- [模拟验收报告](testing/v0.6/README.md) 给出跨进程复跑命令、逐单结果和适用范围。
- [本地交接回放与取舍依据](prd-coverage.md#取舍依据) 展示同一份检索结果如何随本单状态改变用途，以及停止两项学习方案的原因。
- [三张工单演示](../starter/index.html) 可下载后用浏览器打开，比较改派、暂停和继续办理。也可直接看[截图](architecture/handoff-demo.png)。

## Earlier design studies

- [Policy handoff proposal](policy-kernel.md) records the earlier options for policy changes and verification.
- [Paired workflow](../research/handoff/README.md) compares fresh readers and rule tables before and after policy changes. It is an isolated prototype.

## V0.5.1 study archive

- [Results and decision](testing/v0.5.1/README.md) compares task accuracy, input tokens and elapsed time on public data.
- [What to pass on](context-value.md) connects the handoff rule to research on decision making, compression and the value of information.
- [Why AGL](why-agl.md) and [enterprise context](context-platform.md) cover the proposed role of verified outcomes alongside existing tools.
- [Local examples](team-standards.md) use simulated workers and approvals.
- [Reproduction](testing/v0.5.1/reproduce.md) separates offline checks from full local reruns.

## V0.5 developer preview

- [试用指南](developer-preview.md) covers CLI, offline Python, project-local skills, MCP and rollback.
- [Delivery evidence](testing/v0.5/README.md) separates host behavior, retrieval and constrained choices.
- [Retrieval](handoffs/2026-12-18-v0.4-retrieval.md) and [embedded runtime](handoffs/2026-12-18-v0.4.1-embedded.md) describe migration, packaging and the test environment.
- [V0.5 engineering handoff](handoffs/2026-12-18-v0.5-developer-preview.md) lists tested commits, reproducible checks and open acceptance items.

## Reference and earlier checkpoints

- `quickstart.md`: Local startup and first guidance request.
- `api.md`: REST API request and response examples.
- `seed-skill-schema.md`: Seed skill YAML schema.
- `llm-config.md`: OpenAI-compatible, Ollama, and Qwen configuration examples.
- [Earlier guidance PRD](archive/prd-guidance.md) preserves the original acceptance sections for the developer preview.
- [V0.3.1 verification and three-arm baseline](testing/v0.3.1/README.md) includes a real failed command, its successful rerun and 45 simulated tasks.
- [Local model results](testing/v0.3.1/models/README.md) record 270 constrained decisions, missed exceptions, token use and per-task evidence.
- [V0.3.1 engineering handoff](handoffs/2026-12-17-v0.3.1-trace-and-evidence.md) covers reproduction, migration checks and remaining release criteria.
- [SQLite upgrade preview and rollback](quickstart.md#upgrading-an-existing-database) explains how to test on a private copy.
- [Refund retrieval baseline](testing/retrieval/README.md) reproduces the 12-rule cutoff with the original and current selectors.
- `testing/user-value-validation-plan.md`: User-facing developer and enterprise value validation plan.
- [Public retrieval benchmarks](../benchmark/README.md) cover five datasets, offline scoring and the local BM25 baseline.
- [One-correction benchmark](../benchmark/PROTOCOL.md) includes [blind reviews](../benchmark/review/README.md) and [replayable Qwen and Gemma results](../benchmark/results/v2.1.1/README.md). The separate holdout remains sealed.
- `testing/supervised-mvp-test-plan.md`: Supervisor-friendly local engineering acceptance plan.
- [Earlier reference notes](architecture/reference-project-lessons.md) cover Mem0, LangMem, MemAlign, skill registries and evaluation.

Implementation handoff files live in `handoffs/` and record what was built, what was verified, and what problems were encountered at each stage.
