import { useTranslation } from 'react-i18next'
import { useEffect, useState } from 'react'
import {
  Activity,
  Archive,
  Bot,
  ChevronRight,
  CirclePause,
  Database,
  Files,
  FolderSync,
  Network,
  Play,
  Plus,
  Power,
  RefreshCw,
  RotateCw,
  SlidersHorizontal,
} from 'lucide-react'
import { useClient } from '../../shared/client'
import { connectors, message, timestamp } from '../../shared/api'
import type { StatusMap, SyncStatus, Workspace } from '../../shared/api'
import {
  Dialog,
  Empty,
  ErrorNote,
  Heading,
  Loading,
  SearchBox,
} from '../../shared/ui'
import { FirstSource } from './first-source'

const states = {
  active: 'sources.active',
  running: 'sources.syncing',
  paused: 'sources.paused',
  disabled: 'sources.disabled',
  limited: 'sources.limited',
  error: 'sources.error',
  waiting: 'sources.pending',
}

function state(status?: SyncStatus): keyof typeof states {
  if (status?.mode === 'paused' || status?.mode === 'disabled')
    return status.mode
  if (status?.running) return 'running'
  if (status?.error) return 'error'
  if (status?.limited) return 'limited'
  return status?.last_success ? 'active' : 'waiting'
}

export function Sources({
  data,
  edit,
  created,
}: {
  created: string
  data: Workspace
  edit: (name: string) => void
}) {
  const { t } = useTranslation()
  const client = useClient()
  const [statuses, setStatuses] = useState<StatusMap>()
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [query, setQuery] = useState('')
  const [filter, setFilter] = useState('all')
  const [selected, setSelected] = useState('')
  const [confirm, setConfirm] = useState(false)
  const [refresh, setRefresh] = useState(0)
  const [actionError, setActionError] = useState('')
  const names = Object.keys(data.sources)
  const source = data.sources[selected]
  const status = statuses?.[selected]
  useEffect(() => {
    const abort = new AbortController()
    let timer: ReturnType<typeof setTimeout>
    async function load() {
      try {
        const result = await client.status(abort.signal)
        if (abort.signal.aborted) return
        setStatuses(result)
        setError('')
        timer = setTimeout(
          load,
          Object.values(result).some(
            (row) =>
              row.running ||
              (row.mode === 'active' && !row.last_success && !row.error),
          )
            ? 3000
            : 30000,
        )
      } catch (err) {
        if (!abort.signal.aborted) setError(message(err))
      }
    }
    if (names.length) void load()
    return () => {
      clearTimeout(timer)
      abort.abort()
    }
  }, [client, refresh, names.length])

  function close() {
    setSelected('')
    setConfirm(false)
    setActionError('')
  }
  async function control(action: 'pause' | 'resume' | 'sync' | 'disable') {
    setBusy(true)
    setActionError('')
    try {
      await client.control(selected, action)
      setConfirm(false)
      setRefresh((value) => value + 1)
    } catch (err) {
      setActionError(message(err))
    } finally {
      setBusy(false)
    }
  }

  if (!names.length) return <FirstSource data={data} start={() => edit('')} />

  const receipt = statuses?.[created]
  const canRead =
    created &&
    Object.keys(data.sources[created].readers).some(
      (key) => data.members[key] === data.admin_user,
    )

  const filtered = names.filter((name) => {
    const feed = data.sources[name]
    const term = [name, feed.scope, connectors[feed.kind], ...feed.agents].join(
      ' ',
    )
    const phase = state(statuses?.[name])
    return (
      term.toLowerCase().includes(query.toLowerCase()) &&
      (filter === 'all' ||
        (filter === 'active' && ['active', 'running'].includes(phase)) ||
        (filter === 'attention' && ['error', 'limited'].includes(phase)) ||
        (filter === 'off' && ['disabled', 'paused'].includes(phase)))
    )
  })
  const feeds = Object.values(data.sources)
  const metrics = [
    { label: t('sources.total'), value: names.length, icon: Network },
    {
      label: t('sources.running'),
      value: statuses
        ? Object.values(statuses ?? {}).filter(
            (row) => row.mode === 'active' && !row.error,
          ).length
        : '—',
      icon: Activity,
    },
    {
      label: t('sources.agents'),
      value: new Set(feeds.flatMap((feed) => feed.agents)).size,
      icon: Bot,
    },
    {
      label: t('sources.records'),
      value: statuses
        ? Object.values(statuses ?? {}).reduce(
            (n, row) => n + (row.stored ?? 0),
            0,
          )
        : '—',
      icon: Files,
    },
  ]

  return (
    <>
      <Heading title={t('nav.sources')} intro={t('sources.intro')}>
        <button className="primary" onClick={() => edit('')}>
          <Plus />
          {t('agents.connect')}
        </button>
      </Heading>
      {created && data.sources[created] && (
        <section className="receipt" role="status">
          <FolderSync size={21} />
          <div>
            <strong>
              {created} ·{' '}
              {receipt?.error
                ? t('sources.firstError')
                : receipt?.mode && receipt.mode !== 'active'
                  ? t(states[receipt.mode])
                  : receipt?.last_success
                    ? t('sources.received', { number: receipt.stored ?? 0 })
                    : t('sources.waiting')}
            </strong>
            <small>
              {(receipt?.action &&
                t('actions.' + (receipt.error || 'limited'), {
                  defaultValue: receipt.action,
                })) ||
                (canRead ? t('sources.visible') : t('sources.assign'))}
            </small>
          </div>
          {receipt?.last_success &&
          !receipt.error &&
          receipt.mode === 'active' ? (
            canRead ? (
              <a href="#catalog">{t('sources.open')}</a>
            ) : (
              <a href={data.local ? '#shared' : '#members'}>
                {t('sources.grant')}
              </a>
            )
          ) : (
            <button onClick={() => setSelected(created)}>
              {t('sources.progress')}
            </button>
          )}
        </section>
      )}
      <section className="metrics" aria-label={t('sources.overview')}>
        {metrics.map(({ label, value, icon: Icon }) => (
          <div key={label}>
            <span className="metric-icon">
              <Icon size={20} />
            </span>
            <div>
              <small>{label}</small>
              <strong>{value}</strong>
            </div>
          </div>
        ))}
      </section>
      <section className="panel">
        <div className="toolbar">
          <SearchBox
            value={query}
            onChange={setQuery}
            placeholder={t('sources.search')}
          />
          <select
            aria-label={t('sources.status')}
            value={filter}
            onChange={(event) => setFilter(event.target.value)}
          >
            <option value="all">{t('sources.all')}</option>
            <option value="active">{t('sources.active')}</option>
            <option value="attention">{t('sources.attention')}</option>
            <option value="off">{t('sources.inactive')}</option>
          </select>
          <button
            className="icon"
            title={t('sources.refresh')}
            aria-label={t('sources.refresh')}
            onClick={() => setRefresh((value) => value + 1)}
          >
            <RefreshCw />
          </button>
        </div>
        <ErrorNote text={error} />
        {!statuses && !error ? (
          <Loading />
        ) : !filtered.length ? (
          <Empty>{t('sources.empty')}</Empty>
        ) : (
          <div className="rows">
            <div className="source-row row-title">
              <span>{t('sources.type')}</span>
              <span>{t('sources.status')}</span>
              <span>{t('sources.available')}</span>
              <span>{t('sources.success')}</span>
              <span>{t('catalog.agents')}</span>
              <span />
            </div>
            {filtered.map((name) => {
              const row = statuses?.[name]
              const phase = state(row)
              const feed = data.sources[name]
              return (
                <button
                  key={name}
                  className="source-row"
                  onClick={() => setSelected(name)}
                >
                  <span className="entity">
                    <span className={'kind ' + feed.kind}>
                      <Database />
                    </span>
                    <span>
                      <strong>{name}</strong>
                      <small>{connectors[feed.kind]}</small>
                    </span>
                  </span>
                  <span className={'status ' + phase}>{t(states[phase])}</span>
                  <span data-label={t('sources.available')}>
                    {row?.available ?? '—'}
                  </span>
                  <span data-label={t('sources.success')} className="time">
                    {timestamp(row?.last_success)}
                  </span>
                  <span className="agent-list">
                    {feed.agents.length
                      ? feed.agents.join(' · ')
                      : t('catalog.unlinked')}
                  </span>
                  <ChevronRight className="arrow" />
                </button>
              )
            })}
          </div>
        )}
      </section>
      {source && (
        <Dialog title={selected} onClose={close}>
          <div className="form-body">
            <div className="inline">
              <strong>{connectors[source.kind]}</strong>
              <span className={'status ' + state(status)}>
                {t(states[state(status)])}
              </span>
            </div>
            <dl>
              <dt>{t('sources.origin')}</dt>
              <dd>{source.url}</dd>
              <dt>{t('sources.scope')}</dt>
              <dd>
                {source.scope}
                {source.app && ' · ' + source.app}
              </dd>
              {source.since && (
                <>
                  <dt>{t('wizard.since')}</dt>
                  <dd>{timestamp(source.since)}</dd>
                </>
              )}
              <dt>{t('wizard.retention')}</dt>
              <dd>
                {source.retention === 'sealed'
                  ? t('sources.copies')
                  : t('sources.links')}
              </dd>
              <dt>{t('catalog.agents')}</dt>
              <dd>{source.agents.join(' · ') || t('catalog.unlinked')}</dd>
              <dt>{t('wizard.readers')}</dt>
              <dd>
                {Object.keys(source.readers).join(' · ') || t('access.none')}
              </dd>
              <dt>{t('sources.success')}</dt>
              <dd>{timestamp(status?.last_success)}</dd>
              <dt>{t('sources.counts')}</dt>
              <dd>
                {status?.available ?? '—'} / {status?.stored ?? '—'}
              </dd>
              <dt>{t('sources.remaining')}</dt>
              <dd>
                {status?.remaining === 0
                  ? t('sources.confirmed')
                  : t('sources.unknown')}
              </dd>
            </dl>
            <div className="note">
              <Archive size={16} />
              {data.sample
                ? data.coverage[source.kind]
                : t('coverage.' + source.kind, {
                    defaultValue: data.coverage[source.kind],
                  })}{' '}
              {t('sources.interval', { seconds: data.interval })}
            </div>
            {status?.action && (
              <p role="alert" className="error">
                {status.error || t('sources.limited')} ·{' '}
                {t('actions.' + (status.error || 'limited'), {
                  defaultValue: status.action,
                })}
                {source.kind === 'ragflow' && status.error === 'incomplete'
                  ? t('sources.duplicates')
                  : ''}
              </p>
            )}
            <ErrorNote text={actionError} />
            <button
              onClick={() => {
                close()
                edit(selected)
              }}
            >
              <SlidersHorizontal />
              {t('wizard.edit')}
            </button>
            {confirm && <p className="error">{t('sources.warn')}</p>}
          </div>
          <footer>
            {confirm ? (
              <>
                <button onClick={() => setConfirm(false)}>
                  {t('common.cancel')}
                </button>
                <button
                  className="danger"
                  disabled={busy}
                  onClick={() => control('disable')}
                >
                  {t('sources.confirm')}
                </button>
              </>
            ) : (
              <>
                {status?.mode !== 'disabled' && (
                  <button
                    className="danger-text"
                    disabled={busy}
                    onClick={() => setConfirm(true)}
                  >
                    <Power />
                    {t('sources.disable')}
                  </button>
                )}
                {status?.mode === 'active' ? (
                  <>
                    <button disabled={busy} onClick={() => control('pause')}>
                      <CirclePause />
                      {t('sources.pause')}
                    </button>
                    <button
                      className="primary"
                      disabled={busy || status.running}
                      onClick={() => control('sync')}
                    >
                      <RotateCw />
                      {t('sources.sync')}
                    </button>
                  </>
                ) : (
                  status?.mode && (
                    <button
                      className="primary"
                      disabled={busy}
                      onClick={() => control('resume')}
                    >
                      <Play />
                      {t('sources.resume')}
                    </button>
                  )
                )}
              </>
            )}
          </footer>
        </Dialog>
      )}
    </>
  )
}
