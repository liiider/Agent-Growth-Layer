import i18n from '../../i18n'
import { useTranslation } from 'react-i18next'
import { useEffect, useState } from 'react'
import {
  ChevronRight,
  Clipboard,
  ExternalLink,
  FileText,
  RefreshCw,
  Brain,
} from 'lucide-react'
import { useClient } from '../../shared/client'
import type { CatalogView } from '../../shared/client'
import { message, timestamp } from '../../shared/api'
import { HandoffDialog } from '../../shared/handoff'
import { ShareActions } from '../../shared/share-actions'
import { recordLink, recordTarget } from './links'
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

function readableText(detail: Detail) {
  const body = detail.content
  if (!body) return
  if (typeof body.text === 'string') return body.text
  if (
    body.memory &&
    typeof body.memory === 'object' &&
    'memory' in body.memory &&
    typeof body.memory.memory === 'string'
  )
    return body.memory.memory
}

function content(detail: Detail) {
  if (!detail.content) return i18n.t('catalog.reference')
  if (detail.content.base64) return i18n.t('catalog.binary')
  return readableText(detail) ?? JSON.stringify(detail.content, null, 2)
}

function RecordDialog({
  item,
  agent,
  linkedVersion,
  close,
}: {
  item: Pick<Item, 'key' | 'source'>
  agent: string
  linkedVersion?: number
  close: () => void
}) {
  const { t } = useTranslation()
  const client = useClient()
  const [detail, setDetail] = useState<Detail>()
  const [handoff, setHandoff] = useState(false)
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
  }, [client, item.key, item.source, agent])
  if (handoff && detail) {
    const text = readableText(detail)
    return (
      <HandoffDialog
        records={[
          {
            title: detail.title || detail.object_id,
            source: detail.source + ' · ' + detail.original,
            version: t('catalog.version', { number: detail.version }),
            received:
              t('catalog.received') + ' ' + timestamp(detail.received_at),
            content: text ?? '',
          },
        ]}
        agent={agent}
        close={close}
      >
        <p className="note">
          {t(text ? 'catalog.shareNotice' : 'catalog.linkOnly')}
        </p>
      </HandoffDialog>
    )
  }
  const link = detail && client.shared ? recordLink(detail) : undefined
  const prepare = (
    <button onClick={() => setHandoff(true)}>
      <Clipboard />
      {t('handoff.start')}
    </button>
  )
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
              <strong>{detail.title || detail.source}</strong>
              <span>{t('catalog.version', { number: detail.version })}</span>
              {!link && prepare}
            </div>
            {linkedVersion && linkedVersion !== detail.version && (
              <p role="status" className="note">
                {t('catalog.changed', {
                  linked: linkedVersion,
                  current: detail.version,
                })}
              </p>
            )}
            {link && (
              <ShareActions
                link={link}
                label={t('catalog.copyLink')}
                copied={t('catalog.copied')}
                scope={t('catalog.linkScope', { site: new URL(link).origin })}
              >
                {prepare}
              </ShareActions>
            )}
            <dl>
              {detail.title && (
                <>
                  <dt>{t('catalog.source')}</dt>
                  <dd>{detail.source}</dd>
                </>
              )}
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

export function Catalog({ hash }: { hash: string }) {
  const target = recordTarget(hash)
  if (!target) return <CatalogList />
  // A link opens just one record under the recipient's grants, across Agent views.
  return (
    <RecordDialog
      key={hash}
      item={target}
      agent=""
      linkedVersion={target.version}
      close={() => location.replace('#catalog')}
    />
  )
}

function CatalogList() {
  const { t } = useTranslation()
  const client = useClient()
  const [data, setData] = useState<Inbox>()
  const [error, setError] = useState('')
  const [query, setQuery] = useState('')
  const [view, setView] = useState({ source: '', agent: '' })
  const { source, agent } = view
  const [scope, setScope] = useState(view)
  const [sources, setSources] = useState<string[]>([])
  const [agents, setAgents] = useState<string[]>([])
  const [selected, setSelected] = useState<Item>()

  useEffect(() => {
    const controller = new AbortController()
    client
      .inbox(controller.signal, scope)
      .then((result) => {
        if (controller.signal.aborted) return
        setData(result)
        // Only an unfiltered member listing can populate all visible choices.
        if (!scope.source && !scope.agent) {
          setSources(
            Array.from(new Set(result.items.map((item) => item.source))),
          )
          setAgents(
            Array.from(new Set(result.items.flatMap((item) => item.agents))),
          )
        }
      })
      .catch((err) => {
        if (!controller.signal.aborted) setError(message(err))
      })
    return () => controller.abort()
  }, [client, scope])

  function refresh(next: CatalogView) {
    setData(undefined)
    setError('')
    setScope({ ...next })
  }

  function select(next: CatalogView) {
    setView(next)
    // Narrow the current list immediately. Widening a scoped result needs a new read.
    if (
      (scope.source && scope.source !== next.source) ||
      (scope.agent && scope.agent !== next.agent)
    )
      refresh(next)
  }

  const items = data?.items ?? []
  const filtered = items.filter(
    (item) =>
      (!source || item.source === source) &&
      (!agent || item.agents.includes(agent)) &&
      [
        item.source,
        item.title,
        item.object_id,
        t(labels[item.kind]),
        ...item.agents,
      ]
        .join(' ')
        .toLowerCase()
        .includes(query.trim().toLowerCase()),
  )

  return (
    <>
      <Heading title={t('nav.catalog')} intro={t('catalog.intro')}>
        <button onClick={() => refresh(view)}>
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
            onChange={(event) => select({ source: event.target.value, agent })}
          >
            <option value="">{t('catalog.allSources')}</option>
            {sources.map((name) => (
              <option key={name}>{name}</option>
            ))}
          </select>
          <select
            aria-label="Agent"
            value={agent}
            onChange={(event) => select({ agent: event.target.value, source })}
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
                    <strong title={item.object_id}>
                      {item.title || item.object_id}
                    </strong>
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
