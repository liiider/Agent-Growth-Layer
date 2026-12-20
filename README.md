# Agent Growth Layer

[![CI](https://github.com/liiider/Agent-Growth-Layer/actions/workflows/ci.yml/badge.svg)](https://github.com/liiider/Agent-Growth-Layer/actions/workflows/ci.yml)

**V0.6.0 · Python 跨岗位交接** · [产品 PRD](PRD.md) · [架构与复用清单](docs/architecture/README.md) · [逐项验收](docs/prd-coverage.md) · [文档索引](docs/index.md)

**企业保留统一做法，工单保留进度，接手人按自己的权限取最新依据。** 客服交接后，礼品卡若已核销，复核员就查余额账本和冲正记录。仍未核销就查购卡支付记录。有争议则转人工。交接只传工作标识和目的，接手人无需旧会话。

Agent Growth Layer assembles the context for one step of a job. The host owns
identity, current facts, policy and execution. The embedded Python workspace
tracks the handoff, the evidence the operator used and the downstream receipt.

## 用新会话接手一张工单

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
