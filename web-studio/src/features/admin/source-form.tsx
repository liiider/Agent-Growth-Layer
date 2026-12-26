import { useState } from 'react'
import type { FormEvent } from 'react'
import { Info, Plus, X } from 'lucide-react'
import { connectors, message, request } from '../../shared/api'
import type { Workspace } from '../../shared/api'
import { Dialog, ErrorNote } from '../../shared/ui'

const scopes = {
  ragflow: '数据集 ID',
  mem0: '记忆所属用户 ID',
  dify: '终端用户 ID',
  langfuse: '项目 ID',
}
const slug = '[a-z0-9]+(-[a-z0-9]+)*'

export function SourceForm({
  data,
  name,
  close,
  done,
}: {
  data: Workspace
  name: string
  close: () => void
  done: (notice: string) => void
}) {
  const source = data.sources[name]
  const links = data.links.filter(
    (link) =>
      !Object.values(data.sources).some(
        (feed) => feed.credential_env === link.credential_env,
      ),
  )
  const [slot, setSlot] = useState(links[0]?.name)
  const [alias, setAlias] = useState(name || slot || '')
  const [scope, setScope] = useState('')
  const [app, setApp] = useState('')
  const [since, setSince] = useState('')
  const [retention, setRetention] = useState('reference')
  const [agents, setAgents] = useState<string[]>(source?.agents ?? [])
  const [agent, setAgent] = useState('')
  const [readers, setReaders] = useState<Record<string, string>>(
    source?.readers ?? {},
  )
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const link = links.find((item) => item.name === slot)
  const service = source ?? link
  const options = source?.options ?? link?.readers ?? []
  const existing = Array.from(
    new Set(Object.values(data.sources).flatMap((feed) => feed.agents)),
  )
  const title = source ? '管理关联与权限' : '接入来源'

  if (!service)
    return (
      <Dialog title={title} onClose={close}>
        <div className="form-body">
          <h3>暂无可用连接</h3>
          <p>
            请运维人员在服务环境中登记来源地址和只读凭据引用。每个接入范围使用独立的连接。
          </p>
          <p className="note">
            例如为手册设置 AGL_LINK_MANUAL 和
            AGL_MANUAL_SYNC，重启服务后在此选择连接。
          </p>
        </div>
      </Dialog>
    )

  function addAgent() {
    const value = agent.trim()
    if (!value) return
    if (value.length > 48 || !new RegExp('^' + slug + '$').test(value)) {
      setError('Agent 代号使用小写字母、数字和单个连字符，最多 48 个字符。')
      return
    }
    setAgents([...new Set([...agents, value])])
    setError('')
    setAgent('')
  }

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (busy) return
    setError('')
    setBusy(true)
    const access = {
      revision: data.revision,
      readers,
      agents: [...new Set([...agents, agent.trim()].filter(Boolean))],
    }
    try {
      if (source) {
        await request('admin/sources/' + name, 'PUT', access)
        done('已保存关联与读取权限')
      } else {
        await request('admin/sources', 'POST', {
          ...access,
          name: alias,
          link: slot,
          scope,
          retention,
          app: app || null,
          since: since ? new Date(since).toISOString() : null,
        })
        done('已接入来源，正在接收授权范围内的资料')
      }
    } catch (err) {
      setError(message(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Dialog title={title} onClose={close} wide>
      <form onSubmit={submit}>
        <div className="form-body">
          {source ? (
            <div className="note">
              <strong>{name}</strong> · {connectors[source.kind]} ·{' '}
              {source.scope}
            </div>
          ) : (
            <>
              <label>
                已授权连接
                <select
                  value={slot}
                  required
                  onChange={(event) => {
                    setSlot(event.target.value)
                    setAlias(event.target.value)
                    setScope('')
                    setApp('')
                    setSince('')
                    setReaders({})
                  }}
                >
                  {links.map((item) => (
                    <option key={item.name} value={item.name}>
                      {connectors[item.kind]} · {item.name} · {item.url}
                    </option>
                  ))}
                </select>
              </label>
              <div className="fields">
                <label>
                  来源代号
                  <input
                    required
                    maxLength={48}
                    value={alias}
                    pattern={slug}
                    placeholder="如 handbook"
                    title="小写字母、数字和单个连字符"
                    onChange={(event) => setAlias(event.target.value)}
                  />
                </label>
                <label>
                  {scopes[service.kind]}
                  <input
                    required
                    value={scope}
                    maxLength={200}
                    onChange={(event) => setScope(event.target.value)}
                  />
                </label>
                {service.kind === 'dify' && (
                  <label>
                    应用 ID
                    <input
                      required
                      value={app}
                      onChange={(event) => setApp(event.target.value)}
                    />
                  </label>
                )}
                {service.kind === 'langfuse' && (
                  <label>
                    历史起点（本地时间）
                    <input
                      required
                      type="datetime-local"
                      value={since}
                      onChange={(event) => setSince(event.target.value)}
                    />
                  </label>
                )}
              </div>
              <label>
                保留方式
                <select
                  value={retention}
                  onChange={(event) => setRetention(event.target.value)}
                >
                  <option value="reference">仅登记原件引用</option>
                  <option value="sealed">封存授权副本及修订</option>
                </select>
              </label>
              <div className="note">
                <Info size={16} />
                {data.coverage[service.kind]} 每 {data.interval}{' '}
                秒轮询。同步凭据引用为 {service.credential_env}。
              </div>
            </>
          )}
          <div>
            <h3>Agent 关联</h3>
            <p>共享同一份记录和历史。取消关联不影响成员权限。</p>
            <div className="inline">
              <input
                aria-label="Agent 代号"
                value={agent}
                placeholder="输入或选择 Agent 代号"
                maxLength={48}
                list="agent-options"
                pattern={slug}
                onChange={(event) => setAgent(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === 'Enter') {
                    event.preventDefault()
                    addAgent()
                  }
                }}
              />
              <datalist id="agent-options">
                {existing
                  .filter((value) => !agents.includes(value))
                  .map((value) => (
                    <option key={value}>{value}</option>
                  ))}
              </datalist>
              <button type="button" onClick={addAgent} disabled={!agent.trim()}>
                <Plus />
                关联
              </button>
            </div>
            {agents.length > 0 && (
              <div className="tags">
                {agents.map((id) => (
                  <button
                    key={id}
                    type="button"
                    className="chip"
                    aria-label={'解除关联 ' + id}
                    onClick={() =>
                      setAgents(agents.filter((value) => value !== id))
                    }
                  >
                    {id}
                    <X />
                  </button>
                ))}
              </div>
            )}
          </div>
          <div>
            <h3>成员读取权限</h3>
            <p>为获授权成员选择其本人的来源凭据引用。留空即不可读。</p>
            {Object.keys(data.members).map((member) => (
              <label key={member} className="reader">
                {member}
                <select
                  aria-label={member + ' 的读取凭据'}
                  value={readers[member] ?? ''}
                  onChange={(event) => {
                    const next = { ...readers }
                    if (event.target.value) next[member] = event.target.value
                    else delete next[member]
                    setReaders(next)
                  }}
                >
                  <option value="">未授权</option>
                  {options.map((ref) => (
                    <option
                      key={ref}
                      value={ref}
                      disabled={
                        readers[member] !== ref &&
                        Object.values(readers).includes(ref)
                      }
                    >
                      {ref}
                    </option>
                  ))}
                </select>
              </label>
            ))}
            {options.length === 0 && <p>该连接尚未登记成员只读凭据。</p>}
          </div>
          <ErrorNote text={error} />
        </div>
        <footer>
          <button type="button" onClick={close}>
            取消
          </button>
          <button type="submit" className="primary" disabled={busy}>
            {busy ? '保存中…' : source ? '保存更改' : '接入并同步'}
          </button>
        </footer>
      </form>
    </Dialog>
  )
}
