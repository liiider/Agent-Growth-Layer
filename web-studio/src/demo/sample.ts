import type { Detail, Link, Source, Workspace } from '../shared/api'

type Example = {
  title: string
  text: string
  previous?: string
}

const materials: Record<string, Example[]> = {
  policies: [
    {
      title: '退换货手册',
      text: '签收后 21 天内可申请退货。商品需保持完好，并保留购买凭证。',
    },
    {
      title: '运费处理说明',
      text: '商品质量问题由商家承担寄回运费。其他情况请先确认订单的运费保障。',
    },
    {
      title: '门店自提流程',
      text: '请在收到取件短信后 5 天内，携带取件码到服务台领取。',
    },
  ],
  customer: [
    {
      title: '顾客 1038 · 联系偏好',
      text: '仅在工作日通过邮件联系，不要拨打电话。',
      previous: '请通过短信联系。',
    },
    {
      title: '顾客 2065 · 收件偏好',
      text: '工作日交由前台签收，周末请预约配送。',
    },
  ],
  delivery: [
    { title: '大件预约配送', text: '配送员将在送达前一天联系收件人确认时段。' },
    {
      title: '配送地址修改',
      text: '订单出库前可从订单详情修改地址，出库后联系配送专员。',
    },
  ],
}

export const library = [
  { id: 'policies', name: '退换货与服务手册' },
  { id: 'delivery', name: '配送指南' },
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
    name: '晴川商店',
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
      ragflow: '示例知识库包含服务手册和配送指南。按文档编号保留修订。',
      mem0: '示例用户 customer 有两条记忆。其他用户没有示例资料。',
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
    const text = revised ? row.text.replace('21 天', '28 天') : row.text
    const previous = revised ? row.text : row.previous
    const original = memory
      ? '顾客偏好'
      : library.find((item) => item.id === feed.scope)?.name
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
      object_id: row.title,
      key: kind + ':' + index,
      original: original + ' / ' + row.title,
      agents: feed.agents,
      retention: feed.retention,
      history,
      content: feed.retention === 'sealed' ? { text } : null,
    }
  })
}
