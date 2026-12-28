import i18n from '../../i18n'
import { useTranslation } from 'react-i18next'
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
  memory: 'catalog.memory',
  document: 'catalog.document',
  conversation: 'catalog.conversation',
  observation: 'catalog.observation',
  score: 'catalog.score',
}

function content(detail: Detail) {
  const body = detail.content
  if (!body) return i18n.t('catalog.reference')
  if (typeof body.text === 'string') return body.text
  if (body.base64) return i18n.t('catalog.binary')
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
  const { t } = useTranslation()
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
    <Dialog title={t('catalog.detail')} onClose={close} wide>
      <div className="form-body">
        {error ? (
          <ErrorNote text={error} />
        ) : !detail ? (
          <Loading />
        ) : (
          <>
            <div className="inline">
              <span className="chip">
                {labels[detail.kind] ? t(labels[detail.kind]) : detail.kind}
              </span>
              <strong>{detail.source}</strong>
              <span>{t('catalog.version', { number: detail.version })}</span>
            </div>
            <dl>
              <dt>{t('catalog.id')}</dt>
              <dd>{detail.object_id}</dd>
              <dt>{t('catalog.original')}</dt>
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
              <dt>{t('catalog.agents')}</dt>
              <dd>{detail.agents.join(' · ') || t('catalog.unlinked')}</dd>
              <dt>{t('catalog.updated')}</dt>
              <dd>{timestamp(detail.updated_at)}</dd>
            </dl>
            <div>
              <h3>{t('catalog.current')}</h3>
              <pre>{content(detail)}</pre>
            </div>
            <div>
              <h3>{t('catalog.history')}</h3>
              <ol className="history">
                {[...detail.history].reverse().map((row) => (
                  <li key={row.version}>
                    <strong>
                      {t('catalog.version', { number: row.version })}
                    </strong>
                    <span>
                      {t('catalog.received')} {timestamp(row.received_at)}
                    </span>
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
  const { t } = useTranslation()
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
      [item.source, item.object_id, t(labels[item.kind]), ...item.agents]
        .join(' ')
        .toLowerCase()
        .includes(query.trim().toLowerCase()),
  )

  return (
    <>
      <Heading title={t('nav.catalog')} intro={t('catalog.intro')}>
        <button onClick={refresh}>
          <RefreshCw />
          {t('catalog.refresh')}
        </button>
      </Heading>
      <section className="panel">
        <div className="toolbar">
          <SearchBox
            value={query}
            onChange={setQuery}
            placeholder={t('catalog.search')}
          />
          <select
            aria-label={t('catalog.source')}
            value={source}
            onChange={(event) => setSource(event.target.value)}
          >
            <option value="">{t('catalog.allSources')}</option>
            {sources.map((name) => (
              <option key={name}>{name}</option>
            ))}
          </select>
          <select
            aria-label="Agent"
            value={agent}
            onChange={(event) => setAgent(event.target.value)}
          >
            <option value="">{t('catalog.allAgents')}</option>
            {agents.map((name) => (
              <option key={name}>{name}</option>
            ))}
          </select>
        </div>
        {data?.partial && <div className="note">{t('catalog.partial')}</div>}
        {error ? (
          <ErrorNote text={error} />
        ) : !data ? (
          <Loading />
        ) : !filtered.length ? (
          <Empty>
            {items.length ? t('catalog.noMatches') : t('catalog.empty')}
            {!items.length && client.shared && (
              <p>
                <a href="#shared">{t('catalog.browse')}</a>
              </p>
            )}
          </Empty>
        ) : (
          <div className="rows">
            <div className="record-row row-title">
              <span>{t('catalog.origin')}</span>
              <span>{t('catalog.type')}</span>
              <span>{t('catalog.versionLabel')}</span>
              <span>{t('catalog.time')}</span>
              <span>{t('catalog.agents')}</span>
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
                <span>{t(labels[item.kind])}</span>
                <span>{t('catalog.version', { number: item.version })}</span>
                <span className="time" data-label={t('catalog.receivedAt')}>
                  {timestamp(item.received_at)}
                </span>
                <span className="agent-list">
                  {item.agents.join(' · ') || t('catalog.unlinked')}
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
