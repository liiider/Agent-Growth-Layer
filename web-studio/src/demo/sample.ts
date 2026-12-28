import i18n from '../i18n'
import type { Detail, Link, Source, Workspace } from '../shared/api'

type Example = {
  title: string
  text: string
  previous?: string
}

const materials: Record<string, Example[]> = {
  policies: [
    {
      title: 'sample.returns',
      text: 'sample.returnsText',
    },
    {
      title: 'sample.freight',
      text: 'sample.freightText',
    },
    {
      title: 'sample.pickup',
      text: 'sample.pickupText',
    },
  ],
  customer: [
    {
      title: 'sample.contact',
      text: 'sample.contactText',
      previous: 'sample.previous',
    },
    {
      title: 'sample.delivery',
      text: 'sample.deliveryText',
    },
  ],
  delivery: [
    { title: 'sample.schedule', text: 'sample.scheduleText' },
    {
      title: 'sample.address',
      text: 'sample.addressText',
    },
  ],
}

export const library = [
  { id: 'policies', name: 'sample.policies' },
  { id: 'delivery', name: 'sample.shipping' },
]

function connection(name: string, kind: 'ragflow' | 'mem0'): Link {
  const prefix = 'AGL_' + name.toUpperCase()
  const admin = prefix + '_READ_ALICE'
  return {
    name,
    kind,
    url: 'https://' + kind + '.example.org',
    credential_env: prefix + '_SYNC',
    readers: kind === 'mem0' ? [admin] : [admin, prefix + '_READ_BOB'],
    admin_reader: admin,
  }
}

export function sampleWorkspace(empty: boolean): Workspace {
  const handbook = connection('handbook', 'ragflow')
  const memory = connection('memory', 'mem0')
  const sources: Record<string, Source> = {}
  if (!empty) {
    for (const link of [handbook, memory]) {
      const shared = link === handbook
      sources[link.name] = {
        kind: link.kind,
        url: link.url,
        credential_env: link.credential_env,
        scope: shared ? 'policies' : 'customer',
        retention: 'sealed',
        app: null,
        since: null,
        agents: shared ? ['support', 'after-sales'] : ['support'],
        readers: shared
          ? { alice: link.readers[0], bob: link.readers[1] }
          : { alice: link.readers[0] },
        options: link.readers,
      }
    }
  }
  return {
    sample: true,
    revision: '1',
    name: i18n.t('guide.store'),
    admin_user: 'alice-ov',
    account: 'qingchuan',
    directory: 'viking://resources/support',
    endpoint: 'https://openviking.example.org',
    collector_ready: true,
    interval: 300,
    members: { alice: 'alice-ov', bob: 'bob-ov' },
    links: [handbook, memory, connection('shipping', 'ragflow')],
    sources,
    coverage: {
      ragflow: i18n.t('sample.coverage'),
      mem0: i18n.t('sample.memories'),
      dify: '',
      langfuse: '',
    },
  }
}

export function examples(
  source: string,
  feed: Source,
  start: number,
  published?: number,
): Detail[] {
  const memory = feed.kind === 'mem0'
  if (
    memory
      ? feed.scope !== 'customer'
      : !library.some((item) => item.id === feed.scope)
  )
    return []
  return materials[feed.scope].map((row, index) => {
    const revised =
      feed.scope === 'policies' && index === 0 && published !== undefined
    const text = i18n.t(revised ? 'guide.revisedPolicy' : row.text)
    const previous = revised ? row.text : row.previous
    const title = i18n.t(row.title)
    const original = memory
      ? i18n.t('sample.preferences')
      : i18n.t(library.find((item) => item.id === feed.scope)!.name)
    const times = previous
      ? [start - 86400000, revised ? published : start]
      : [start]
    const history = times.map((time, i) => {
      const updated_at = new Date(time).toISOString()
      return { version: i + 1, updated_at, received_at: updated_at }
    })
    const current = history[history.length - 1]
    const kind = memory ? 'memory' : 'document'
    return {
      ...current,
      source,
      kind,
      object_id: title,
      key: kind + ':' + index,
      original: original + ' / ' + title,
      agents: feed.agents,
      retention: feed.retention,
      history,
      content: feed.retention === 'sealed' ? { text } : null,
    }
  })
}
