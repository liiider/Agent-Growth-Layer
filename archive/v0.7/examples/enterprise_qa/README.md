# Enterprise QA Example

This example shows the V0.3.1 enterprise QA pattern for a trusted local fixture.

1. Capture a failed or corrected QA answer as an experience.
2. For high-risk records, review the extracted cognition before using it as a source.
3. Build a candidate skill from repeated QA failure patterns.
4. Check actual output on an independent case. To require approval, set `require_human_review`
   and review the passing `exam_id` and `skill_version` together.
5. Use verified guidance in later enterprise QA runs.

High-risk requests exclude candidate guidance. The [baseline](../../docs/testing/v0.3.1/README.md)
uses synthetic restricted and public records. Keep real access control in the host application.
