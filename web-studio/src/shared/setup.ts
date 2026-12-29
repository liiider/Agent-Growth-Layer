import type { Kind } from './api'

export function serviceOrigin(value: string) {
  if (!/^https:\/\/[A-Za-z0-9.:[\]-]+\/?$/.test(value) || !URL.canParse(value))
    return
  const url = new URL(value)
  if (url.hostname && url.port !== '0' && !url.username && !url.password)
    return url.origin
}

export function sourceTemplate(kind: Kind, origin: string) {
  const fields = connectionFields(kind, origin, true)
  fields.push(['AGL_' + slots[kind] + '_READ_TEAM', ''])
  return fields.map(([name, value]) => name + '=' + value + '\n').join('')
}

const slots = {
  ragflow: 'HANDBOOK',
  mem0: 'MEMORY',
  dify: 'CHAT',
  langfuse: 'TRACE',
}

// The deployed wizard and the offline generator must use identical host bindings.
export function connectionFields(
  kind: Kind,
  origin: string,
  collectorReady = false,
) {
  const slot = slots[kind]
  const prefix = 'AGL_' + slot
  return [
    ...(!collectorReady ? [['AGL_COLLECTOR_KEY', '']] : []),
    ['AGL_LINK_' + slot, kind + ' ' + origin],
    [prefix + '_SYNC', ''],
    [prefix + '_READ_ADMIN', ''],
    [prefix + '_ADMIN_READER', prefix + '_READ_ADMIN'],
  ]
}
