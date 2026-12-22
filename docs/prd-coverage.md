# 交付目标与验收记录

## V0.8 验收口径

[产品需求](../PRD.md) · [统一接入架构](architecture/README.md) · [项目选型](../research/open-source-intake.md) · [V0.7 已验证范围](#v07-验收口径)

**待实现、待验收。** 只验收统一接入。四项新连接器均须实连，客户可按需要启停。OpenFGA、GitLab CE、Flowable、ERPNext、Zammad 只评审映射，不计入可用连接器数量。

### 最小验收场景

同一工作区准备两张不同的 GitHub PR、各自明确关联的 OpenProject 工作项、明确引用的 BookStack 页面、已建索引的授权目录和独立的 Mem0 OSS 记忆范围。两项工作用相近标题、不同编号。第一项五个系统都有材料，第二项缺少匹配记忆。至少一次用真实 PR 和它明确引用的真实工作项核对跨系统关系，可选公开项目或获授权的内部项目。涉及权限和可控变更时可使用隔离实例与虚构数据，单独标明。若无法取得真实工作项，保留未通过项。

在读取前直接从各系统记录预期对象、可见字段、版本和独有材料。材料准备与读取分开。每次换人或复查都另开进程，只给 PR 号，禁用上轮聊天、预制聚合结果和逐单答案映射。离线样本可补测异常，不替代实连。

| 编号 | 验收动作 | 通过条件 |
| --- | --- | --- |
| R1 配置 | 按文档在干净工作区绑定身份与来源，检查连接，再连续读两张 PR | 不改源码、不搭聚合服务、不逐单改配置。一次配置可复用。能区分服务在线、身份可用和有权读取目标 |
| R2 信息增量 | 核对 GitHub 的具体提交与作业、OpenProject 的验收要求及关系、BookStack 的手册原件和修订信息、SAG-Wiki 找到的未预填文档段落、Mem0 中仅历史可见的例外记录。再逐一关闭四项新增来源 | 五项材料均能按引用核对。仅启用 GitHub 和 BookStack 时，仍可直读 PR 明确引用的授权页面。关闭某源后不再访问它，其独有材料消失，独立来源不变。不能只增加来源名或重复已知文件 |
| R3 关联 | 混入同名任务、跨项目同号、明确的多条引用、无引用和互相冲突的记录 | 两项工作无串入。明确关系逐项保留，候选与直接关联分开。缺失或歧义不猜，矛盾不覆盖。第二项不沿用第一项记忆 |
| R4 权限 | 两个身份读取同一项工作，分别限制工作项、知识库页面、目录和私人记忆。读取中撤销单源或主 PR 权限 | 仅返回当前可见记录。撤权后丢弃受影响材料及派生记录。主 PR 不可见时不查下游。无越权正文、受限元数据或凭据泄露，无源端业务写入 |
| R5 变化和异常 | 固定提交，分别改工作项要求、阻塞关系、知识库页面、本地文档和记忆。另测空结果、超时、限流、缺页、索引不全与读取中变更 | 能定位独立变化，标明各源观察时间。无法验证的内容不冒充当前原件。查无记录、不可见、不可用和不完整可区分。无缓存或示例兜底 |
| R6 成本与兼容 | 比较只启用 GitHub、逐项增加来源和直接访问原系统的同范围读取。停用后复跑旧版工单和 PR 样例 | 报告准备与接入耗时、逐源请求次数、耗时、读取字节、重试和失败。停用源零请求，同轮同权限下无多余重复读取。V0.6、V0.7 入口和返回约定不变 |

**放行条件。** 六项均须通过。报告分别列出实连、模拟、未通过和未测，附上各源版本、配置范围、可复验步骤与脱敏对照。比较时单列权限申请、上游部署与建索引时间。不得用连接数量或请求耗时推断模型正确率、员工节省工时或企业收益。

## V0.7 验收口径

[产品需求](archive/prd-v0.7.md) · [接入与分发设计](architecture/v0.7.md) · [V0.6 已验证范围](#v060-交付与验收)

**V0.7.0 已完成只读试用的工程验证。** [20 张公开 PR 的逐单结果](testing/v0.7/README.md) · [工程验证记录](handoffs/2026-12-20-v0.7-delivery.md)。作业状态与两项对照一致。独立程序与 PowerShell 已复算，缺少独立人员签核及企业净人时数据，暂不扩大投入。旧版工单测试不计入成绩。

| 编号 | 已核实的结果 | 不能外推的部分 |
| --- | --- | --- |
| R1 | Windows 全新环境从 GitHub 源码安装到独立进程复查 74.50 秒，浅克隆另计 8.93 秒。预构建 wheel 试用 90.70 秒。核实两项成功、一项失败 | 公开数据与本地依赖缓存。没有企业授权申请、下载依赖与人工审批耗时 |
| R2 | 本地 MCP Memory 实连和 SAG-Wiki 协议 2 文件均定位到已核实的指引。关闭两者后，结论一致。固定用例排除错配原文与私人内容 | 搜索只消费已有结果，不含完整检索服务或召回率测量 |
| R3 | [固定回归](../tests/test_pr.py)核对提交、合并版本、清单、重跑、授权和异常。真实 #2926 的继承记录回查到原作业 | 全部通过、切换目标和撤权等情形由固定用例覆盖 |
| R4 | 20 次开发者 CLI 到全新复核人 MCP 交接。同一时点开发者重取一致。跨人使用运行号、越界、预算不足均另测 | 两套独立宿主配置模拟岗位。未测真实员工或两个模型的决策 |
| R5 | [主回放](testing/v0.7/results.jsonl)中 120 项判断和两种对照一致。20 次拒用已变化简报，重复接收后共 60 条终态回执 | 2 张直接关联，18 张间接关联。最终均有一项失败。无法推断真实错单率、采用率或净收益 |

### 固定验收条件

| 编号 | 复验动作 | 通过条件 |
| --- | --- | --- |
| R1 | 取得只读授权后，在干净项目按公开说明安装，发现并确认检查项。读取一个有成功作业的真实 PR，独立进程复查 | 从安装到复查通过不超过 15 分钟，包含配置和确认。至少核实一项真实证据，无需写适配代码或搭建聚合服务。记录授权及各环节用时和停用步骤 |
| R2 | 分别接入本地 MCP Memory 和 SAG-Wiki 协议 2 输出。放入过期交接、无关记录和不匹配原文，再关掉两个可选来源 | 有效线索可定位授权原件。过期说法、错误片段、私人备注不进入结论。可选源关闭后，完整证据的判断不变 |
| R3 | 从全部满足的 PR 开始，分别改变源提交、合并目标、工作流定义、作业轮次、必查清单和授权。另测空清单、同名作业、失败、分页不全、超时和无关备注 | 正常时材料齐备。旧通过不得覆盖新失败或待定结果。空清单不报齐备。仅备注变化时保留有效项。已知无记录与读取失败分开处理 |
| R4 | 开发与复核各开独立会话，只给同一 PR 号。分别经命令行、MCP 取数，交叉使用运行号、撤权并缩小预算 | 两端对相同可见依据的结论一致。无越权、无受限名称泄露、无静默截断必需项。旧身份不能授权新身份，无写入工具 |
| R5 | 在作业完成前后各读取一次，再重复接收同一结果。保留前后依据、原始链接与对照报告 | 不提前报告通过，完成后能定位变更项，重放不重复计数。展示、采用和合并分别认定，无回执不推断 |

**真实时间线示例。** [Flask PR #6176](https://github.com/pallets/flask/pull/6176) 的 [pre-commit 作业](https://github.com/pallets/flask/actions/runs/41077327237/job/124136868179)于 2026-10-30 15:04:55 UTC 完成，[Windows 作业](https://github.com/pallets/flask/actions/runs/41077327268/job/124136868355)于 15:05:05 完成。若在 15:04:58 交班，后者还不能报通过。该例只校验时间边界，不代表该项目规定了这两项必查，也不作为独立评估样本。

### 怎样判断是否值得推广

- **固定样本。** 试验前登记一个公开仓库、起始时间和两个观察时点的选取规则。按创建顺序连续取 20 张 PR，包含缺证、未结和失败。仅用当时已有的事实、规则和授权。历史无法重建就标未知，保留在总数中。20 张是首轮观察规模，不能据此认定企业收益。
- **公平对照。** 同一批 PR、相同权限、检查清单和观察时点，对照 GitHub 原有页面与一份按提交、工作流、作业最新状态查询的简单脚本。独立复核人按原始证据核定答案。原始事实不足不判对，未判定比例单列。另用固定边界样例验证异常路径，不混计到真实数据。
- **报告与决策。** 逐单列出误用失效证据、漏掉的必查项、误报补查、未判定和转人工。另报请求次数、正文大小、耗时中位数与 P95。每百单净节省人时按原流程核对和返工人时减去试点实际人时、接入摊销及维护人时计算。没有真实采用与工时记录时只报告机制结果，不把“可能避免”算作已节省。若简单脚本同样可靠且更省，优先沿用脚本。

## V0.6.0 交付与验收

2026-12-20 · [V0.6 PRD](archive/prd-v0.6.md) · [V0.6 架构与组件去留](architecture/v0.6.md)

**五项机制完成本地模拟验收。** [验收报告](testing/v0.6/README.md)记录跨进程交接、旧建议复查和例外结果。验证使用虚构工单与既有规则表。企业身份、工单、审批和真实工时仍待接入试点。

| 需求 | 可复跑的证据 | 企业接入责任 |
| --- | --- | --- |
| R1 续办 | [示例宿主](../examples/context_handoff.py)按单号从独立订单库读取进度与状态。新进程可接手。撤权后即使持有交接号也不可见 | 由受信任的宿主绑定身份、核权、读原单，给出有效期和稳定版本 |
| R2 取材 | [取材测试](../tests/test_context_handoff_example.py)覆盖关闭检索、过时段落、排名颠倒。[必需项检查](../tests/test_live_handoff.py)覆盖权限、冲突、过期、必读原文和预算 | 在过滤前明确必查项。搜索仅查授权目录，命中回原件核对 |
| R3 交接 | [工作区](../sdk/python/agent_growth/context.py)绑定接手人和岗位。新会话按当前状态分别取支付或账本指引。排除私有记忆、发起人目标和工具权限 | 重读接手者对该工单的权限和有效工具，不接收模型自报的身份 |
| R4 复查 | [50 次交接](testing/v0.6/replay.json)中复查 25 份旧建议，9 份失效被拦、16 份仍有效。另测新增例外及复查后、实际写入前的三类变化 | 重新计算完整适用规则，业务提交时原子核对工单、规则和授权版本。无保障时转原流程 |
| R5 回流 | [结果测试](../tests/test_live_handoff.py)区分已展示、已采用、待确认、接单、退回、冲正与争议。重复事件只记一次。授权负责人可查待审提案 | 独立见证方核实回执，修订提案回到原审批系统。核实接单不代表退款成功 |

**试点条件。** 先在一个流程只读回放，再按 [V0.6 PRD 的安全、质量和净人时判据](archive/prd-v0.6.md)决定是否扩大范围。模拟数据无法证明比原流程更省时。

## 取舍依据

| 本地研究记录 | 实际观察 | 影响 |
| --- | --- | --- |
| [检索与交接](../research/context_assembly/README.md) | SAG-Wiki 快速检索先返回未核销指引。两次受理时卡都未核销。仅改变交接期间的核销状态，复核员便分别取得支付记录或余额账本指引。撤回本地制度后旧建议被拦下 | 保留按条件组装和重新取值。条件由业务方提供，不能据此宣称自动发现规则 |
| `research/linked/results.md` | 在已提供时间、权限和独立结果的 240 条模拟日志中，从 80 项候选筛出全部 30 项可复用做法。50 次模拟处理里，4B 读本单查表首次正确 24 次，附加精简制度后为 13 次，再加通用或适配案例均为 18 次 | 暂停默认注入旧案例和按模型选例。基线与选例组的制度呈现也不同，不把差异单独归因给记忆 |
| `research/benchrec/results.md` | 在 68,975 笔流水的特定补查模拟里，只查并列已获得按预定条件分组后理想增益的 96.3%。即使预知每笔答案，每千笔也最多比它多命中 4.23 笔，低于 10 笔门槛。基础查法的 139 笔错荐中，133 笔的正确归属不在候选池里 | 先用已有条件和直达链接，取消本轮自动学习补查时机的投入 |

这些目录属于研究工作区，不随 Python 包安装。以上结果只支持范围取舍。企业收益仍需同流程、同权限的真实回执与工时对照。

## 历史覆盖记录

下文的条款号对应[旧版指导层 PRD](archive/prd-guidance.md)。[V0.5 交付证据](testing/v0.5/README.md)列出原预览尚未通过的验收。变更后续路线不会自动补齐这些项目。

## V0.5.1 research scope

[Core value studies](testing/v0.5.1/README.md) use public development tasks to check how
much a later worker gains from confirmed outcomes. [Local Python examples](team-standards.md)
exercise a host-supplied role, a reviewed standard and withdrawal. The [context prototype](context-platform.md)
uses the same trusted-host assumption. Production identity, enterprise access control,
independent business trials and acceptance by a maintainer remain open.

## Earlier preview delivery

| PRD area | What is available | Evidence |
| --- | --- | --- |
| §26.2 retrieval | Exact scope and risk checks, optional SQLite FTS5, rebuild and fallback, prompt budgeting and recorded selection reasons | [Comparison](handoffs/2026-12-18-v0.4-retrieval.md), [final replay](testing/v0.5/retrieval-final.json) |
| §26.3 embedding | Offline wheel and source build, shared engine, grouped reports, template packaging, side-by-side migration | [Core handoff](handoffs/2026-12-18-v0.4.1-embedded.md), [HTTP parity tests](../tests/test_embedded_engine.py) |
| §26.4 project tools | Project-bound CLI, six stdio tools, installable Codex Skill, separate maintenance decisions | [Usage](developer-preview.md), [stdio test](../tests/test_project_mcp.py), [CLI regression](../tests/test_project_cli.py) |

The preview retains recency by default. Selection tests cannot establish real reductions in repeated mistakes or editing. Historical expansion and team authorization were outside that delivery.

## Implemented

V0.1:

- SQLite
- Docker Compose configuration
- Seed Skill YAML schema
- Seed Skill templates
- `POST /v1/guidance`
- Real-time guidance builder
- `guidance.to_prompt()`
- Python SDK foundation
- README Quickstart
- Customer support example
- OpenAI-compatible LLM configuration docs
- BYOK / Ollama / Qwen examples

V0.2:

- `POST /v1/experiences`
- `GET /v1/experiences/{id}`
- `POST /v1/experiences/{id}/extract`
- `GET /v1/cognitions`
- `GET /v1/cognitions/{id}`
- `PATCH /v1/cognitions/{id}/status`
- Feedback API
- Evidence refs
- Candidate guidance
- Prompt Import API
- JavaScript SDK minimum source for guidance and experiences

V0.3:

- `POST /v1/skills/build`
- `GET /v1/skills`
- `GET /v1/skills/{id}`
- `PATCH /v1/skills/{id}`
- `PATCH /v1/skills/{id}/status`
- `POST /v1/skills/{skill_id}/exam`
- Skill status transitions
- Manual score exam runner
- Latest exam on skill responses
- Verified guidance
- Audit API
- Coding agent example notes
- Enterprise QA example notes
- JavaScript SDK skill/exam source
- BYOK OpenAI-compatible LLM adapter seam for extraction, prompt import, and `llm_judge`
- Python SDK V0.1-V0.3 resource surface:
  guidance, experiences, feedback, cognitions, skills, exams, and audit

### V0.3.1 implementation

| PRD area | Local implementation | Verification |
| --- | --- | --- |
| §8.8 task tracking | Scope, task, run, guidance selection, event receipts, confirmed injections, feedback and history | [Tracking tests](../tests/test_task_tracking.py) and [real pytest trace](testing/v0.3.1/trace-failed.json) |
| §10.9 exams | Captured output or tool evidence, completed flag, manual rationale, version-specific grades and reviews, concurrent withdrawal checks | [Exam tests](../tests/test_trusted_exams.py) |
| §24 comparisons | Three scenarios, three isolated arms, practice cases and replayable per-task records | [Baseline report and limitations](testing/v0.3.1/README.md) |
| §26.1 SDK compatibility | Top-level ID, rule versions, order, provenance, warnings and prompt text from one shared fixture | [Python](../tests/test_guidance_contract.py) and [TypeScript / Node](../sdk/javascript/test/guidance.test.mjs) |
| §26.1 migration | SQLite schema versions 1 and 2, original exam history, legacy review list, private-copy preview | [Upgrade steps](quickstart.md#upgrading-an-existing-database) and [rollback tests](../tests/test_upgrade.py) |

The [§26.2 step 1 refund baseline](testing/retrieval/README.md) reproduces the old-rule
miss and irrelevant selections. The default policy still selects recent eligible skills
within the same scope. A [local comparison on two small models](testing/v0.3.1/models/README.md)
recorded fewer correct choices with the V0.3.1 AGL prompt than with either control.
The experiment used a bounded menu. Real user outcomes, team authorization and release
approval remain open.

## Implemented With Deterministic Local Defaults

- Cognition extraction uses deterministic local extraction unless `AGL_LLM_PROVIDER=openai_compatible`.
- Prompt import uses deterministic sentence parsing unless `AGL_LLM_PROVIDER=openai_compatible`.
- Local exams use literal `checks` or evidence-backed manual scoring. `llm_judge` requires
  a configured provider. Neither automated evaluator accepts a supplied score.

These choices preserve local-first operation and stable tests.

## Earlier verification recorded in May 2026

The following results refer to the earlier checkout. Later work is documented separately
for [V0.3.1](testing/v0.3.1/README.md) and [V0.5](testing/v0.5/README.md).

- `docker compose up --build -d`
- Docker container health check
- Full Docker-backed local MVP verification chain
- JavaScript SDK TypeScript build through `npm.cmd run build`
- DeepSeek real BYOK LLM validation for extraction, prompt import, and `llm_judge`
- Human review gate for experience/cognition/skill decisions
- Project-level MVP scenario harness through `scripts/verify_project_mvp.py`

## Earlier verification gap

- Real external GLM behavior. DeepSeek OpenAI-compatible behavior is verified.

## Deliberately Out Of MVP Scope

- Redis
- Separate worker process
- Vector database
- Graph cognition
- Multi-tenant permissions
- Dashboard
- Prompt versioning
- Automatic re-exam
- External skill registry live lookup
- `GET /v1/exams/{exam_id}`
