export type Scope = { agent_id: string; domain: string; intent: string }
export type Task = { task_id?: string; run_id?: string; event_id?: string }
export type RuleRef = { id: string; version: string }
export type SelectedRule = RuleRef & {
  position: number
  layer: 'verified' | 'candidate' | 'seed'
  reason: string
  evidence_refs: string[]
  exam_id?: string | null
}
export type GuidanceRequest = Scope & Task & {
  context?: Record<string, unknown>
  risk_level?: 'low' | 'medium' | 'high'
}

type Rule = {
  id?: string
  name?: string
  weight?: string
  applies_when?: string[]
  instructions?: string[]
  constraints?: string[]
  evidence_refs?: string[]
  exam_score?: number | null
  latest_exam?: { score?: number | null }
  [field: string]: unknown
}

export type GuidancePayload = {
  verified_skills?: Rule[]
  candidate_skills?: Rule[]
  seed_skills?: Rule[]
  error_patterns?: string[]
  output_guidance?: string[]
  tool_policy?: string[]
  [field: string]: unknown
}

export type GuidanceResponse = {
  id?: string
  task_id?: string | null
  run_id?: string | null
  policy_version?: string
  rules?: SelectedRule[]
  guidance: GuidancePayload
}

export class Guidance {
  readonly id?: string
  readonly task_id?: string | null
  readonly run_id?: string | null
  readonly policy_version?: string
  readonly rules: SelectedRule[]

  constructor(readonly guidance: GuidancePayload, response?: GuidanceResponse) {
    this.id = response?.id
    this.task_id = response?.task_id
    this.run_id = response?.run_id
    this.policy_version = response?.policy_version
    this.rules = response?.rules ?? []
  }

  get guidanceId(): string | undefined {
    return this.id
  }

  toPrompt(): string {
    const data = this.guidance
    return [
      'Runtime Guidance',
      renderSection('Verified', data.verified_skills),
      renderSection('Candidate', data.candidate_skills),
      renderSection('Seed', data.seed_skills),
      bullets('Error Patterns to Avoid', data.error_patterns) || 'Error Patterns to Avoid:\nNone.',
      bullets('Output Guidance', data.output_guidance),
      bullets('Tool Policy', data.tool_policy),
    ].filter(Boolean).join('\n\n')
  }
}

export class GuidanceResource {
  constructor(private readonly baseUrl: string) {}

  async get(request: GuidanceRequest): Promise<Guidance> {
    const response = await fetch(`${this.baseUrl}/v1/guidance`, {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ context: {}, risk_level: 'low', ...request }),
    })
    if (!response.ok) {
      throw new Error(`Guidance request failed: ${response.status}`)
    }
    const body: GuidanceResponse = await response.json()
    return new Guidance(body.guidance, body)
  }
}

function bullets(label: string, items?: string[]): string {
  return items?.length ? `${label}:\n${items.map(item => '- ' + item).join('\n')}` : ''
}

type Layer = 'Verified' | 'Candidate' | 'Seed'

function title(layer: Layer, skill: Rule): string {
  const name = skill.name ?? skill.id ?? 'Unnamed Skill'
  if (layer === 'Candidate') {
    return `${name} [Caution: unverified, ${skill.weight ?? 'unknown'} weight]`
  }
  if (layer === 'Verified') {
    const score = skill.exam_score ?? skill.latest_exam?.score
    return score == null ? `${name} [Verified]` : `${name} [Verified, exam score: ${score.toFixed(2)}]`
  }
  return name
}

function renderSection(layer: Layer, skills: Rule[] = []): string {
  const header = `${layer} Skills:\n`
  if (!skills.length) return header + 'None.'
  const warning = layer === 'Candidate'
    ? 'Candidate Skills are unverified. Use them cautiously.\n\n'
    : ''
  const rendered = skills.map((skill, index) => {
    const constraints = new Set(skill.constraints)
    const steps = [...new Set(skill.instructions)].filter(step => !constraints.has(step))
    return [
      `${index + 1}. ${title(layer, skill)}`,
      ...(skill.applies_when ?? []).map(condition => 'Use when: ' + condition),
      bullets('Instructions', steps),
      bullets('Constraints', [...constraints]),
      bullets('Evidence', skill.evidence_refs),
    ].filter(Boolean).join('\n')
  })
  return header + warning + rendered.join('\n\n')
}
