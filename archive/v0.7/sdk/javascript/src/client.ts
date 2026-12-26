import { GuidanceResource, type RuleRef, type Scope, type Task } from './guidance.js'

export type ExperienceCreateRequest = Scope & Task & {
  guidance_id?: string
  injected_rules?: RuleRef[] | null
  execution_refs?: string[]
  user_input: string
  agent_output: string
  tools_used?: string[]
  retrieved_context?: string[]
  feedback?: string
  result_status?: string
  risk_level?: 'low' | 'medium' | 'high'
  metadata?: Record<string, unknown>
}

export type ExperienceReceipt = {
  experience_id: string
  extraction_status: string
  status: 'received'
}

export type ExperienceRecord = Scope & {
  id: string
  task_id: string | null
  run_id: string | null
  event_id: string | null
  guidance_id: string | null
  injected_rules: RuleRef[] | null
  execution_refs: string[]
  user_input: string
  agent_output: string
  tools_used: string[]
  retrieved_context: string[]
  feedback: string | null
  result_status: string
  risk_level: 'low' | 'medium' | 'high'
  metadata: Record<string, unknown>
  cognition_ids: string[]
  extraction_status: string
  created_at: string
  updated_at: string
}

export class ExperiencesResource {
  constructor(private readonly baseUrl: string) {}

  async create(request: ExperienceCreateRequest): Promise<ExperienceReceipt> {
    const response = await fetch(`${this.baseUrl}/v1/experiences`, {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({
        tools_used: [],
        retrieved_context: [],
        result_status: 'unknown',
        metadata: {},
        ...request,
      }),
    })

    if (!response.ok) {
      throw new Error(`Experience create failed: ${response.status}`)
    }

    return response.json()
  }

  async get(id: string): Promise<ExperienceRecord> {
    const response = await fetch(`${this.baseUrl}/v1/experiences/${encodeURIComponent(id)}`)
    if (!response.ok) throw new Error(`Experience get failed: ${response.status}`)
    return response.json()
  }
}

export type SkillBuildRequest = {
  event_id?: string
  agent_id: string
  domain: string
  intent: string
  name: string
  cognition_ids: string[]
}

export type ExamRequest = {
  evaluator?: 'manual_score' | 'llm_judge' | 'checks'
  event_id?: string
  skill_version?: string
  case_version?: string
  reviewer?: string
  rationale?: string
  score?: number
  cases?: Array<Record<string, unknown>>
  require_human_review?: boolean
}

export type SkillRecord = RuleRef & Scope & {
  name: string
  status: string
  procedure: string[]
  constraints: string[]
  evidence_refs: string[]
  review_required: boolean
  [field: string]: unknown
}

export type ExamResult = {
  exam_id: string
  skill_id: string
  skill_version: string
  case_version: string
  previous_status: string
  completed: boolean
  passed: boolean
  score: number | null
  failures: string[]
  evidence_refs: string[]
  new_status: string
}

export class SkillsResource {
  constructor(private readonly baseUrl: string) {}

  async build(request: SkillBuildRequest): Promise<{ skill: SkillRecord }> {
    const response = await fetch(`${this.baseUrl}/v1/skills/build`, {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify(request),
    })

    if (!response.ok) {
      throw new Error(`Skill build failed: ${response.status}`)
    }

    return response.json()
  }

  async get(skillId: string): Promise<SkillRecord> {
    const response = await fetch(`${this.baseUrl}/v1/skills/${encodeURIComponent(skillId)}`)
    if (!response.ok) {
      throw new Error(`Skill get failed: ${response.status}`)
    }
    return response.json()
  }

  async runExam(skillId: string, request: ExamRequest): Promise<ExamResult> {
    const response = await fetch(`${this.baseUrl}/v1/skills/${encodeURIComponent(skillId)}/exam`, {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({
        evaluator: 'manual_score',
        cases: [],
        ...request,
      }),
    })

    if (!response.ok) {
      throw new Error(`Skill exam failed: ${response.status}`)
    }

    return response.json()
  }
}

export type ReviewCreateRequest = {
  event_id?: string
  skill_version?: string
  exam_id?: string
  object_type: 'experience' | 'cognition' | 'skill'
  object_id: string
  decision: 'approve' | 'reject' | 'revise' | 'quarantine'
  reviewer: string
  notes?: string
  metadata?: Record<string, unknown>
}

export class ReviewsResource {
  constructor(private readonly baseUrl: string) {}

  async create(request: ReviewCreateRequest): Promise<Record<string, unknown>> {
    const response = await fetch(`${this.baseUrl}/v1/reviews`, {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({
        notes: '',
        metadata: {},
        ...request,
      }),
    })

    if (!response.ok) {
      throw new Error(`Review create failed: ${response.status}`)
    }

    return response.json()
  }
}

export type FeedbackRequest = {
  experience_id: string
  event_id?: string
  feedback_type: 'user_like' | 'user_dislike' | 'human_corrected' | 'task_success'
    | 'task_failed' | 'exam_failed' | 'exam_passed' | 'policy_violation' | 'manual_override'
  content: string
  score?: number
}

export class FeedbackResource {
  constructor(private readonly baseUrl: string) {}

  async create(request: FeedbackRequest): Promise<Record<string, unknown>> {
    const response = await fetch(`${this.baseUrl}/v1/feedback`, {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify(request),
    })
    if (!response.ok) throw new Error(`Feedback request failed: ${response.status}`)
    return response.json()
  }
}

export type Observation = { count: number, observed: number, rate: number | null }
export type GroupReport = {
  samples: number
  scored: number
  passed: number
  failed: number
  pass_rate: number | null
  timeouts: number
  errors: number
  injected: number
  injection_unknown: number
  missing_execution: number
  human_edits: Observation
  repeat_errors: Observation
  missing_runs: string[]
  missing_experiences: string[]
  unknown_results: string[]
  failures: Array<{ run_id: string, reason: string }>
}

export class AuditResource {
  constructor(private readonly baseUrl: string, private readonly token?: string) {}

  async evaluate(request: Scope & { groups: Record<string, string[]> }):
      Promise<{ groups: Record<string, GroupReport> }> {
    const response = await fetch(this.baseUrl + '/v1/evaluate', {
      method: 'POST',
      headers: {
        'content-type': 'application/json',
        ...(this.token ? { authorization: `Bearer ${this.token}` } : {}),
      },
      body: JSON.stringify(request),
    })
    if (!response.ok) throw new Error(`Evaluation failed: ${response.status}`)
    return response.json()
  }

  private async read<T = Record<string, unknown>>(path: string): Promise<T> {
    const response = await fetch(this.baseUrl + path, {
      headers: this.token ? { authorization: `Bearer ${this.token}` } : {},
    })
    if (!response.ok) throw new Error(`Audit request failed: ${response.status}`)
    return response.json()
  }

  get(kind: 'skill' | 'cognition' | 'experience' | 'run' | 'guidance', id: string,
      params?: Scope & { version?: string }): Promise<Record<string, unknown>> {
    const query = params ? '?' + new URLSearchParams(params) : ''
    return this.read(`/v1/audit/${kind}/${encodeURIComponent(id)}${query}`)
  }

  summary(scope: Scope): Promise<Record<string, unknown>> {
    return this.read('/v1/audit/summary?' + new URLSearchParams(scope))
  }

  migrations(scope: Scope): Promise<Array<Record<string, unknown>>> {
    return this.read('/v1/audit/migrations?' + new URLSearchParams(scope))
  }

  feedback(id: string, scope: Scope): Promise<Record<string, unknown>> {
    return this.read(`/v1/feedback/${encodeURIComponent(id)}?${new URLSearchParams(scope)}`)
  }

  version(skillId: string, version: string): Promise<Record<string, unknown>> {
    return this.read(`/v1/skills/${encodeURIComponent(skillId)}/versions/${encodeURIComponent(version)}`)
  }

  examEvidence(skillId: string, examId: string): Promise<Record<string, unknown>> {
    return this.read(`/v1/skills/${encodeURIComponent(skillId)}/exams/${encodeURIComponent(examId)}/evidence`)
  }
}

export class AgentGrowthClient {
  readonly guidance: GuidanceResource
  readonly experiences: ExperiencesResource
  readonly skills: SkillsResource
  readonly reviews: ReviewsResource
  readonly feedback: FeedbackResource
  readonly audit: AuditResource

  constructor(baseUrl = 'http://localhost:8000', options: { auditToken?: string } = {}) {
    const normalizedBaseUrl = baseUrl.replace(/\/$/, '')
    this.guidance = new GuidanceResource(normalizedBaseUrl)
    this.experiences = new ExperiencesResource(normalizedBaseUrl)
    this.skills = new SkillsResource(normalizedBaseUrl)
    this.reviews = new ReviewsResource(normalizedBaseUrl)
    this.feedback = new FeedbackResource(normalizedBaseUrl)
    this.audit = new AuditResource(normalizedBaseUrl, options.auditToken)
  }
}
