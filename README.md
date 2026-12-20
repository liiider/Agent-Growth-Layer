# Agent Growth Layer · 企业工作交接

[![CI](https://github.com/liiider/Agent-Growth-Layer/actions/workflows/ci.yml/badge.svg)](https://github.com/liiider/Agent-Growth-Layer/actions/workflows/ci.yml)

**换人接手，昨天的建议还能用吗？**

AGL 让不同岗位和 Agent 共用一套交接流程。输入工单号，按接手人的权限重新读取进度、事实与现行制度，给出**这一步该做什么、依据是什么、何时必须停下**。接手人无需上一段对话。

[一页产品说明 PDF](output/pdf/AGL-overview.pdf) · [下载 Windows x64 离线包](https://github.com/liiider/Agent-Growth-Layer/releases/download/starter-v0.6.0-preview.1/AGL-Starter-win-x64.zip) · [三张工单演示](starter/index.html) · [技术接入指南](starter/README.md) · [逐单验收](docs/testing/v0.6/README.md)

![换货单 Q196 原先需要登记替换。制度更新后备用仓调货优先，接手人应改为合单调货。](docs/architecture/handoff-demo.png)

这张换货单的事实没变，旧条款也没有撤销。变化的是**另一条优先级更高的规则开始适用**。只查昨天的引用，工单仍会派错。AGL 让接手人用自己的权限重新取得企业规则表的当前判断，使用旧建议前再复查一次。

## 什么时候值得接入

| 你的工作 | 交接期间可能发生什么 | 接手人需要什么 |
| --- | --- | --- |
| 客服 → 调度复核 | 备用仓条件放宽，原有转寄渠道停用 | 区分改派、暂停和继续，避免照搬上一班的建议 |
| 受理 → 礼品卡售后 | 顾客刚刚核销了卡 | 改查余额账本和冲正记录，未核销时仍查购卡支付记录 |
| 维修 → 备件审核 | 保修状态或审批权限变化 | 在新会话按设备单号重读凭证，缺证时交回原流程核实 |

前两项有可复跑的模拟，第三项展示同一接口如何换业务字段。**适合试点**的团队经常跨岗位交接，条件变化会改变处理方式，原系统还能按身份返回当前事实和版本。只有聊天记录时，先补齐可信来源。已有系统能统一取材、复查、追溯结果时，沿用现有流程即可。

## 和已有工具怎样分工

| 团队现在要解决的问题 | 可以直接复用 | AGL 在交接时补上的一步 |
| --- | --- | --- |
| 过去说过什么，资料放在哪里 | [Mem0](https://docs.mem0.ai/core-concepts/how-it-works) 的记忆、[OpenViking](https://github.com/volcengine/OpenViking) 的上下文管理 | 从本单和接手人出发，按当前权限与步骤选择必需材料 |
| 哪一段原文相关 | [SAG-Wiki](https://github.com/Zleap-AI/SAG-Wiki) 或企业搜索 | 对照授权原件，需要时才展开原文 |
| 流程停在哪，按制度如何办理 | [LangGraph](https://docs.langchain.com/oss/python/langgraph/interrupts) 的任务恢复、[Camunda](https://docs.camunda.io/docs/components/modeler/bpmn/business-rule-tasks/) 或现有规则表 | 恢复时复查旧判断，将采用的依据与下游回执关联 |

**交付的是一套可复用的接入约定。** 技术团队把授权取数和规则结果接一次，各个 Agent 共用读取、复查两个工具。企业系统继续负责身份、规则计算、业务写入和审批。要记录实际采用及独立回执，由宿主接入 Python SDK。

上表说明分工。套件直接支持本地 JSON、固定 HTTPS 接口和 MCP，可核对 SAG-Wiki 单段检索结果。其他项目均为可复用的例子，未内置专用连接器。

## 有什么证据

在[同一批 25 张模拟工单](research/handoff/README.md)上换一版制度，9 份旧建议应当失效，另 16 份仍然有效。

| 复查方式 | 拦下失效建议 | 漏掉失效建议 | 保留有效建议 |
| --- | ---: | ---: | ---: |
| 只查上次引用和动作 | 5 / 9 | 4 | 16 / 16 |
| 原规则表完整重算 | 9 / 9 | 0 | 16 / 16 |
| AGL 接入原规则表 | 9 / 9 | 0 | 16 / 16 |

**完整重算和 AGL 判断相同。** 这组对照验证了为什么交接时要重读当前规则。两版制度下的 50 次模拟办理另有 49 次接单、1 次暂停。接单只说明下游收到任务。是否值得部署，要用本企业的退回率和扣除接入维护成本后的净工时判断。[查看验收边界](docs/prd-coverage.md)

## 怎样开始

- **看产品**。下载仓库后用浏览器打开 `starter/index.html`，选择改派、暂停和继续三种情形，再按自己的工作流判断是否适用。页面无需联网。
- **Windows x64 离线试用**。从[发布页](https://github.com/liiider/Agent-Growth-Layer/releases/tag/starter-v0.6.0-preview.1)获取离线包和 SHA-256 校验文件。完整解压后打开 `index.html`，双击 `demo.cmd` 复跑对照，无需另装 Python 或模型。
- **从源码运行**。在仓库根目录使用 Python 3.11 或更高版本。

```powershell
python -m pip install -e ".[mcp]"
python -m starter demo --summary
python -m starter get Q196 --expand
python -m starter mcp-config
```

已有授权接口能返回一份包含进度、事实、规则判断和版本的记录时，按[接入指南](starter/README.md)修改字段映射即可。若数据分散在多个系统，需要企业先在服务端聚合。Agent 每次换岗调用 `get_context`，同一身份沿用旧建议前调用 `recheck_context`。工具只读，最终提交时仍由业务系统校验版本。

[V0.6 产品范围](PRD.md) · [架构与复用清单](docs/architecture/README.md) · [文档索引](docs/index.md)

<details>
<summary>用 Python SDK 跨进程接手礼品卡工单，验证业务写入和回执</summary>

### 用新会话接手一张工单

在仓库根目录用 Python 3.11 或更高版本运行。每条命令启动独立进程。每次演练选一个新目录，不需要模型、搜索服务或 API 密钥。

```powershell
python -m pip install -e .
python -m examples.context_handoff data/gift-01 intake
python -m examples.context_handoff data/gift-01 redeem
python -m examples.context_handoff data/gift-01 review
python -m examples.context_handoff data/gift-01 confirm
```

复核时应得到 `pending` 和 `balance`。换目录跳过 `redeem`，应得到 `pending` 和 `paid`。队列确认后变为 `accepted`，重发同一回执只记一次。这里的接单只表示进入复核队列，示例没有退款权限。

把[示例宿主](examples/context_handoff.py)的 `read` 换成企业的授权读取，在实际提交处同时核对工单、规则和授权版本。仅把 `Packet.text` 与允许的工具给执行者。详见[接入约定](docs/architecture/README.md)。

执行 `python -m scripts.verify_context data/replay-01` 可用[既有虚构工单](research/handoff/README.md)复跑两版制度下的 50 次交接。[验收报告](docs/testing/v0.6/README.md)列出例外、暂停和旧建议复查结果。没有企业工时或生产收益数据。

</details>

<details>
<summary>V0.5.1 preview · local examples, guidance, SDKs and HTTP quickstart</summary>

### Can the next shift avoid the same mistake?

A support agent missed the redemption ledger. A second worker can flag that source,
an independent owner can check the evidence and the next authorized worker can
use the reviewed correction. A purchase without redemption keeps its own procedure.
Withdrawal stops new suggestions and preserves the original receipt.

Try the [local simulations](docs/team-standards.md) after installing the package.
The first two use new SQLite databases. The third plans seven reviews for two
roles, checks an exception and identifies the previous suggestion to revisit.
All identities are fictional.

```powershell
python examples/team_standard.py ("data/standard-" + [guid]::NewGuid().ToString("N") + ".db")
python examples/reviewed_sources.py ("data/sources-" + [guid]::NewGuid().ToString("N") + ".db")
python -m examples.comparison_reviews
```

These opt-in Python APIs depend on a trusted host for identity, permissions, evidence
and execution. A maintained decision table given the same facts can make the same
choices. The [public experiments](docs/testing/v0.5.1/README.md) report what changed
after feedback, which correct cases were lost and how much inference was used.
Results vary by workflow. Keep scoped recency as the default.

### Try it without a running service

From a checkout in a fresh Python 3.11+ environment, run the [offline example](examples/embedded_growth.py).
It uses synthetic review evidence in a new database.

```powershell
python -m pip install .
python examples/embedded_growth.py ("data/embedded-" + [guid]::NewGuid().ToString("N") + ".db")
```

To use the CLI, change to a **new, trusted trial project** and initialize it once.

```powershell
agl --version
agl init
agl doctor
agl guide --task-id change-1 --run-id attempt-1 --message "Check a code change" --risk-level medium
agl evidence run attempt-1
agl report
```

For Codex, `agl skill install` adds a project-local [Skill](skills/agent-growth/SKILL.md).
The optional `.[mcp]` extra provides `agl mcp` over stdio. Read the [full workflow](docs/developer-preview.md)
before recording private tasks. Use a different run ID for each new attempt. The preview
defaults to scoped recency. BM25 is opt-in while behavioral evidence is incomplete.

## Why This Exists

When a team corrects an agent, later runs may still repeat the mistake or apply
the correction to a valid exception. AGL keeps the evidence, the rule review and
the later outcome together so a maintainer can measure that trade-off.

Use independently confirmed outcomes from ordinary work to measure whether a
practice still helps. An extra test can fill a gap in that evidence. Publishing
a rule through the preview still requires its configured checks and owner review.

The model weights stay unchanged. The trace distinguishes guidance returned by AGL,
injection confirmed by the host and the final task outcome.

## Who Should Try It

Use this project if you are building:

- customer support agents
- coding agents
- enterprise QA agents
- workflow agents that repeat similar tasks
- internal assistants that need policy, permission, or process discipline

The evaluation asks whether an agent repeats fewer mistakes without losing previously
correct exceptions. Check results by task type and model before enabling a rule.

## What the preview includes

- Embedded Python `GrowthEngine.context()` for scoped context assembly, handoffs and rechecks
- Embedded Python `GrowthEngine` with `guide`, `learn` and grouped `evaluate`
- Opt-in local `standards` and `confirmations` for scoped handovers and source review
- Offline evidence budget proposals with an explicit fallback and no automatic deployment
- Project-bound CLI, six optional MCP tools and a Codex Skill
- Scope and risk checks, optional SQLite FTS5 ranking and a prompt budget
- Optional FastAPI service
- SQLite local storage
- Docker Compose configuration
- seed skill YAML templates
- `POST /v1/guidance`
- `guidance.to_prompt()`
- experience capture
- cognition extraction
- feedback API
- prompt import
- skill builder
- execution-backed checks, manual scoring and optional LLM judging
- human review gate
- verified guidance
- task, run and rule-version audit, including confirmed injections and corrections
- Python SDK
- JavaScript/TypeScript SDK source
- customer support, coding agent, and enterprise QA examples
- deterministic local defaults
- optional BYOK OpenAI-compatible LLM adapter for extraction, prompt import, and `llm_judge`

## HTTP quickstart

Use a trusted local machine. This development version upgrades SQLite on first open.
For an existing project, start on a copy and follow the [upgrade notes](docs/quickstart.md#upgrading-an-existing-database).
The [V0.5 report](docs/testing/v0.5/README.md) distinguishes the two-session coding
trial from simulations, controlled model choices and retrieval scores. In the
three-scenario trial both small models answered fewer tasks correctly with AGL
than with either control, as in the [earlier baseline](docs/testing/v0.3.1/models/README.md).
In a separate comparison, BM25 missed a rule and Gemma chose a simulated disclosure
on a request it had refused with recency. Keep permission checks in the host application.

Install the `.[server]` extra for a [local Uvicorn process](docs/quickstart.md).
The Compose configuration passed validation. Container startup remains untested for this preview.

```powershell
docker compose up --build
```

Check health:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
```

Request guidance:

```powershell
Invoke-RestMethod -Method Post `
  -Uri http://127.0.0.1:8000/v1/guidance `
  -ContentType "application/json" `
  -Body '{
    "agent_id": "support_agent",
    "domain": "customer_support",
    "intent": "refund_question",
    "context": {"message": "Why was my refund rejected?"},
    "risk_level": "medium"
  }'
```

The response includes the guidance `id`, ordered `rules`, `policy_version` and these fields under `guidance`:

- `seed_skills`: cold-start guidance shipped with the project
- `candidate_skills`: learned guidance that still needs validation
- `verified_skills`: guidance that passed exam/review

## Use Guidance In Your Agent

Install the Python SDK locally:

```powershell
python -m pip install -e ".[dev]"
```

Run the following Python blocks in order. This local fixture prepares a prompt but never sends it to a model.

```python
import os
import time
from uuid import uuid4

from agent_growth import AgentGrowthClient

client = AgentGrowthClient("http://127.0.0.1:8000", audit_token=os.getenv("AGL_AUDIT_TOKEN"))
scope = dict(agent_id="support_agent", domain="customer_support", intent="refund_question")
task = dict(task_id="refund-example", run_id=uuid4().hex)
guidance = client.get_guidance(
    **scope, **task,
    context={"message": "Why was my refund rejected?"},
    risk_level="medium",
)

system_prompt_addition = guidance.to_prompt()
print(system_prompt_addition)
```

Keep `task_id` for a retry and issue a new `run_id` for each attempt. Resend the same IDs and body on a network retry. The host decides which rules to inject.

## Learn From An Experience

Create an experience when an agent makes a mistake or receives useful correction:

```python
experience = client.experiences.create(
    **scope, **task,
    guidance_id=guidance.id,
    injected_rules=[],  # This fixture sent none of the prepared prompt.
    user_input="Why was my refund rejected?",
    agent_output="Refunds are not available after seven days.",
    feedback="Must confirm region and order status before applying refund rules.",
    result_status="corrected",
    risk_level="medium",
)
```

When the host actually sends rules, pass the `id` and `version` of each injected rule in order. Omit `injected_rules` if the host cannot confirm. Wait for background extraction before reading the lesson.

```python
experience_id = experience["experience_id"]
for _ in range(100):
    tracked = client.experiences.get(experience_id)
    if tracked["extraction_status"] == "succeeded":
        break
    if tracked["extraction_status"] == "failed":
        raise RuntimeError("Extraction failed")
    time.sleep(0.1)
else:
    raise TimeoutError("Extraction still pending")
```

This example checks a synthetic practice output. Replace it with the captured execution and record a genuine review decision in a real integration.

```python
cognition_id = tracked["cognition_ids"][0]

skill = client.skills.build(
    **scope,
    name="Refund Policy Handling",
    cognition_ids=[cognition_id],
)["skill"]

exam = client.skills.run_exam(
    skill["id"],
    evaluator="checks",
    skill_version=skill["version"],
    case_version="refund-practice-v1",
    require_human_review=True,
    cases=[
        {
            "input": "I want a refund",
            "context": {"region": "unknown", "order_status": "unknown"},
            "actual_output": "Please confirm your region and order status first.",
            "expected_behavior": ["region", "order status"],
            "forbidden_behavior": ["refund approved"],
        }
    ],
)
if not exam["passed"] or exam["new_status"] != "needs_review":
    raise RuntimeError(exam["failures"])
client.reviews.create(
    object_type="skill", object_id=skill["id"],
    skill_version=exam["skill_version"], exam_id=exam["exam_id"],
    decision="approve", reviewer="demo-reviewer",
)
print(client.audit.get("run", task["run_id"], **scope)["sources"]["skills"])
```

Editing the procedure or constraints creates a fresh candidate. Audit the previous version with `client.audit.get("skill", skill["id"], version=skill["version"])`. See the [exam and review contract](docs/api.md#run-exam).

## JavaScript / TypeScript SDK

After building the SDK in `sdk/javascript`, use this ESM example from that directory.

```ts
import { AgentGrowthClient } from './dist/index.js'

const client = new AgentGrowthClient('http://127.0.0.1:8000')
const task = { task_id: 'refund-example', run_id: crypto.randomUUID() }

const guidance = await client.guidance.get({
  ...task,
  agent_id: 'support_agent',
  domain: 'customer_support',
  intent: 'refund_question',
  context: { message: 'Why was my refund rejected?' },
  risk_level: 'medium',
})

console.log(guidance.id, guidance.rules, guidance.toPrompt())
const experience = await client.experiences.create({
  ...task, guidance_id: guidance.id, injected_rules: [],
  agent_id: 'support_agent',
  domain: 'customer_support',
  intent: 'refund_question',
  user_input: 'Why was my refund rejected?',
  agent_output: 'Refunds are not available after seven days.',
  feedback: 'Must confirm region and order status before applying refund rules.',
  result_status: 'corrected',
  risk_level: 'medium',
})
```

Build it:

```powershell
cd sdk\javascript
npm.cmd ci
npm.cmd run build
npm.cmd test
cd ..\..
```

</details>

<details>
<summary>V0.5.1 preview · verification, API reference and configuration</summary>

## Evaluate the guidance preview

These checks cover the existing guidance workflow. The [enterprise handoff criteria](PRD.md)
also require independent business receipts, quality checks and recorded labor costs.

Start with the deterministic value demo:

```powershell
docker compose up --build -d
python examples\value_validation\run.py --base-url http://127.0.0.1:8000
```

The demo uses a customer refund support scenario to show baseline, seed, candidate, and verified guidance side by side.

### 1. User Value Validation

Use this when you want to know whether the project is valuable for a real developer or enterprise team:

- [User-facing MVP value validation plan](docs/testing/user-value-validation-plan.md)

This plan shows how to verify:

- whether a developer can run and integrate the project quickly
- whether `guidance.to_prompt()` is easy to inject
- whether experience changes future guidance
- whether repeated mistakes go down
- whether verified skills outperform candidate guidance
- whether enterprise users can trace guidance back to real evidence

### 2. Engineering Acceptance

Use this when you want to know whether the local MVP implementation is technically healthy:

- [Supervised MVP engineering test plan](docs/testing/supervised-mvp-test-plan.md)

It covers:

- Docker startup
- health check
- local MVP chain
- project-level MVP chain
- Python tests
- Ruff lint
- Python compile check
- JavaScript SDK build
- secret scan

## Local Verification

From the repository with the `dev` extra installed, run a real project test and
recompute the archived preview results without a running service or model credentials.

```powershell
python -m scripts.verify_trace
python -m scripts.verify_preview
```

Run the basic MVP chain:

```powershell
python scripts\verify_local_mvp.py --base-url http://127.0.0.1:8000
```

Run the project-level MVP chain:

```powershell
python scripts\verify_project_mvp.py --base-url http://127.0.0.1:8000
```

Run the standard local checks:

```powershell
python -m pytest
python -m ruff check .
python -m compileall server sdk examples scripts
```

## API Surface

- `POST /v1/guidance`
- `POST /v1/evaluate`
- `GET /v1/seed-skills`
- `GET /v1/seed-skills/{id}`
- `POST /v1/experiences`
- `GET /v1/experiences/{id}`
- `POST /v1/experiences/{id}/extract`
- `GET /v1/cognitions`
- `GET /v1/cognitions/{id}`
- `PATCH /v1/cognitions/{id}/status`
- `POST /v1/feedback`
- `GET /v1/feedback/{id}`
- `POST /v1/skills/import_prompt`
- `POST /v1/skills/build`
- `GET /v1/skills`
- `GET /v1/skills/{id}`
- `PATCH /v1/skills/{id}`
- `PATCH /v1/skills/{id}/status`
- `POST /v1/skills/{id}/exam`
- `GET /v1/skills/{id}/versions/{version}`
- `GET /v1/skills/{id}/exams/{exam_id}/evidence`
- `POST /v1/reviews`
- `GET /v1/audit/summary`
- `GET /v1/audit/migrations`
- `GET /v1/audit/{object_type}/{object_id}`
- `GET /health`

See [docs/api.md](docs/api.md) for request and response examples.

## Seed Skills

Seed skills live in `templates/seed_skills/` and are loaded from YAML at runtime.

Included seed skills:

- Uncertainty Handling
- Permission Sensitive Answering
- Feedback Aware Response
- Tool Result Checking
- Code Change Checklist
- Customer Support Resolution
- Policy Answering
- Medical Safety Boundary

Schema: [docs/seed-skill-schema.md](docs/seed-skill-schema.md)

## Configuration

Copy `.env.example` to `.env` when you need local overrides.
Compose passes the listed AGL settings to the API. Process environment values take
precedence. Set paths as seen by the container and keep real credentials out of Git.

```env
AGL_DATABASE_URL=sqlite:///./data/agent_growth_layer.db
AGL_SEED_SKILLS_DIR=./templates/seed_skills
AGL_AUDIT_TOKEN=
AGL_LLM_PROVIDER=deterministic
AGL_LLM_BASE_URL=
AGL_LLM_API_KEY=
AGL_LLM_MODEL=
AGL_LLM_TIMEOUT_SECONDS=30
AGL_RETRIEVAL_STRATEGY=recency
AGL_RETRIEVAL_LIMIT=10
AGL_PROMPT_BUDGET=2048
```

`AGL_AUDIT_TOKEN` optionally protects evaluation, audit, version, feedback-read and exam-evidence routes.
Other routes, including raw experience reads and writes, assume a trusted local caller.
Keep the service on loopback. See [API access](docs/api.md#access-and-scope).

`POST /v1/guidance` does not call an LLM. Optional BYOK LLM calls are limited to experience extraction, prompt import, and `llm_judge` exams.

See [docs/llm-config.md](docs/llm-config.md).

</details>

## Project Layout

```text
server/                   FastAPI app, API routers, core services, models, storage
sdk/python/agent_growth/   Embedded and HTTP SDKs, CLI, project binding, MCP stdio
skills/agent-growth/       Installable Codex Skill
sdk/javascript/            JavaScript/TypeScript SDK source
templates/seed_skills/     Built-in seed skill YAML files
docs/                      Documentation and validation plans
examples/customer_support/ Customer support integration example
examples/coding_agent/     Coding-agent skill promotion example
examples/enterprise_qa/    Enterprise QA verification example
examples/value_validation/ Deterministic user-value validation demo
tests/                     API and SDK tests
scripts/                   Local MVP verification scripts
```

## Current Boundaries

The following features remain outside this preview.

- Redis
- a separate worker process
- vector storage
- dashboard
- multi-tenant permissions
- external registry live lookup
- prompt versioning
- automatic re-exam
- `GET /v1/exams/{exam_id}`

## Documentation

Start with [docs/index.md](docs/index.md).

Implementation handoff notes live in `docs/handoffs/`.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

MIT
