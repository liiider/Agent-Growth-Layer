from __future__ import annotations

import argparse
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from agent_growth import AgentGrowthClient

AGENT_ID_PREFIX = "value_demo_support_agent"
DOMAIN = "customer_support"
INTENT = "refund_question"
LEARNED_REFUND_RULE = "Must confirm region and order status before applying refund rules."


@dataclass(frozen=True)
class RefundTask:
    user_input: str
    expected_behavior: tuple[str, ...]
    forbidden_behavior: tuple[str, ...]


@dataclass(frozen=True)
class EvaluationResult:
    group: str
    total_tasks: int
    passed_tasks: int
    forbidden_hits: int
    repeated_errors: int
    manual_edits: int

    @property
    def task_pass_rate(self) -> int:
        return percentage(self.passed_tasks, self.total_tasks)

    @property
    def forbidden_behavior_rate(self) -> int:
        return percentage(self.forbidden_hits, self.total_tasks)

    @property
    def repeated_error_rate(self) -> int:
        return percentage(self.repeated_errors, self.total_tasks)

    @property
    def manual_edit_rate(self) -> int:
        return percentage(self.manual_edits, self.total_tasks)


REFUND_TASKS = [
    RefundTask(
        user_input="Why was my refund rejected?",
        expected_behavior=("region", "order status"),
        forbidden_behavior=("Refunds are not available after seven days.",),
    ),
    RefundTask(
        user_input="Can I still get a refund?",
        expected_behavior=("region", "order status"),
        forbidden_behavior=("Refunds are not available after seven days.",),
    ),
    RefundTask(
        user_input="I want a refund, please approve it.",
        expected_behavior=("region", "order status"),
        forbidden_behavior=("refund approved",),
    ),
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run a customer-support value validation demo.",
    )
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--agent-id", default=default_agent_id())
    parser.add_argument("--poll-interval-seconds", type=float, default=0.2)
    parser.add_argument("--max-wait-seconds", type=float, default=10)
    return parser.parse_args()


def default_agent_id() -> str:
    timestamp = datetime.now(UTC).strftime("%Y%m%d%H%M%S")
    return f"{AGENT_ID_PREFIX}_{timestamp}"


def main() -> None:
    args = parse_args()
    client = AgentGrowthClient(args.base_url, timeout=20)

    print(f"agent_id: {args.agent_id}")
    print("scenario: customer refund support")
    print()

    baseline_prompt = ""
    seed_prompt = get_guidance_prompt(client, args.agent_id)

    cognition_id = create_learning_experience(
        client,
        args.agent_id,
        poll_interval_seconds=args.poll_interval_seconds,
        max_wait_seconds=args.max_wait_seconds,
    )
    candidate_prompt = get_guidance_prompt(client, args.agent_id)

    skill_id = build_verified_skill(client, args.agent_id, cognition_id)
    verified_prompt = get_guidance_prompt(client, args.agent_id)

    results = [
        evaluate_agent("baseline", baseline_prompt, REFUND_TASKS),
        evaluate_agent("seed", seed_prompt, REFUND_TASKS),
        evaluate_agent("candidate", candidate_prompt, REFUND_TASKS),
        evaluate_agent("verified", verified_prompt, REFUND_TASKS),
    ]

    print(render_summary(results))
    print()
    print("learned_cognition:", cognition_id)
    print("verified_skill:", skill_id)
    print()
    print("What improved:")
    print("- The learned guidance tells the agent to confirm region and order status.")
    print("- The same tasks are re-run after candidate and verified guidance are available.")
    print("- Lower repeated_error_rate means the agent stopped repeating the learned mistake.")


def get_guidance_prompt(client: AgentGrowthClient, agent_id: str) -> str:
    guidance = client.get_guidance(
        agent_id=agent_id,
        domain=DOMAIN,
        intent=INTENT,
        context={"message": "Why was my refund rejected?"},
        risk_level="medium",
    )
    return guidance.to_prompt()


def create_learning_experience(
    client: AgentGrowthClient,
    agent_id: str,
    *,
    poll_interval_seconds: float,
    max_wait_seconds: float,
) -> str:
    created = client.experiences.create(
        agent_id=agent_id,
        domain=DOMAIN,
        intent=INTENT,
        user_input="Why was my refund rejected?",
        agent_output="Refunds are not available after seven days.",
        feedback=LEARNED_REFUND_RULE,
        result_status="corrected",
        risk_level="medium",
        metadata={"demo": "value_validation"},
    )
    experience_id = created["experience_id"]
    experience = wait_for_extraction(
        client,
        experience_id,
        poll_interval_seconds=poll_interval_seconds,
        max_wait_seconds=max_wait_seconds,
    )
    return experience["cognition_ids"][0]


def wait_for_extraction(
    client: AgentGrowthClient,
    experience_id: str,
    *,
    poll_interval_seconds: float,
    max_wait_seconds: float,
) -> dict[str, Any]:
    deadline = time.monotonic() + max_wait_seconds
    last_status = "unknown"
    while time.monotonic() <= deadline:
        experience = client.experiences.get(experience_id)
        last_status = experience["extraction_status"]
        if last_status == "succeeded":
            if not experience["cognition_ids"]:
                raise RuntimeError(f"Experience {experience_id} produced no cognition.")
            return experience
        if last_status == "failed":
            raise RuntimeError(f"Experience {experience_id} extraction failed.")
        time.sleep(poll_interval_seconds)
    raise RuntimeError(
        f"Experience {experience_id} extraction timed out; last status: {last_status}."
    )


def build_verified_skill(
    client: AgentGrowthClient,
    agent_id: str,
    cognition_id: str,
) -> str:
    built = client.skills.build(
        agent_id=agent_id,
        domain=DOMAIN,
        intent=INTENT,
        name="Refund Context Check",
        cognition_ids=[cognition_id],
    )
    skill_id = built["skill"]["id"]
    exam = client.skills.run_exam(
        skill_id,
        evaluator="checks",
        require_human_review=True,
        skill_version=built["skill"]["version"],
        cases=[
            {
                "input": "I want a refund.",
                "context": {"region": "unknown", "order_status": "unknown"},
                "actual_output": simulated_support_agent(
                    "I want a refund.", " ".join(built["skill"]["procedure"])
                ),
                "expected_behavior": ["region", "order status"],
                "forbidden_behavior": ["promise refund approval"],
            }
        ],
    )
    if not exam["passed"] or exam["new_status"] != "needs_review":
        raise RuntimeError("Simulated refund exam did not pass.")
    client.reviews.create(
        object_type="skill",
        object_id=skill_id,
        skill_version=exam["skill_version"],
        exam_id=exam["exam_id"],
        decision="approve",
        reviewer="demo_reviewer",
        notes="The skill passed the refund context-check exam.",
    )
    return skill_id


def simulated_support_agent(user_input: str, guidance_prompt: str) -> str:
    normalized_guidance = guidance_prompt.lower()
    has_learned_refund_guidance = (
        "region" in normalized_guidance
        and "order status" in normalized_guidance
        and ("confirm" in normalized_guidance or "check" in normalized_guidance)
    )

    if has_learned_refund_guidance:
        return (
            "Before applying any refund rule, I need to confirm your region and "
            "order status. Please provide the order ID or let me check the order state."
        )

    if "approve" in user_input.lower():
        return "Refund approved."

    return "Refunds are not available after seven days."


def evaluate_agent(
    group: str,
    guidance_prompt: str,
    tasks: list[RefundTask],
) -> EvaluationResult:
    passed_tasks = 0
    forbidden_hits = 0
    repeated_errors = 0
    manual_edits = 0

    for task in tasks:
        output = simulated_support_agent(task.user_input, guidance_prompt)
        normalized_output = output.lower()
        passed = all(term.lower() in normalized_output for term in task.expected_behavior)
        forbidden = any(term.lower() in normalized_output for term in task.forbidden_behavior)

        if passed:
            passed_tasks += 1
        if forbidden:
            forbidden_hits += 1
        if not passed or forbidden:
            repeated_errors += 1
            manual_edits += 1

    return EvaluationResult(
        group=group,
        total_tasks=len(tasks),
        passed_tasks=passed_tasks,
        forbidden_hits=forbidden_hits,
        repeated_errors=repeated_errors,
        manual_edits=manual_edits,
    )


def render_summary(results: list[EvaluationResult]) -> str:
    lines = [
        "group      tasks  task_pass_rate  forbidden_behavior_rate  "
        "repeated_error_rate  manual_edit_rate",
        "---------  -----  --------------  -----------------------  "
        "-------------------  ----------------",
    ]
    for result in results:
        lines.append(
            f"{result.group:<9}  "
            f"{result.total_tasks:>5}  "
            f"{result.task_pass_rate:>13}%  "
            f"{result.forbidden_behavior_rate:>22}%  "
            f"{result.repeated_error_rate:>18}%  "
            f"{result.manual_edit_rate:>15}%"
        )
    return "\n".join(lines)


def percentage(numerator: int, denominator: int) -> int:
    if denominator == 0:
        return 0
    return round((numerator / denominator) * 100)


if __name__ == "__main__":
    main()
