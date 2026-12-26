# Contributing

Agent Growth Layer is local-first and framework agnostic. Keep changes narrow, tested, and evidence-backed.

## Development Setup

```powershell
python -m pip install -e ".[dev]"
python -m pytest tests research/context_assembly
python -m scripts.verify_context data/ci-context
python -m ruff check .
python -m compileall server sdk examples
python -m build
```

Use a fresh directory for each handoff replay. Run `python -m scripts.verify_pr data/ci-pr`
for the frozen public records. The [PR guide](docs/testing/v0.7/README.md) separates offline
checks from optional network measurements. The [order guide](docs/testing/v0.6/README.md)
covers the earlier flow.

For the JavaScript SDK

```powershell
cd sdk/javascript
npm.cmd ci
npm.cmd run build
```

Use `npm.cmd` on Windows if PowerShell blocks `npm.ps1`.

## Design Constraints

For new context work, follow the [PRD](PRD.md) and [architecture](docs/architecture/README.md).
Keep the existing guidance and project interfaces compatible. The checks below
still apply to those interfaces.

- Do not add model calls to `POST /v1/guidance`.
- Do not add Redis, vector storage, or registry live lookup to the guidance hot path.
- Candidate guidance must include `status`, `weight`, and `evidence_refs`.
- Verified guidance must have exam or manual validation evidence.
- Quarantined skills must never enter guidance.
- Keep embedded execution independent of FastAPI, ambient server settings and model credentials.
- Bind MCP once to the launch directory. Expose no path selector, approval or code execution tool.
- Keep project state, execution logs and model files private. Use a new database for each trial.

## Verification Before Completion

Run:

```powershell
python -m pytest
python -m ruff check .
python -m compileall server sdk examples
```

Run the full test suite from the repository. For a package or CLI change, install
the wheel in a separate environment and run the [offline example](examples/embedded_growth.py)
included in the source distribution against a fresh file. Check
`agl doctor` and the optional MCP host with [these steps](docs/developer-preview.md).

If JS SDK files changed, also run:

```powershell
cd sdk/javascript
npm.cmd ci
npm.cmd run build
npm.cmd test
```

If Docker Desktop is running, also run:

```powershell
docker compose up --build -d
Invoke-RestMethod http://localhost:8000/health
```

## Handoff Notes

For each completed stage, add a file under `docs/handoffs/` with:

- scope
- implementation notes
- problems encountered
- verification commands and results
- remaining work
