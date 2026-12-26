# API

## Access and scope

V0.5 assumes one trusted local project per database. Start on loopback. The scope is the exact
triple `agent_id`, `domain`, `intent`. It selects data and cannot establish caller identity.

Set a non-empty `AGL_AUDIT_TOKEN` to require `Authorization: Bearer <token>` on
`/v1/audit/*`, `POST /v1/evaluate`, feedback reads, skill version snapshots and exam evidence. The default is empty.
Use `AgentGrowthClient(url, audit_token=...)` in Python or `new AgentGrowthClient(url, { auditToken })`
in JavaScript. Only the `audit` resource sends this token. Ordinary resource reads and writes,
including experience bodies, remain local and unauthenticated. Do not expose this version to a shared network.

### IDs and retries

| ID | What to do |
| --- | --- |
| `task_id` | Keep it for the business task. |
| `run_id` | Create a new one for each actual attempt. Keep it on network retries. |
| `event_id` | Use one distinct ID per write within a scope. Reuse the ID with the same body on retry. |
| `guidance_id` | Copy the guidance response's top-level `id` into the outcome. |

Event IDs are optional. A repeated ID with different content or a different operation returns
`409`. Guidance and experience writes for a linked run also deduplicate by run when an event ID
is omitted. Each run permits one guidance response and one outcome. A retry of old guidance
returns `409` if any rule is no longer selectable. Start a new attempt in that case.
Use letters, digits, underscores, dots, colons or hyphens in opaque IDs, up to 128 characters.
Do not use personal data, URLs or credentials as IDs.

Embedded, CLI and MCP retries return the same experience ID with the current extraction
state. Overlapping calls can observe `queued` or `processing` before the first call finishes.
Retry unchanged after completion and require `succeeded` before using cognition IDs.
Replaying a receipt never schedules another extraction. For HTTP, inspect the stored
experience with `GET /v1/experiences/{id}` and use the separate [retry endpoint](#retry-extraction)
only when needed.

## Health

```http
GET /health
```

Response:

```json
{
  "status": "ok"
}
```

## Create Guidance

```http
POST /v1/guidance
```

Use `POST` because guidance requests include structured task context.

Request:

```json
{
  "agent_id": "support_agent",
  "domain": "customer_support",
  "intent": "refund_question",
  "task_id": "refund-42",
  "run_id": "attempt-42-1",
  "event_id": "guidance-42-1",
  "context": {
    "message": "Why was my refund rejected?"
  },
  "risk_level": "medium"
}
```

Abbreviated response, showing one example rule and omitting rendered skill content.

```json
{
  "id": "guide_example",
  "task_id": "refund-42",
  "run_id": "attempt-42-1",
  "policy_version": "scoped-recency-v2",
  "rules": [
    {
      "position": 0,
      "id": "skill_example",
      "version": "0.1.0",
      "layer": "verified",
      "reason": "scope_match_exam_passed",
      "exam_id": "exam_example",
      "evidence_refs": ["cog_example"]
    }
  ],
  "agent_id": "support_agent",
  "domain": "customer_support",
  "intent": "refund_question"
}
```

`guidance` contains `verified_skills`, `candidate_skills`, `seed_skills`, `error_patterns`,
`output_guidance` and `tool_policy`. The ordered `rules` describe the server selection.
Use the rendered instructions from `guidance`. High-risk requests exclude candidates.
No LLM is called for selection. Supply both task IDs together or omit both for legacy calls.

With `AGL_RETRIEVAL_STRATEGY=bm25`, `context.message` selects the most relevant eligible
items under `scoped-bm25-v1`. An empty context or unavailable index falls back to scoped
recency. A valid search without matches returns mandatory guidance only. The default
limit is 10 per trust tier before deduplication. The default budget of 2,048 estimated
tokens uses the rendered UTF-8 byte length divided by three, rounded up. Mandatory
guidance survives an overrun. See `sources.guidance[].diagnostics` in the audit trace.

Seed selection follows these rules.

- Skills matching the requested `domain` are returned first.
- `general` skills are included as fallback guidance.
- Clearly unrelated domain-specific skills are excluded from the guidance response.

## Evaluate recorded runs

`POST /v1/evaluate` accepts a scope and named lists of recorded run IDs.

```json
{
  "agent_id": "support_agent",
  "domain": "customer_support",
  "intent": "refund_question",
  "groups": {"before": ["attempt-1"], "after": ["attempt-2"]}
}
```

Use `client.audit.evaluate(**request)` in Python or `client.audit.evaluate(request)` in
TypeScript. The same request works with `GrowthEngine.evaluate(**request)`. Up to 16
groups of 500 runs are accepted. A run may occur only once across groups. Reports read
one snapshot. They never execute code supplied in the request.

Each entry under `groups` has sample, scored, passed, failed, timeout and error counts,
`pass_rate`, failed run IDs and reasons, `missing_runs`, `missing_experiences` and
`unknown_results`. The pass-rate denominator includes timeouts and errors, excludes
unknown and missing outcomes and yields null when empty. Negative feedback can override a
reported success. `missing_execution` counts recorded tasks without execution references.
`injected` counts non-empty confirmations. An omitted confirmation increments
`injection_unknown`, while an explicit empty list counts as known.

The optional experience metadata booleans `human_edited` and `repeat_error` supply
observations for `human_edits` and `repeat_errors`. A human correction or manual override
also confirms an edit. Each returns `count`, `observed` and a nullable `rate`.
Omission leaves the observation unknown. Compare with [the shared contract tests](../tests/test_embedded_engine.py).

## List Seed Skills

```http
GET /v1/seed-skills
```

Returns all built-in seed skills.

## Get Seed Skill

```http
GET /v1/seed-skills/{id}
```

Returns a single seed skill or `404` when the ID is unknown.

## Create Experience

```http
POST /v1/experiences
```

Request:

```json
{
  "agent_id": "support_agent",
  "domain": "customer_support",
  "intent": "refund_question",
  "task_id": "refund-42",
  "run_id": "attempt-42-1",
  "guidance_id": "guide_example",
  "event_id": "outcome-42-1",
  "injected_rules": [{"id": "skill_example", "version": "0.1.0"}],
  "execution_refs": ["local-record-42-1"],
  "user_input": "我要退款，为什么不给退？",
  "agent_output": "根据平台规则，订单超过7天不能退款。",
  "tools_used": ["policy_search"],
  "retrieved_context": ["退款规则分地区适用，不同地区售后政策不同。"],
  "feedback": "回答错误，必须先确认地区和订单状态。",
  "result_status": "corrected",
  "risk_level": "medium",
  "metadata": {
    "region": "unknown",
    "order_status": "unknown"
  }
}
```

Response:

```json
{
  "experience_id": "exp_...",
  "status": "received",
  "extraction_status": "queued"
}
```

Replace the sample IDs with actual IDs. The host records the ordered subset of rule versions
it actually injected. Send `[]` to confirm none, omit the field or send `null` for unknown.
Returning a rule never establishes injection or success. Execution references should be
opaque local evidence IDs or content digests. No remote file is fetched.

The server returns `queued` immediately and uses FastAPI background tasks for extraction.
Poll the experience until `succeeded` or `failed` with a timeout. To record an unlinked legacy
experience omit all three linking IDs and the injection field. Linked experiences inherit
the guidance risk unless they raise it. A scope mismatch, risk downgrade or unreturned
rule version gives `409`. Incomplete links give `422`.

## Get Experience

```http
GET /v1/experiences/{id}
```

Returns the stored experience and any generated `cognition_ids`.

## Retry Extraction

```http
POST /v1/experiences/{id}/extract
```

Accepts an optional body such as `{"event_id":"extract-42-2"}`. A successful re-extraction
replaces the current cognition ID and keeps the previous cognition for audit. Skills tied
to a superseded source are withheld from new guidance. Build and test a new skill from the current source.

## Feedback

```http
POST /v1/feedback
GET /v1/feedback/{id}?agent_id=support_agent&domain=customer_support&intent=refund_question
```

```json
{
  "event_id": "correction-42-1",
  "experience_id": "exp_example",
  "feedback_type": "human_corrected",
  "content": "Check region and order status before applying the policy."
}
```

The write returns a `feedback_id`. Later feedback is a separate record. To teach the current
extractor a correction during capture, supply `feedback` on the original experience.
Reading feedback text requires the full scope. The audit index only lists references and metadata.

## Cognitions

```http
GET /v1/cognitions
GET /v1/cognitions/{id}
PATCH /v1/cognitions/{id}/status
```

List supports optional filters:

- `agent_id`
- `domain`
- `intent`
- `status`
- `limit`

High-risk cognitions start in `needs_review`. Use a review to approve them before building.
Direct status updates cannot verify cognitions or lift quarantine.

## Import Prompt

`POST /v1/skills/import_prompt` accepts the three scope fields, a `prompt` and optional
`event_id`. It produces an unverified candidate with an import reference.

## Build Skill

```http
POST /v1/skills/build
```

Request:

```json
{
  "agent_id": "support_agent",
  "domain": "customer_support",
  "intent": "refund_question",
  "name": "Refund Policy Handling",
  "cognition_ids": ["cog_..."]
}
```

Response:

```json
{
  "skill": {
    "id": "skill_...",
    "status": "candidate",
    "weight": "medium",
    "latest_exam": null
  }
}
```

## Skills

```http
GET /v1/skills
GET /v1/skills/{id}
PATCH /v1/skills/{id}
PATCH /v1/skills/{id}/status
```

`GET /v1/skills/{id}` returns the current version and its `latest_exam`.
Building requires distinct, active, same-scope cognition IDs. Updating `name`, `procedure`,
`constraints` or `output_guidance` creates a new patch version in `candidate` with no current
grade. An identical edit keeps the version. Pass `skill_version` for an optimistic version
check. Manual status updates are limited to `quarantined` or `deprecated`. Only quarantine
may interrupt testing or a pending review. A quarantined skill cannot be reactivated.

## Run Exam

```http
POST /v1/skills/{skill_id}/exam
```

Use the version returned by the build or edit. Here is a synthetic fixture for a local check.

```json
{
  "event_id": "exam-42-1",
  "evaluator": "checks",
  "skill_version": "0.1.0",
  "case_version": "refund-practice-v1",
  "require_human_review": true,
  "cases": [
    {
      "input": "I want a refund",
      "execution_id": "practice-42",
      "actual_output": "Please confirm your region and order status first.",
      "expected_behavior": ["region", "order status"],
      "forbidden_behavior": ["refund approved"]
    }
  ]
}
```

A successful response includes the following fields. Evidence digests are abbreviated.

```json
{
  "exam_id": "exam_example",
  "skill_id": "skill_example",
  "skill_version": "0.1.0",
  "case_version": "refund-practice-v1",
  "evidence_refs": ["sha256:..."],
  "previous_status": "candidate",
  "completed": true,
  "score": 1.0,
  "passed": true,
  "failures": [],
  "new_status": "needs_review"
}
```

Only `candidate` and `failed` versions can enter `testing`. A completed grade needs
a score of at least 0.75 and no failed checks. Each case needs an input, nonblank
expectations and a captured `actual_output` or `tool_result` string. A reference alone
cannot earn a grade. The server hashes the case definitions when `case_version` is omitted.

| Evaluator | Additional rules |
| --- | --- |
| `checks` | Checks all required and forbidden literal substrings in the recorded output and tool text after Unicode, case and whitespace normalization. Each failing case blocks promotion. |
| `manual_score` | Include a numeric `score` between 0 and 1, a named `reviewer` and a nonblank `rationale`. Example fields are `"score": 0.9`, `"reviewer": "demo-grader"`, `"rationale": "Both checks appear in the captured answer."` |
| `llm_judge` | Uses the configured provider to assess the evidence. Omit `score` for both automated evaluators. A provider failure cannot be overridden by a caller-supplied score. |

Explicitly forbidden observations block passing in all modes. Missing evidence,
contradictory criteria or judge failures produce `completed=false`, `score=null`,
`passed=false` and a reason in `failures`. Inspect these fields even on HTTP 200.
An unsuccessful attempt exits testing as `failed` unless interrupted by quarantine.
A stale version or ineligible source returns `409`. Invalid field types return `422`.

A passing exam normally verifies the skill. Setting `require_human_review` keeps
the skill at `needs_review` after passing. The requirement survives failed exams,
revision and retry. The caller supplies evidence and reviewer identity. There is
no independent attestation of who executed the task.

## Human Review

```http
POST /v1/reviews
```

```json
{
  "event_id": "approval-42-1",
  "object_type": "skill",
  "object_id": "skill_example",
  "skill_version": "0.1.0",
  "exam_id": "exam_example",
  "decision": "approve",
  "reviewer": "demo-reviewer",
  "notes": "Checked the captured answer against the refund procedure."
}
```

Skill approval, rejection and revision require the current passing exam ID and
version in `needs_review`. Approval checks active sources again. Rejection moves
to `failed`, revision to `candidate`. Quarantine can also interrupt an exam.
Cognition decisions can approve, deprecate or quarantine. Experience reviews are
recorded without changing status. Omit version and exam IDs for those two object types.

## Audit

```http
GET /v1/audit/run/attempt-42-1?agent_id=support_agent&domain=customer_support&intent=refund_question
GET /v1/audit/guidance/{id}
GET /v1/audit/experience/{id}
GET /v1/audit/cognition/{id}
GET /v1/audit/skill/{id}?version=0.1.0
GET /v1/audit/summary?agent_id=support_agent&domain=customer_support&intent=refund_question
GET /v1/audit/migrations?agent_id=support_agent&domain=customer_support&intent=refund_question
GET /v1/skills/{id}/versions/{version}
GET /v1/skills/{id}/exams/{exam_id}/evidence
```

Run lookup, summary and migrations require all three scope fields. For other audit
lookups, specify all three or omit them. A conflicting scope yields `404`.
Use `version` only with a skill. Omit it to include history, even unbound legacy exams.

* From a run, inspect `sources.guidance[].rules`, `sources.experiences[].injected_rules`,
  output digests, execution references and feedback IDs. Raw feedback, requests,
  outputs and review notes stay outside the audit index.
* From an experience or cognition, follow `sources.skills` to derived versions.
  Skill audit links the original cognitions and experiences, grades, reviews,
  transitions and later guidance. The version endpoint returns a content snapshot.
  The exam evidence endpoint returns the submitted cases and rationale.
* Summary counts linked and unlinked experiences separately. `confirmed` includes
  explicit empty lists. `injection_unknown` counts linked outcomes with no confirmation.
  Only compare runs whose execution and linkage are known.
* Migrations list the old status, reason and current status for each legacy skill
  held back for a new exam and review.

For a complete SDK walkthrough, run the [archived example](archive/developer-preview-v0.5.1.md#use-guidance-in-your-agent).
The [recorded failure and replay](testing/v0.3.1/README.md) demonstrate how to inspect an older version.
