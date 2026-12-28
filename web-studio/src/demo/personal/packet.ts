import i18n from '../../i18n'
import type { Material } from './library'
import { latest } from './library'

// Keep imported Markdown, HTML and links inert in Markdown readers.
function block(value: string) {
  return value.replace(/\r\n?/g, '\n').replace(/^/gm, '    ')
}

export function handoffText(records: Material[], agent: string, task: string) {
  const parts: string[] = []
  if (agent) parts.push('# Agent · ' + agent)
  if (task.trim())
    parts.push('## ' + i18n.t('handoff.goal'), block(task.trim()))
  parts.push('## ' + i18n.t('handoff.context'), i18n.t('handoff.instruction'))
  for (const item of records) {
    const current = latest(item)
    const source = i18n.t(
      item.source === 'file' ? 'personal.file' : 'personal.text',
    )
    const version = i18n.t('catalog.version', { number: item.history.length })
    parts.push(
      '---',
      block(
        [
          item.title,
          source,
          version,
          new Date(current.received).toISOString(),
        ].join(' · ') +
          '\n\n' +
          current.text,
      ),
    )
  }
  return parts.join('\n\n')
}
