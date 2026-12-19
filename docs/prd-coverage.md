# PRD Coverage

Updated 2026-12-19. V0.5 is a local developer preview. The [evidence report](testing/v0.5/README.md) lists outstanding acceptance criteria.

## V0.5.1 research scope

[Core value studies](testing/v0.5.1/README.md) use public development tasks to check how
much a later worker gains from confirmed outcomes. [Local Python examples](team-standards.md)
exercise a host-supplied role, a reviewed standard and withdrawal. The [context prototype](context-platform.md)
uses the same trusted-host assumption. Production identity, enterprise access control,
independent business trials and acceptance by a maintainer remain open.

## Current delivery

| PRD area | What is available | Evidence |
| --- | --- | --- |
| §26.2 retrieval | Exact scope and risk checks, optional SQLite FTS5, rebuild and fallback, prompt budgeting and recorded selection reasons | [Comparison](handoffs/2026-12-18-v0.4-retrieval.md), [final replay](testing/v0.5/retrieval-final.json) |
| §26.3 embedding | Offline wheel and source build, shared engine, grouped reports, template packaging, side-by-side migration | [Core handoff](handoffs/2026-12-18-v0.4.1-embedded.md), [HTTP parity tests](../tests/test_embedded_engine.py) |
| §26.4 project tools | Project-bound CLI, six stdio tools, installable Codex Skill, separate maintenance decisions | [Usage](developer-preview.md), [stdio test](../tests/test_project_mcp.py), [CLI regression](../tests/test_project_cli.py) |

The preview retains recency by default. Selection tests cannot establish real reductions in repeated mistakes or editing. V0.6 historical expansion and V0.9 team authorization remain outside this delivery.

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
