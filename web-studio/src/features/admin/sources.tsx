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
  active: '运行中',
  running: '同步中',
  paused: '已暂停',
  disabled: '已停用',
  limited: '覆盖受限',
  error: '需处理',
  waiting: '待同步',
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
    { label: '已接入来源', value: names.length, icon: Network },
    {
      label: '正在运行',
      value: statuses
        ? Object.values(statuses ?? {}).filter(
            (row) => row.mode === 'active' && !row.error,
          ).length
        : '—',
      icon: Activity,
    },
    {
      label: '已关联 Agent',
      value: new Set(feeds.flatMap((feed) => feed.agents)).size,
      icon: Bot,
    },
    {
      label: '已登记记录',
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
      <Heading
        title="来源管理"
        intro="接收知识、记忆、会话与执行记录，管理各来源的同步状态。"
      >
        <button className="primary" onClick={() => edit('')}>
          <Plus />
          接入来源
        </button>
      </Heading>
      {created && data.sources[created] && (
        <section className="receipt" role="status">
          <FolderSync size={21} />
          <div>
            <strong>
              {created} ·{' '}
              {receipt?.error
                ? '首次接收遇到问题'
                : receipt?.mode && receipt.mode !== 'active'
                  ? states[receipt.mode]
                  : receipt?.last_success
                    ? '已接收 ' + (receipt.stored ?? 0) + ' 条记录'
                    : '已登记，等待首次同步'}
            </strong>
            <small>
              {receipt?.action ||
                (canRead
                  ? '目录按当前身份展示可读记录。'
                  : '当前管理员未分配读取凭据，可在成员权限中调整。')}
            </small>
          </div>
          {receipt?.last_success &&
          !receipt.error &&
          receipt.mode === 'active' ? (
            canRead ? (
              <a href="#catalog">查看上下文目录</a>
            ) : (
              <a href="#members">分配读取权限</a>
            )
          ) : (
            <button onClick={() => setSelected(created)}>查看进度</button>
          )}
        </section>
      )}
      <section className="metrics" aria-label="接入概览">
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
            placeholder="搜索来源、范围或 Agent"
          />
          <select
            aria-label="同步状态"
            value={filter}
            onChange={(event) => setFilter(event.target.value)}
          >
            <option value="all">全部状态</option>
            <option value="active">运行中</option>
            <option value="attention">需处理或受限</option>
            <option value="off">已暂停或停用</option>
          </select>
          <button
            className="icon"
            title="刷新同步状态"
            aria-label="刷新同步状态"
            onClick={() => setRefresh((value) => value + 1)}
          >
            <RefreshCw />
          </button>
        </div>
        <ErrorNote text={error} />
        {!statuses && !error ? (
          <Loading />
        ) : !filtered.length ? (
          <Empty>没有符合条件的来源</Empty>
        ) : (
          <div className="rows">
            <div className="source-row row-title">
              <span>来源 / 类型</span>
              <span>同步状态</span>
              <span>可用记录</span>
              <span>上次成功</span>
              <span>关联 Agent</span>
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
                  <span className={'status ' + phase}>{states[phase]}</span>
                  <span data-label="可用记录">{row?.available ?? '—'}</span>
                  <span data-label="上次成功" className="time">
                    {timestamp(row?.last_success)}
                  </span>
                  <span className="agent-list">
                    {feed.agents.length ? feed.agents.join(' · ') : '未关联'}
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
                {states[state(status)]}
              </span>
            </div>
            <dl>
              <dt>原系统</dt>
              <dd>{source.url}</dd>
              <dt>授权范围</dt>
              <dd>
                {source.scope}
                {source.app && ' · ' + source.app}
              </dd>
              {source.since && (
                <>
                  <dt>历史起点</dt>
                  <dd>{timestamp(source.since)}</dd>
                </>
              )}
              <dt>保留方式</dt>
              <dd>
                {source.retention === 'sealed' ? '封存授权副本' : '仅登记引用'}
              </dd>
              <dt>关联 Agent</dt>
              <dd>{source.agents.join(' · ') || '未关联'}</dd>
              <dt>读取成员</dt>
              <dd>{Object.keys(source.readers).join(' · ') || '未授权'}</dd>
              <dt>上次成功</dt>
              <dd>{timestamp(status?.last_success)}</dd>
              <dt>可用 / 已登记</dt>
              <dd>
                {status?.available ?? '—'} / {status?.stored ?? '—'}
              </dd>
              <dt>待接收</dt>
              <dd>{status?.remaining === 0 ? '本轮已完成' : '数量未知'}</dd>
            </dl>
            <div className="note">
              <Archive size={16} />
              {data.coverage[source.kind]} 每 {data.interval} 秒轮询。
            </div>
            {status?.action && (
              <p role="alert" className="error">
                {status.error || '覆盖受限'} · {status.action}
                {source.kind === 'ragflow' && status.error === 'incomplete'
                  ? ' 若一份文档关联了多个文件，请检查列表是否返回了重复的文档编号。'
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
              管理关联与权限
            </button>
            {confirm && (
              <p className="error">
                停用后将停止新请求，所有成员都无法查阅此来源。已接收的记录保留。
              </p>
            )}
          </div>
          <footer>
            {confirm ? (
              <>
                <button onClick={() => setConfirm(false)}>取消</button>
                <button
                  className="danger"
                  disabled={busy}
                  onClick={() => control('disable')}
                >
                  确认停用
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
                    停用
                  </button>
                )}
                {status?.mode === 'active' ? (
                  <>
                    <button disabled={busy} onClick={() => control('pause')}>
                      <CirclePause />
                      暂停
                    </button>
                    <button
                      className="primary"
                      disabled={busy || status.running}
                      onClick={() => control('sync')}
                    >
                      <RotateCw />
                      立即同步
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
                      恢复同步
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
