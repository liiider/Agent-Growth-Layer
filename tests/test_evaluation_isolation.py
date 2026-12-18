from pathlib import Path
from typing import cast

from agent_growth import GrowthEngine


def test_grouped_evaluation_isolates_agents_sharing_a_run_id(tmp_path: Path) -> None:
    engine = GrowthEngine(tmp_path / "evaluation.db")
    scope = {"domain": "software_engineering", "intent": "code_change"}
    for agent_id, status in [("alpha", "success"), ("beta", "failed")]:
        task = dict(**scope, agent_id=agent_id, task_id="patch", run_id="shared")
        guidance = engine.guide(**task)
        learned = engine.learn(
            **task,
            guidance_id=guidance.id,
            user_input="Check the patch",
            agent_output="Patch checked",
            result_status=status,
        )
        assert learned["experience_id"]

    def checks_for(agent_id: str) -> dict[str, object]:
        report = engine.evaluate(**scope, agent_id=agent_id, groups={"checks": ["shared"]})
        return cast(dict[str, object], report["groups"]["checks"])

    alpha = checks_for("alpha")
    beta = checks_for("beta")
    for group in (alpha, beta):
        assert group["samples"] == group["scored"] == 1
        assert group["missing_runs"] == group["missing_experiences"] == []

    assert (alpha["passed"], alpha["failed"], alpha["pass_rate"]) == (1, 0, 1.0)
    assert alpha["failures"] == []
    assert (beta["passed"], beta["failed"], beta["pass_rate"]) == (0, 1, 0.0)
    assert beta["failures"] == [{"run_id": "shared", "reason": "failed"}]
