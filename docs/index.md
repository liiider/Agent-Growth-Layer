# Documentation

## V0.6.0 企业上下文管理 · 跨岗位交接

- [把安装提示发给你的 AI](../README.md#把这段话发给你的智能体) 后，在新会话里用工单号接手。支持项目技能的客户端可使用 [AGL 工单交接技能](../skills/agl-handoff/SKILL.md)。
- [竞品、效果与性能](competitive-assessment.md) 对照记忆库、知识检索、工作流和自建接口，列出实测值、缺口和适用条件。
- [企业接入指南](../starter/README.md) 说明如何复跑模拟对照、映射原系统字段并给 Agent 配置只读工具。
- [分发与验收记录](handoffs/2026-12-20-enterprise-starter.md) 说明如何从源码构建 Windows x64 离线包，以及哪些环节仍需在企业内验证。
- [产品需求](../PRD.md) 定义首个工作流、交付范围和衡量收益的方式。
- [整体架构](architecture/README.md) 说明直接复用哪些系统、AGL 负责什么、哪些能力退出新流程。
- [交接样例](../examples/context_handoff.py) 展示宿主如何重读工单、按版本提交和核实接单。
- [逐项验收](prd-coverage.md) 对照五项要求和企业接入责任。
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
