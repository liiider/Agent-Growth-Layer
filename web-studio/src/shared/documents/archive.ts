import i18n from '../../i18n'
import { maxFiles, maxSize } from './formats'
import { InputError } from './reader'

// This format contains copies of user-supplied text. It never includes service settings.
type Revision = { received: number; text: string }
export type Material = {
  title: string
  source: 'file' | 'note'
  agents: string[]
  // Only the current revision can be marked as prepared for an Agent.
  prepared?: string[]
  history: Revision[]
}

const format = 'agl-personal/1'
const encoder = new TextEncoder()
const invalidArchive = 'documents.invalidArchive'
const tooLarge = 'documents.archiveLimit'
const invalidText = 'documents.invalidText'

export function checkText(value: unknown): string {
  if (typeof value !== 'string' || !value.trim() || value.includes('\0'))
    throw new InputError(i18n.t(invalidText))
  return value
}

export function cleanTitle(value: unknown): string {
  if (
    typeof value !== 'string' ||
    !value.trim() ||
    value.length > 255 ||
    /[\p{Cc}\u202a-\u202e\u2066-\u2069]/u.test(value)
  )
    throw new InputError(i18n.t('documents.invalidTitle'))
  return value.trim()
}

function checkAgents(values: unknown): string[] {
  if (
    !Array.isArray(values) ||
    values.length > 32 ||
    !values.every(
      (item): item is string =>
        typeof item === 'string' && /^[\p{L}\p{N}_.-]{1,48}$/u.test(item),
    )
  )
    throw new InputError(i18n.t('documents.invalidAgent'))
  return [...new Set(values)]
}

export function parseAgents(value: string) {
  return checkAgents(value.split(/[\s,，]+/).filter(Boolean))
}

export function archive(records: Material[]) {
  const text = JSON.stringify({ format, records })
  if (records.length > maxFiles || encoder.encode(text).length > maxSize)
    throw new InputError(i18n.t(tooLarge))
  return text
}

export function readArchive(text: string): Material[] {
  let data
  try {
    data = JSON.parse(text)
  } catch {
    throw new InputError(i18n.t(invalidArchive))
  }
  if (
    data?.format !== format ||
    !Array.isArray(data.records) ||
    !data.records.length ||
    data.records.length > maxFiles
  )
    throw new InputError(i18n.t(invalidArchive))

  const titles = new Set<string>()
  const records: Material[] = []
  for (const item of data.records) {
    if (
      !['file', 'note'].includes(item?.source) ||
      !Array.isArray(item.history) ||
      !item.history.length
    )
      throw new InputError(i18n.t(invalidArchive))
    const title = cleanTitle(item.title)
    if (titles.has(title)) throw new InputError(i18n.t(invalidArchive))
    titles.add(title)
    const history: Revision[] = []
    for (const row of item.history) {
      if (
        !Number.isSafeInteger(row?.received) ||
        row.received < 0 ||
        row.received > 8640000000000000
      )
        throw new InputError(i18n.t(invalidArchive))
      history.push({ received: row.received, text: checkText(row.text) })
    }
    const agents = checkAgents(item.agents)
    const prepared = checkAgents(item.prepared ?? []).filter((name) =>
      agents.includes(name),
    )
    records.push({
      title,
      source: item.source,
      agents,
      ...(prepared.length && { prepared }),
      history,
    })
  }
  archive(records)
  return records
}

export function latest(item: Material) {
  return item.history[item.history.length - 1]
}
