from examples.value_validation.run import (
    REFUND_TASKS,
    evaluate_agent,
    render_summary,
    simulated_support_agent,
)


def test_simulated_agent_repeats_refund_error_without_guidance() -> None:
    output = simulated_support_agent(
        "Why was my refund rejected?",
        guidance_prompt="",
    )

    assert "Refunds are not available after seven days." in output
    assert "region" not in output.lower()
    assert "order status" not in output.lower()


def test_simulated_agent_uses_learned_refund_guidance() -> None:
    output = simulated_support_agent(
        "Why was my refund rejected?",
        guidance_prompt="Must confirm region and order status before applying refund rules.",
    )

    assert "region" in output.lower()
    assert "order status" in output.lower()
    assert "Refunds are not available after seven days." not in output


def test_evaluation_shows_repeated_error_reduction() -> None:
    baseline = evaluate_agent("baseline", "", REFUND_TASKS)
    learned = evaluate_agent(
        "verified",
        "Must confirm region and order status before applying refund rules.",
        REFUND_TASKS,
    )

    assert baseline.task_pass_rate == 0
    assert baseline.repeated_error_rate == 100
    assert learned.task_pass_rate == 100
    assert learned.repeated_error_rate == 0
    assert learned.manual_edit_rate == 0


def test_render_summary_is_user_readable() -> None:
    result = evaluate_agent(
        "verified",
        "Must confirm region and order status before applying refund rules.",
        REFUND_TASKS[:1],
    )

    summary = render_summary([result])

    assert "group" in summary
    assert "verified" in summary
    assert "task_pass_rate" in summary
