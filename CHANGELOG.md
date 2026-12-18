# Changelog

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
