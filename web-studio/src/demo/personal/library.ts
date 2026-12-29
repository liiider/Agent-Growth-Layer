import i18n from '../../i18n'
import {
  archive,
  checkText,
  cleanTitle,
  latest,
  readArchive,
} from '../../shared/documents/archive'
import type { Material } from '../../shared/documents/archive'
import { maxFiles, maxSize } from '../../shared/documents/formats'
import {
  InputError,
  readText,
  readDocument,
} from '../../shared/documents/reader'
export { inputMessage } from '../../shared/documents/reader'
export { archive, latest, parseAgents } from '../../shared/documents/archive'
export type { Material } from '../../shared/documents/archive'

type Entry = Pick<Material, 'source' | 'title'> & { text: string }
export type Change = {
  records: Material[]
  selected: string
  message: string
  restored?: boolean
}

const encoder = new TextEncoder()
const tooLarge = 'documents.archiveLimit'

export function restore(text: string): Change {
  const records = readArchive(text)
  return {
    records,
    selected: records[0].title,
    message: i18n.t('personal.restored', { number: records.length }),
    restored: true,
  }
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
