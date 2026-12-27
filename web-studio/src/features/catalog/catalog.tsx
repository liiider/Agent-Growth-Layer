import { useEffect, useState } from 'react'
import {
  ChevronRight,
  ExternalLink,
  FileText,
  RefreshCw,
  Brain,
} from 'lucide-react'
import { useClient } from '../../shared/client'
import { message, timestamp } from '../../shared/api'
import type { Detail, Inbox, Item } from '../../shared/api'
import {
  Dialog,
  Empty,
  ErrorNote,
  Heading,
  Loading,
  SearchBox,
} from '../../shared/ui'

const labels: Record<string, string> = {
  memory: '记忆',
  document: '知识文档',
  conversation: '会话',
  observation: '执行观察',
  score: '评分',
}

function content(detail: Detail) {
  const body = detail.content
  if (!body) return '仅保留原件引用。请使用原系统的授权身份打开原件。'
  if (typeof body.text === 'string') return body.text
  if (body.base64) return '二进制文档，请前往原系统打开原件。'
  if (
    body.memory &&
    typeof body.memory === 'object' &&
    'memory' in body.memory &&
    typeof body.memory.memory === 'string'
  )
    return body.memory.memory
  return JSON.stringify(body, null, 2)
}

function RecordDialog({
  item,
  agent,
  close,
}: {
  item: Item
  agent: string
  close: () => void
}) {
  const client = useClient()
  const [detail, setDetail] = useState<Detail>()
  const [error, setError] = useState('')
  useEffect(() => {
    const abort = new AbortController()
    client
      .record(item.source, item.key, agent, abort.signal)
      .then(setDetail)
      .catch((err) => {
        if (!abort.signal.aborted) setError(message(err))
      })
    return () => abort.abort()
  }, [client, item, agent])
  return (
    <Dialog title="记录详情" onClose={close} wide>
      <div className="form-body">
        {error ? (
          <ErrorNote text={error} />
        ) : !detail ? (
          <Loading />
        ) : (
          <>
            <div className="inline">
              <span className="chip">{labels[detail.kind] ?? detail.kind}</span>
              <strong>{detail.source}</strong>
              <span>第 {detail.version} 版</span>
            </div>
            <dl>
              <dt>原始编号</dt>
              <dd>{detail.object_id}</dd>
              <dt>原件位置</dt>
              <dd>
                {/^https?:\/\//.test(detail.original) ? (
                  <a
                    href={detail.original}
                    target="_blank"
                    rel="noopener noreferrer"
                  >
                    {detail.original} <ExternalLink size={14} />
                  </a>
                ) : (
                  detail.original
                )}
              </dd>
              <dt>关联 Agent</dt>
              <dd>{detail.agents.join(' · ') || '未关联'}</dd>
              <dt>原件更新</dt>
              <dd>{timestamp(detail.updated_at)}</dd>
            </dl>
            <div>
              <h3>当前版本</h3>
              <pre>{content(detail)}</pre>
            </div>
            <div>
              <h3>修订历史</h3>
              <ol className="history">
                {[...detail.history].reverse().map((row) => (
                  <li key={row.version}>
                    <strong>第 {row.version} 版</strong>
                    <span>接收于 {timestamp(row.received_at)}</span>
                  </li>
                ))}
              </ol>
            </div>
          </>
        )}
      </div>
    </Dialog>
  )
}

export function Catalog() {
  const client = useClient()
  const [data, setData] = useState<Inbox>()
  const [error, setError] = useState('')
  const [query, setQuery] = useState('')
  const [agent, setAgent] = useState('')
  const [source, setSource] = useState('')
  const [selected, setSelected] = useState<Item>()
  const [revision, setRevision] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    client
      .inbox(controller.signal)
      .then(setData)
      .catch((err) => {
        if (!controller.signal.aborted) setError(message(err))
      })
    return () => controller.abort()
  }, [client, revision])

  function refresh() {
    setData(undefined)
    setError('')
    setAgent('')
    setSource('')
    setRevision((value) => value + 1)
  }

  const items = data?.items ?? []
  const agents = Array.from(new Set(items.flatMap((item) => item.agents)))
  const sources = Array.from(new Set(items.map((item) => item.source)))
  const filtered = items.filter(
    (item) =>
      (!source || item.source === source) &&
      (!agent || item.agents.includes(agent)) &&
      [item.source, item.object_id, labels[item.kind], ...item.agents]
        .join(' ')
        .toLowerCase()
        .includes(query.trim().toLowerCase()),
  )

  return (
    <>
      <Heading
        title="上下文目录"
        intro="查看当前身份可读的资料、原件位置和修订记录。"
      >
        <button onClick={refresh}>
          <RefreshCw />
          刷新目录
        </button>
      </Heading>
      <section className="panel">
        <div className="toolbar">
          <SearchBox
            value={query}
            onChange={setQuery}
            placeholder="搜索编号、类型或来源"
          />
          <select
            aria-label="来源"
            value={source}
            onChange={(event) => setSource(event.target.value)}
          >
            <option value="">全部来源</option>
            {sources.map((name) => (
              <option key={name}>{name}</option>
            ))}
          </select>
          <select
            aria-label="Agent"
            value={agent}
            onChange={(event) => setAgent(event.target.value)}
          >
            <option value="">全部 Agent</option>
            {agents.map((name) => (
              <option key={name}>{name}</option>
            ))}
          </select>
        </div>
        {data?.partial && (
          <div className="note">
            部分范围尚未同步完成或无法核实，目录可能不完整。
          </div>
        )}
        {error ? (
          <ErrorNote text={error} />
        ) : !data ? (
          <Loading />
        ) : !filtered.length ? (
          <Empty>{items.length ? '没有符合条件的记录' : '暂无可读记录'}</Empty>
        ) : (
          <div className="rows">
            <div className="record-row row-title">
              <span>原始编号 / 来源</span>
              <span>类型</span>
              <span>版本</span>
              <span>接收时间</span>
              <span>关联 Agent</span>
              <span />
            </div>
            {filtered.map((item) => (
              <button
                key={item.source + ':' + item.key}
                className="record-row"
                onClick={() => setSelected(item)}
              >
                <span className="entity">
                  <span
                    className={
                      item.kind === 'memory' ? 'kind mem0' : 'kind ragflow'
                    }
                  >
                    {item.kind === 'memory' ? <Brain /> : <FileText />}
                  </span>
                  <span>
                    <strong title={item.object_id}>{item.object_id}</strong>
                    <small>{item.source}</small>
                  </span>
                </span>
                <span>{labels[item.kind]}</span>
                <span>第 {item.version} 版</span>
                <span className="time" data-label="接收">
                  {timestamp(item.received_at)}
                </span>
                <span className="agent-list">
                  {item.agents.join(' · ') || '未关联'}
                </span>
                <ChevronRight className="arrow" />
              </button>
            ))}
          </div>
        )}
      </section>
      {selected && (
        <RecordDialog
          item={selected}
          agent={agent}
          close={() => setSelected(undefined)}
        />
      )}
    </>
  )
}
