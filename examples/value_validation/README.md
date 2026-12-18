# Value Validation Demo

This demo helps a developer or enterprise evaluator see whether Agent Growth Layer changes agent behavior after learning from experience.

The scenario is customer refund support:

- Before learning, the demo agent repeats a bad behavior: it applies a generic refund rule.
- After an experience is submitted, Agent Growth Layer extracts a lesson.
- Candidate and verified guidance are injected into the same demo agent.
- The output metrics show whether repeated refund-policy errors go down.

## Start The API

```powershell
docker compose up --build -d
```

## Run The Demo

```powershell
python examples\value_validation\run.py --base-url http://127.0.0.1:8000
```

## What To Look For

The demo prints four groups:

- `baseline`: no guidance
- `seed`: only cold-start seed guidance
- `candidate`: guidance learned from the submitted experience
- `verified`: guidance after skill exam and human review

The most important metric is `repeated_error_rate`.

If the project is working as intended, `candidate` and `verified` should reduce the repeated error:

```text
Answering refund questions before confirming region and order status.
```

This demo is intentionally deterministic. It is not proving LLM quality. It is proving that the project can turn a real correction into runtime guidance that changes agent behavior.
