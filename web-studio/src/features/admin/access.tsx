import { Plus, X } from 'lucide-react'
import type { Workspace } from '../../shared/api'

export const slug = '[a-z0-9]+(-[a-z0-9]+)*'

type AccessProps = {
  data: Workspace
  agents: string[]
  agent: string
  readers: Record<string, string>
  options: string[]
  reserved?: string | null
  setAgent: (value: string) => void
  setAgents: (value: string[]) => void
  setReaders: (value: Record<string, string>) => void
  setError: (value: string) => void
}

export function AccessFields({
  data,
  agents,
  agent,
  readers,
  options,
  reserved,
  setAgent,
  setAgents,
  setReaders,
  setError,
}: AccessProps) {
  const existing = Array.from(
    new Set(Object.values(data.sources).flatMap((feed) => feed.agents)),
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

  return (
    <>
      {' '}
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
        {reserved && (
          <p>
            管理员专用凭据为 <code>{reserved}</code>，授权后可在目录中查阅。
          </p>
        )}
        {Object.keys(data.members).map((member) => (
          <label key={member} className="reader">
            {member}
            <select
              aria-label={member + ' 的读取凭据'}
              value={Object.hasOwn(readers, member) ? readers[member] : ''}
              onChange={(event) => {
                const next = { ...readers, [member]: event.target.value }
                if (!event.target.value) delete next[member]
                setReaders(next)
              }}
            >
              <option value="">未授权</option>
              {options.map((ref) => (
                <option
                  key={ref}
                  value={ref}
                  disabled={
                    (reserved === ref &&
                      data.members[member] !== data.admin_user) ||
                    (readers[member] !== ref &&
                      Object.values(readers).includes(ref))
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
    </>
  )
}
