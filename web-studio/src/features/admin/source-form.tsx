import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { Check, CircleCheck, Info } from 'lucide-react'
import { connectors, message } from '../../shared/api'
import type { Source, Workspace } from '../../shared/api'
import { useClient } from '../../shared/client'
import { Dialog, ErrorNote } from '../../shared/ui'
import { AccessFields, slug } from './access'
import { DatasetPicker } from './datasets'
import './onboarding.css'

const scopes = {
  ragflow: '数据集 ID',
  mem0: '记忆所属用户 ID',
  dify: '终端用户 ID',
  langfuse: '项目 ID',
}

const steps = ['确认连接', '选择范围', '关联与授权', '确认同步']

export function SourceForm({
  data,
  name,
  close,
  done,
}: {
  data: Workspace
  name: string
  close: () => void
  done: (notice: string, created?: string) => void
}) {
  const client = useClient()
  const [step, setStep] = useState(0)
  const [page, setPage] = useState(1)
  const [manual, setManual] = useState(false)
  const source = Object.hasOwn(data.sources, name)
    ? data.sources[name]
    : undefined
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
  const [retention, setRetention] = useState<Source['retention']>('reference')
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
  const title = source ? '管理关联与权限' : '接入来源'
  const selected = source
    ? data.links.find((item) => item.credential_env === source.credential_env)
    : link
  const heading = useRef<HTMLHeadingElement>(null)
  useEffect(() => {
    if (!source) heading.current?.focus()
  }, [step, source])
  if (!service)
    return (
      <Dialog title={title} onClose={close}>
        <div className="form-body">
          <h3>暂无可用连接</h3>
          {data.sample ? (
            <p>
              示例连接已全部使用。可重置示例，或在「练习首次接入」中从头配置。
            </p>
          ) : (
            <>
              <p>
                请运维人员在服务环境中登记来源地址和只读凭据引用。每个接入范围使用独立的连接。
              </p>
              <p className="note">
                例如为手册设置 AGL_LINK_MANUAL 和
                AGL_MANUAL_SYNC，重新加载服务后在此选择连接。
              </p>
            </>
          )}
        </div>
      </Dialog>
    )

  const access = { agents, readers, revision: data.revision }
  const canContinue = step !== 0 || data.collector_ready
  async function submit(event: FormEvent) {
    event.preventDefault()
    if (busy) return
    setError('')
    const pending = agent.trim()
    const updated = pending ? [...new Set([...agents, pending])] : agents
    if (!source && step < steps.length - 1) {
      if (!canContinue) return
      if (step === 1 && Object.hasOwn(data.sources, alias)) {
        setError('来源代号已使用，请换一个代号。')
        return
      }
      if (step === 2) {
        setAgents(updated)
        setAgent('')
      }
      setStep(step + 1)
      return
    }
    setBusy(true)
    try {
      if (source) {
        await client.updateAccess(name, { ...access, agents: updated })
        done('已保存关联与读取权限')
      } else {
        await client.addSource({
          ...access,
          name: alias,
          link: slot,
          scope,
          retention,
          app: app || null,
          since: since ? new Date(since).toISOString() : null,
        })
        done('', alias)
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
              <ol className="wizard-steps" aria-label="接入步骤">
                {steps.map((label, index) => (
                  <li
                    key={label}
                    aria-current={index === step ? 'step' : undefined}
                    className={index < step ? 'past' : ''}
                  >
                    <span>
                      {index < step ? <Check size={14} /> : index + 1}
                    </span>
                    {label}
                  </li>
                ))}
              </ol>
              <h3 className="step-heading" ref={heading} tabIndex={-1}>
                {steps[step]}
              </h3>
            </>
          )}
          {!source && step === 0 && (
            <>
              <div className="connection-summary">
                <strong>
                  <CircleCheck size={16} />{' '}
                  {data.sample ? '模拟连接 OpenViking' : '已连接 OpenViking'}
                </strong>
                <dl>
                  <dt>服务地址</dt>
                  <dd>{data.endpoint}</dd>
                  <dt>账号</dt>
                  <dd>{data.account}</dd>
                  <dt>授权目录</dt>
                  <dd>{data.directory}</dd>
                </dl>
              </div>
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
                    setRetention('reference')
                    setAgents([])
                    setAgent('')
                    setPage(1)
                    setManual(false)
                  }}
                >
                  {links.map((item) => (
                    <option key={item.name} value={item.name}>
                      {connectors[item.kind]} · {item.name} · {item.url}
                    </option>
                  ))}
                </select>
              </label>

              {data.collector_ready ? (
                <p>
                  已登记独立同步身份。选择运维预先授权的连接，下一步指定要接收的资料。
                </p>
              ) : (
                <p className="error">
                  请运维人员在服务端设置
                  AGL_COLLECTOR_KEY，重新加载服务后再接入。
                </p>
              )}
            </>
          )}
          {!source && step === 1 && (
            <>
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
                {link?.kind === 'ragflow' && link.admin_reader ? (
                  <DatasetPicker
                    key={slot}
                    link={slot}
                    page={page}
                    scope={scope}
                    select={setScope}
                    turn={setPage}
                    manual={manual}
                    setManual={setManual}
                  />
                ) : (
                  <label>
                    {scopes[service.kind]}
                    <input
                      required
                      value={scope}
                      maxLength={200}
                      pattern="[A-Za-z0-9_][A-Za-z0-9_.@+\-]{0,199}"
                      onChange={(event) => setScope(event.target.value)}
                    />
                  </label>
                )}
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
                  onChange={(event) =>
                    setRetention(
                      event.target.value === 'sealed' ? 'sealed' : 'reference',
                    )
                  }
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
          {(source || step === 2) && (
            <AccessFields
              data={data}
              agents={agents}
              agent={agent}
              readers={readers}
              options={options}
              reserved={selected?.admin_reader}
              setAgent={setAgent}
              setAgents={setAgents}
              setReaders={setReaders}
              setError={setError}
            />
          )}
          {!source && step === 3 && (
            <>
              <dl className="review">
                <dt>来源</dt>
                <dd>
                  {alias} · {connectors[service.kind]}
                </dd>
                <dt>服务地址</dt>
                <dd>{service.url}</dd>
                <dt>{scopes[service.kind]}</dt>
                <dd>{scope}</dd>
                {app && (
                  <>
                    <dt>应用 ID</dt>
                    <dd>{app}</dd>
                  </>
                )}
                {since && (
                  <>
                    <dt>历史起点</dt>
                    <dd>{since.replace('T', ' ')}</dd>
                  </>
                )}
                <dt>保留方式</dt>
                <dd>
                  {retention === 'sealed'
                    ? '封存授权副本及修订'
                    : '仅登记原件引用'}
                </dd>
                <dt>关联 Agent</dt>
                <dd>{agents.join(' · ') || '未关联'}</dd>
                <dt>读取成员</dt>
                <dd>
                  {Object.keys(data.members)
                    .filter((member) => Object.hasOwn(readers, member))
                    .join(' · ') || '未授权'}
                </dd>
                <dt>同步间隔</dt>
                <dd>{data.interval} 秒</dd>
              </dl>
              {!Object.keys(readers).length && (
                <div className="note">
                  尚未分配读取权限。接收后，所有成员的目录中都不会显示此来源。
                </div>
              )}
              <p>
                确认后将开始接收此范围内的记录。
                {retention === 'sealed'
                  ? '请确认已获准保留内容副本。'
                  : '正文留在原系统。'}
              </p>
            </>
          )}
          <ErrorNote text={error} />
        </div>
        <footer>
          {!source && step > 0 ? (
            <button
              type="button"
              disabled={busy}
              onClick={() => {
                setError('')
                setStep(step - 1)
              }}
            >
              上一步
            </button>
          ) : (
            <button type="button" disabled={busy} onClick={close}>
              取消
            </button>
          )}
          <button
            type="submit"
            className="primary"
            disabled={busy || (!source && !canContinue)}
          >
            {busy
              ? '保存中…'
              : source
                ? '保存更改'
                : step === 3
                  ? '接入并同步'
                  : '下一步'}
          </button>
        </footer>
      </form>
    </Dialog>
  )
}
