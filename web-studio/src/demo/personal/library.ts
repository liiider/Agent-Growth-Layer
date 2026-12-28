import i18n from '../../i18n'
import { wordText } from './docx'
import { folderText, maxFiles, maxSize, maxPdfPages } from './formats'
import { readPdf } from './pdf'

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

type Entry = Pick<Material, 'source' | 'title'> & { text: string }
export type Change = {
  records: Material[]
  selected: string
  message: string
  restored?: boolean
}

const format = 'agl-personal/1'
const encoder = new TextEncoder()
const decoder = new TextDecoder('utf-8', { fatal: true })
const invalidArchive = 'personal.invalidArchive'
const tooLarge = 'personal.tooLarge'
const invalidText = 'personal.invalidText'

class InputError extends Error {}

export function inputMessage(error: unknown) {
  return error instanceof InputError
    ? error.message
    : i18n.t('personal.readError')
}

function checkText(value: unknown): string {
  if (typeof value !== 'string' || !value.trim() || value.includes('\0'))
    throw new InputError(i18n.t(invalidText))
  return value
}

function cleanTitle(value: unknown): string {
  if (
    typeof value !== 'string' ||
    !value.trim() ||
    value.length > 255 ||
    /[\p{Cc}\u202a-\u202e\u2066-\u2069]/u.test(value)
  )
    throw new InputError(i18n.t('personal.invalidTitle'))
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
    throw new InputError(i18n.t('personal.invalidAgent'))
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

export function restore(text: string): Change {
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
  return {
    records,
    selected: records[0].title,
    message: i18n.t('personal.restored', { number: records.length }),
    restored: true,
  }
}

export function latest(item: Material) {
  return item.history[item.history.length - 1]
}

export function addEntries(
  records: Material[],
  entries: Entry[],
  editing = false,
): Change {
  const byTitle = new Map(records.map((item) => [item.title, item]))
  const seen = new Set<string>()
  const changed: Material[] = []
  const received = Date.now()
  let updated = 0
  for (const entry of entries) {
    const title = cleanTitle(entry.title)
    const text = checkText(entry.text)
    const existing = byTitle.get(title)
    if (seen.has(title)) throw new InputError(i18n.t('personal.duplicate'))
    seen.add(title)
    if (
      existing &&
      !editing &&
      (entry.source === 'note' || existing.source === 'note')
    )
      throw new InputError(i18n.t('personal.existing'))
    if (existing && latest(existing).text === text) continue
    if (existing) updated++
    changed.push({
      title,
      source: entry.source,
      agents: existing?.agents ?? [],
      history: [...(existing?.history ?? []), { text, received }],
    })
    byTitle.delete(title)
  }
  const count = changed.length - updated
  const skipped = entries.length - changed.length
  const next = changed.length ? [...changed, ...byTitle.values()] : records
  archive(next)
  return {
    records: next,
    selected: changed[0]?.title ?? entries[0].title,
    message:
      [
        count && i18n.t('personal.added', { number: count }),
        updated && i18n.t('personal.changed', { number: updated }),
        skipped && i18n.t('personal.unchanged', { number: skipped }),
      ]
        .filter(Boolean)
        .join(i18n.t('personal.join')) + i18n.t('personal.end'),
  }
}

async function readText(file: File) {
  const bytes = await file.arrayBuffer()
  try {
    return decoder.decode(bytes)
  } catch {
    throw new InputError(i18n.t(invalidText))
  }
}

async function readDocument(file: File, signal?: AbortSignal) {
  if (folderText.test(file.name) || /\.csv$/i.test(file.name))
    return readText(file)
  if (/\.docx$/i.test(file.name)) {
    const bytes = new Uint8Array(await file.arrayBuffer())
    signal?.throwIfAborted()
    try {
      const text = wordText(bytes)
      if (text) return text
    } catch {
      throw new InputError(i18n.t('personal.invalidWord', { title: file.name }))
    }
    throw new InputError(i18n.t('personal.noText', { title: file.name }))
  }
  if (/\.pdf$/i.test(file.name)) {
    const result = await readPdf(
      new Uint8Array(await file.arrayBuffer()),
      signal,
    )
    if ('error' in result) {
      throw new InputError(
        i18n.t('personal.' + result.error, {
          title: file.name,
          limit: maxPdfPages,
        }),
      )
    }
    return result.text
  }
  throw new InputError(i18n.t('personal.unsupported', { title: file.name }))
}

export async function importFiles(
  records: Material[],
  files: File[],
  signal?: AbortSignal,
  progress?: (file: string, number: number) => void,
): Promise<Change> {
  if (!files.length) throw new InputError(i18n.t('personal.choose'))
  if (
    files.length > maxFiles ||
    files.reduce((size, file) => size + file.size, 0) > maxSize
  )
    throw new InputError(i18n.t(tooLarge))
  if (files.some((file) => file.name.toLowerCase().endsWith('.json'))) {
    if (files.length !== 1 || records.length)
      throw new InputError(i18n.t('personal.oneArchive'))
    return restore(await readText(files[0]))
  }
  const entries: Entry[] = []
  let total = 0
  for (const file of files) {
    signal?.throwIfAborted()
    progress?.(file.name, entries.length + 1)
    const text = await readDocument(file, signal)
    signal?.throwIfAborted()
    total += encoder.encode(text).length
    if (total > maxSize) throw new InputError(i18n.t(tooLarge))
    entries.push({ title: file.name, source: 'file', text })
  }
  return addEntries(records, entries)
}
