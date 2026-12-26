import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'

import { AgentGrowthClient, Guidance } from '../dist/index.js'

const fixture = name => readFileSync(new URL(`../../../tests/fixtures/${name}`, import.meta.url), 'utf8')
const body = JSON.parse(fixture('guidance.json'))
const scope = { agent_id: 'support', domain: 'customer_support', intent: 'refund' }
const task = { ...scope, task_id: 'order-check', run_id: 'attempt-1' }

test('shared Python and TypeScript guidance contract', async t => {
  const calls = []
  t.mock.method(globalThis, 'fetch', async (url, init) => {
    calls.push({ url, body: init?.body ? JSON.parse(init.body) : undefined })
    return Response.json(body)
  })
  const client = new AgentGrowthClient('http://example.test/')
  const guide = await client.guidance.get({ ...task, event_id: 'guide' })
  assert.equal(guide.id, body.id)
  assert.equal(guide.guidanceId, body.id)
  assert.equal(guide.task_id, body.task_id)
  assert.equal(guide.run_id, body.run_id)
  assert.equal(guide.policy_version, body.policy_version)
  assert.deepEqual(guide.rules, body.rules)
  assert.equal(guide.toPrompt(), fixture('guidance_prompt.txt').replaceAll('\r\n', '\n').trimEnd())
  assert.equal(calls[0].body.event_id, 'guide')
  const result = { ...task, guidance_id: guide.id, user_input: 'Question', agent_output: 'Response' }
  await client.experiences.create(result)
  assert.ok(!('injected_rules' in calls.at(-1).body))
  await client.experiences.create({ ...result, injected_rules: [] })
  assert.deepEqual(calls.at(-1).body.injected_rules, [])
  const refs = [{ id: 'skill_b', version: '0.1.1' }]
  await client.experiences.create({ ...result, injected_rules: refs, event_id: 'result' })
  assert.deepEqual(calls.at(-1).body.injected_rules, refs)
  assert.equal(calls.at(-1).body.guidance_id, body.id)
  await client.feedback.create({
    experience_id: 'exp_1', feedback_type: 'human_corrected', content: 'Check first.', event_id: 'fb',
  })
  assert.equal(calls.at(-1).body.event_id, 'fb')
  await client.audit.get('run', 'attempt-1', scope)
  assert.equal(calls.at(-1).url, 'http://example.test/v1/audit/run/attempt-1?agent_id=support&domain=customer_support&intent=refund')
})

test('literal duplicates render once and the constraint keeps its label', () => {
  const skill = {
    name: 'Refunds',
    instructions: ['Check order.', 'Check order.', 'Refund with proof.', 'Do not refund.'],
    constraints: ['Do not refund.', 'Do not refund.'],
    evidence_refs: ['one', 'two'],
  }
  const prompt = new Guidance({ verified_skills: [skill] }).toPrompt()
  assert.equal(prompt.split('Check order.').length, 2)
  assert.equal(prompt.split('Do not refund.').length, 2)
  assert.ok(prompt.includes('Refund with proof.\nConstraints:\n- Do not refund.\nEvidence:\n- one\n- two'))
  assert.equal(skill.instructions.length, 4)
})

test('legacy constructor', () => {
  const guide = new Guidance({ seed_skills: [] })
  assert.equal(guide.id, undefined)
  assert.deepEqual(guide.rules, [])
  assert.match(guide.toPrompt(), /Seed Skills:\nNone\./)
})

test('legacy scores use the same rounding as the Python client', () => {
  for (const [score, expected] of [[0.625, '0.63'], [0.855, '0.85'], [0.875, '0.88'], [1, '1.00']]) {
    const guide = new Guidance({ verified_skills: [{ name: 'Earlier rule', exam_score: score }] })
    assert.ok(guide.toPrompt().includes(`[Verified, exam score: ${expected}]`))
  }
})

test('the group report requires the same audit credentials and request body', async t => {
  const groups = { trial: ['attempt-1'] }
  t.mock.method(globalThis, 'fetch', async (url, init) => {
    assert.equal(url, 'http://example.test/v1/evaluate')
    assert.equal(init.method, 'POST')
    assert.equal(new Headers(init.headers).get('authorization'), 'Bearer sample')
    assert.deepEqual(JSON.parse(init.body), { ...scope, groups })
    return Response.json({ groups: {} })
  })
  const client = new AgentGrowthClient('http://example.test', { auditToken: 'sample' })
  assert.deepEqual(await client.audit.evaluate({ ...scope, groups }), { groups: {} })
})

test('a token is only attached to audit reads and failed requests keep the status', async t => {
  const calls = []
  t.mock.method(globalThis, 'fetch', async (url, init) => {
    calls.push({ url, headers: new Headers(init?.headers) })
    return Response.json({}, { status: 409 })
  })
  const client = new AgentGrowthClient('http://example.test', { auditToken: 'sample' })
  await assert.rejects(client.experiences.get('exp_1'), /409/)
  await assert.rejects(client.audit.feedback('fb_1', scope), /409/)
  await assert.rejects(client.audit.migrations(scope), /409/)
  assert.equal(calls[0].headers.has('authorization'), false)
  assert.equal(calls[1].headers.get('authorization'), 'Bearer sample')
  assert.equal(calls[2].url, 'http://example.test/v1/audit/migrations?agent_id=support&domain=customer_support&intent=refund')
  assert.equal(calls[2].headers.get('authorization'), 'Bearer sample')
})
