# Documentation

## V0.5.1 value study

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
- `prd-coverage.md`: Current PRD implementation coverage.
- [V0.3.1 verification and three-arm baseline](testing/v0.3.1/README.md) includes a real failed command, its successful rerun and 45 simulated tasks.
- [Local model results](testing/v0.3.1/models/README.md) record 270 constrained decisions, missed exceptions, token use and per-task evidence.
- [V0.3.1 engineering handoff](handoffs/2026-12-17-v0.3.1-trace-and-evidence.md) covers reproduction, migration checks and remaining release criteria.
- [SQLite upgrade preview and rollback](quickstart.md#upgrading-an-existing-database) explains how to test on a private copy.
- [Refund retrieval baseline](testing/retrieval/README.md) reproduces the 12-rule cutoff with the original and current selectors.
- `testing/user-value-validation-plan.md`: User-facing developer and enterprise value validation plan.
- [Public retrieval benchmarks](../benchmark/README.md) cover five datasets, offline scoring and the local BM25 baseline.
- [One-correction benchmark](../benchmark/PROTOCOL.md) includes [blind reviews](../benchmark/review/README.md) and [replayable Qwen and Gemma results](../benchmark/results/v2.1.1/README.md). The separate holdout remains sealed.
- `testing/supervised-mvp-test-plan.md`: Supervisor-friendly local engineering acceptance plan.
- `architecture/reference-project-lessons.md`: Lessons from Mem0, LangMem, MemAlign, skill registries, and eval loops.

Implementation handoff files live in `handoffs/` and record what was built, what was verified, and what problems were encountered at each stage.
