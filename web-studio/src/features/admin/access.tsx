import i18n from '../../i18n'
import { useTranslation } from 'react-i18next'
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
  const { t } = useTranslation()
  const existing = Array.from(
    new Set(Object.values(data.sources).flatMap((feed) => feed.agents)),
  )

  const admin = Object.keys(data.members).find(
    (name) => data.members[name] === data.admin_user,
  )

  function addAgent() {
    const value = agent.trim()
    if (!value) return
    if (value.length > 48 || !new RegExp('^' + slug + '$').test(value)) {
      setError(i18n.t('access.invalidAgent'))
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
        <h3>{t('nav.agents')}</h3>
        <p>{t('access.help')}</p>
        <div className="inline">
          <input
            aria-label={t('access.agent')}
            value={agent}
            placeholder={t('access.choose')}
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
            {t('access.link')}
          </button>
        </div>
        {agents.length > 0 && (
          <div className="tags">
            {agents.map((id) => (
              <button
                key={id}
                type="button"
                className="chip"
                aria-label={t('access.unlink') + id}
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
        <h3>{t('access.readers')}</h3>
        <p>{t('access.readerHelp')}</p>
        {reserved && (
          <p>
            {t('access.pinned')} <code>{reserved}</code>
            {t('access.pinnedHint')}
          </p>
        )}
        {admin &&
          reserved &&
          options.includes(reserved) &&
          !Object.hasOwn(readers, admin) &&
          !Object.values(readers).includes(reserved) && (
            <button
              type="button"
              className="own-reader"
              onClick={() => setReaders({ ...readers, [admin]: reserved })}
            >
              {t('access.assign')}
            </button>
          )}
        {Object.keys(data.members).map((member) => (
          <label key={member} className="reader">
            {member}
            <select
              aria-label={t('access.reader', { member })}
              value={Object.hasOwn(readers, member) ? readers[member] : ''}
              onChange={(event) => {
                const next = { ...readers, [member]: event.target.value }
                if (!event.target.value) delete next[member]
                setReaders(next)
              }}
            >
              <option value="">{t('access.none')}</option>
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
        {options.length === 0 && <p>{t('access.empty')}</p>}
      </div>
    </>
  )
}
