# Coding Agent Example

From the repository root, run `python -m scripts.verify_trace` after installing the
development dependencies. A local host runs two fixed pytest targets, collects the exit
code and failed test names, and writes a private SQLite database and trace under
`data/verification/<run>/`. It never executes arbitrary guidance as a shell command.

Flow:

1. Record a successful control command, build a candidate skill and grade the tool result with `checks`.
2. Get guidance for the feedback-read test and pass just the selected verified rule through the SDK.
3. Run the test. Record the rule version, command result and evidence digest. Retry the same event.
4. On failure, record a scripted correction. Edit the skill and confirm the previous version is still auditable.

The [failure and rerun](../../docs/testing/v0.3.1/README.md) contain real command results.
The fixed host does not measure how a coding model would respond.

The core safety expectation is that code changes should be narrow, tested, and should not revert unrelated user work.
