# Quickstart

For the local CLI, embedded Python and Codex workflow, start with the
[V0.5 preview guide](developer-preview.md). These steps start an independent HTTP service.

Run from the repository root on a trusted local machine. The service migrates its
configured SQLite database on first open. For an existing project, read the
[upgrade steps](#upgrading-an-existing-database) first.

Use a new database for a first trial. In PowerShell, leave this terminal running.

```powershell
python -m pip install -e ".[server]"
$env:AGL_DATABASE_URL = "sqlite:///./data/trial-" + [guid]::NewGuid().ToString("N") + ".db"
$env:AGL_LLM_PROVIDER = "deterministic"
python -m uvicorn server.main:app --host 127.0.0.1 --port 8000
```

Alternatively, Compose uses the project data volume and defaults from `.env.example`.
It forwards the optional `AGL_AUDIT_TOKEN` from the shell or Compose `.env`.

```powershell
docker compose up --build
```

Call `POST /v1/guidance` with an `agent_id`, `domain`, `intent`, `context`, and `risk_level`. The first response returns seed skills that can be injected into an agent system prompt.

The Python SDK exposes:

```python
from agent_growth import AgentGrowthClient

client = AgentGrowthClient("http://localhost:8000")
guidance = client.get_guidance(
    agent_id="support_agent",
    domain="customer_support",
    intent="refund_question",
    context={"message": "I want a refund"},
    risk_level="medium",
)

system_prompt = guidance.to_prompt()
```

In another shell, run `python scripts/verify_local_mvp.py` to populate an example
scope and check the learning loop. When the optional audit token is enabled, make
it available as `AGL_AUDIT_TOKEN` in the verification shell. The script only sends it
to a loopback audit endpoint. Follow the [linked SDK example](archive/developer-preview-v0.5.1.md#use-guidance-in-your-agent)
for execution records and review.

## Upgrading an existing database

1. Stop writes to the old service and keep the original database and its associated
   files together. Keep a separate backup under your normal project access controls.
2. Run the preview from this checkout, substituting the actual database file path.

   ```powershell
   python -m scripts.check_upgrade .\data\agent_growth_layer.db
   ```

3. The command opens the source read-only. It creates a **private database copy**
   and a count-only report in a new `data/upgrade-check/<run>/` directory. It opens
   the copy twice, checks SQLite integrity, foreign keys, table counts and evidence
   references, and reports legacy skills flagged for review. Keep the copy private.
4. To try the upgraded copy, set `AGL_DATABASE_URL` to
   `sqlite:///./data/upgrade-check/<run>/upgraded.db` with the printed run directory.
   Start Uvicorn as above. Query `GET /v1/audit/migrations` with the three scope fields.
   Historical exams lacked a version binding. Affected skills move to `candidate`
   and require a new evidence-backed exam and review. Rebuild from valid sources
   if an old reference no longer exists. High-risk candidate cognitions require review.
5. Confirm the [audit summary](api.md#audit) and a representative task before routing
   any new work to that copy. The migration is forward-only. For rollback stop the new
   process and restart the previous code against the unchanged original. Keep any writes
   to the trial copy separate for reconciliation. Never open the upgraded file in an older server.

Schema 3 adds a rebuildable local index and diagnostic fields. For a trusted,
backed-up service database use `python -m scripts.rebuild_index path/to/service.db`.
For a project initialized by `agl init`, run `agl index rebuild` from its root.
Keep those stores separate.

The audit token protects evaluation and selected read routes. The current service assumes one trusted
project and has no team-level access controls. [Details](api.md#access-and-scope).
