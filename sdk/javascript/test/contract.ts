import {
  AgentGrowthClient, Guidance, type RuleRef, type Scope, type SelectedRule,
} from '../dist/index.js'

// A consumer should be able to carry ID/version pairs through the API without casts.
export async function followRun(client: AgentGrowthClient, scope: Scope, chosen: RuleRef[]) {
  const task = { ...scope, task_id: 'work', run_id: 'attempt-1' }
  const guide: Guidance = await client.guidance.get(task)
  const rules: SelectedRule[] = guide.rules
  const prompt: string = guide.toPrompt()
  const outcome = await client.experiences.create({
    ...task, guidance_id: guide.id, injected_rules: chosen,
    execution_refs: ['local-test-1'], event_id: 'failure',
    user_input: 'Run project tests', agent_output: 'A check failed.',
  })
  const experience = await client.experiences.get(outcome.experience_id)
  await client.feedback.create({
    experience_id: experience.id, feedback_type: 'human_corrected', content: 'Report the exit code.',
  })
  const { skill } = await client.skills.build({
    ...scope, name: 'Report the exit code', cognition_ids: experience.cognition_ids,
  })
  const exam = await client.skills.runExam(skill.id, {
    evaluator: 'checks', skill_version: skill.version, require_human_review: true,
    cases: [{ input: 'Check', actual_output: 'exit code 1', expected_behavior: ['exit code'] }],
  })
  if (exam.passed && exam.new_status === 'needs_review') {
    await client.reviews.create({
      object_type: 'skill', object_id: skill.id, decision: 'approve', reviewer: 'fixture',
      skill_version: exam.skill_version, exam_id: exam.exam_id,
    })
  }
  await client.audit.get('run', task.run_id, scope)
  const report = await client.audit.evaluate({ ...scope, groups: { trial: [task.run_id] } })
  const rate: number | null = report.groups.trial.pass_rate
  return { prompt, rules, rate }
}

export const legacy = new Guidance({ seed_skills: [] }).toPrompt()
