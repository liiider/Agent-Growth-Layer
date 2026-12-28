import type { Kind } from './api'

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
