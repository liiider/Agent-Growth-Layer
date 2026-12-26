# Changelog

## 0.7.0 · Read-only GitHub PR handoffs

- Added `agl-pr` to the Python wheel. Discover fixed checkout jobs, approve the checklist and scope, then use two read-only tools from the CLI or MCP. The previous order adapter and SDK remain available.
- Linked evidence to the PR, workflow definition, target and actual execution attempt. Partial reruns can retain earlier jobs. Verify the original receipt before reusing it.
- Added a [20-PR comparison](docs/testing/v0.7/README.md), an optional local Memory lookup and a checked SAG-Wiki result adapter. No GitHub writes, model credentials or new mandatory dependencies.

## 0.6.0 · Embedded cross-role handoffs

- Added a host-supplied reader to the Python context workspace. Each recipient reads the current task, applicable rules and evidence under their own grant. A missing requirement stops the step.
- Added pre-submit rechecks, an explicit adoption record and independent receipts with deduplication, reversals and an owner review queue. The [gift-card host](examples/context_handoff.py) checks all three versions in the business write.
- Added a [cross-process replay](docs/testing/v0.6/README.md) on existing fictional retail orders and a local search fixture. The new path has no additional runtime dependencies. The JavaScript SDK, CLI, HTTP and MCP interfaces retain the earlier guidance behavior.

## 0.5.1 developer preview

- Added a local [context handover prototype](docs/context-platform.md). A trusted host supplies identity and grants. A recipient rebuilds the applicable context from versioned sources.
- Added [positive comparisons](docs/testing/v0.5.1/README.md) with a local Mem0 configuration, retained SAG2 rankings, direct lookups and cached operations. The experimental readers and training code stay out of the installed SDK.
- Added owner lookup and withdrawal of an execution reference used in teaching or assessment. The embedded standard checks both kinds before use. Hosts must retire older clients and handle other workflows and external copies separately.
- Added [reviewed handovers](docs/team-standards.md) to the embedded Python SDK. Owners can examine a small decision table, approve and replace a version, group later corrections and withdraw a standard while keeping past receipts.
- Added batched decisions, strict role and action checks, and conflict detection for late or repeated reports. A host can collect missing references, recheck source permissions and preview an evidence budget on separate calibration data.
- Added lookup of affected requests and offline models after a withdrawal. The host can recheck a model’s registered feedback dependencies against current permissions and approvals before reuse.
- Added a read-only review queue for overlooked sources. Hosts provide scores from other contributors and the original worker’s current permissions.
- Added an offline comparison proposal for recurring two-option tasks. It uses reviewed choices and relative values, and defers on missing or conflicting comparisons.
- Added offline scheduling of comparison reviews under a shared budget. The host can reserve independent tests for each role, disclose conflicts and identify suggestions that would change after a withdrawal.
- Added opt-in per-role exams, a lookup for the required fact and an expected revision check for a single decision or batch. A later correction must retain the role checks of its source.
- Added three [offline examples](examples/) and [public development studies](docs/testing/v0.5.1/README.md). No change to the default guidance strategy or existing approval requirements. Training dependencies stay outside the base installation.

## 0.5.0 developer preview

- Added a project-bound `agl` CLI, six optional stdio MCP tools and an installable Codex Skill. Project exams require a separate review. See the [trial guide](docs/developer-preview.md).
- Added opt-in SQLite FTS5 retrieval, mandatory guidance retention, a shared SDK prompt budget, exact duplicate handling, rebuild support and trace diagnostics. Scoped recency remains the default.
- Shipped the embedded Python `GrowthEngine`, eight packaged seed templates and grouped, read-only evaluation through both SDKs. The HTTP service now uses the `server` or `dev` extra. The base install is sufficient for embedded use.
- Added [preview evidence](docs/testing/v0.5/README.md) separating task execution, lexical simulations, local model choices and public evidence retrieval. Back up existing stores and test the [schema 3 upgrade](docs/quickstart.md#upgrading-an-existing-database) on a private copy.

## 0.3.1 (unreleased)

- Linked tasks, attempts, selected rule versions, host-confirmed injections and feedback. Event replays are scoped and conflict on changed content.
- Added versioned exam evidence, deterministic checks and review bindings. A score alone cannot promote a skill. Revisions require a fresh exam.
- Preserved legacy exam history with a migration report and a read-only upgrade preview. Test an existing database on a copy first.
- Aligned Python and TypeScript guidance rendering and exposed audit helpers. Compose binds to loopback by default.
- Added a real pytest trace and a reproducible three-arm simulation. See the [validation report](docs/testing/v0.3.1/README.md).
- Recorded [270 constrained decisions on two local models](docs/testing/v0.3.1/models/README.md). Full guidance trailed both controls on total correct choices. The default retrieval order remains unchanged.

## 0.1.0

- Added local FastAPI service with SQLite persistence.
- Added seed skill YAML templates and schema validation.
- Added guidance API and prompt formatter.
- Added experience learning, cognition extraction, feedback, prompt import, skills, exams, verified guidance, and audit API.
- Added Python SDK and minimum JavaScript/TypeScript SDK source.
- Added customer support, coding agent, and enterprise QA examples.
