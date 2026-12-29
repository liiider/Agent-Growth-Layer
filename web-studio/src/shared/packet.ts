import i18n from '../i18n'

export type Reference = {
  title: string
  source: string
  version: string
  received?: string
  content: string
}

// Keep imported Markdown, HTML and links inert in Markdown readers.
function block(value: string) {
  return value.replace(/\r\n?/g, '\n').replace(/^/gm, '    ')
}

export function handoffText(records: Reference[], agent: string, task: string) {
  const parts: string[] = []
  if (agent) parts.push('# Agent · ' + agent)
  if (task.trim())
    parts.push('## ' + i18n.t('handoff.goal'), block(task.trim()))
  parts.push('## ' + i18n.t('handoff.context'), i18n.t('handoff.instruction'))
  for (const item of records) {
    const fields = [item.title, item.source, item.version]
    if (item.received) fields.push(item.received)
    parts.push('---', block(fields.join(' · ') + '\n\n' + item.content))
  }
  return parts.join('\n\n')
}
