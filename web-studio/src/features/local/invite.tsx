import { Check, Copy, UserPlus } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import type { FormEvent } from 'react'
import { request } from '../../app/http'
import { ApiError, message } from '../../shared/api'
import { Dialog, ErrorNote } from '../../shared/ui'

type Ticket = { token: string; expires_in: number }

export function Invite({ close }: { close: () => void }) {
  const { t } = useTranslation()
  const [user, setUser] = useState('')
  const [ticket, setTicket] = useState<Ticket>()
  const [copied, setCopied] = useState(false)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const link = ticket ? location.origin + '/#join=' + ticket.token : ''

  async function create(event: FormEvent) {
    event.preventDefault()
    if (busy) return
    setBusy(true)
    setError('')
    try {
      setTicket(
        await request<Ticket>('local/invite', 'POST', { user: user.trim() }),
      )
    } catch (err) {
      setError(
        err instanceof ApiError && err.code === 'invalid'
          ? t('local.badName')
          : message(err),
      )
    } finally {
      setBusy(false)
    }
  }
  async function copy() {
    try {
      await navigator.clipboard.writeText(link)
      setCopied(true)
    } catch {
      setError(t('local.manual'))
    }
  }
  return (
    <Dialog title={t('local.invite')} onClose={close}>
      {ticket ? (
        <div className="form-body local-ticket">
          <p>
            {t('local.created', {
              name: user,
              minutes: ticket.expires_in / 60,
            })}
          </p>
          <label>
            {t('local.link')}
            <input
              readOnly
              spellCheck={false}
              value={link}
              onFocus={(event) => event.target.select()}
            />
          </label>
          <button className="primary" onClick={copy}>
            {copied ? <Check /> : <Copy />}
            {t(copied ? 'local.copied' : 'local.copy')}
          </button>
          <small>{t('local.privacy')}</small>
          <ErrorNote text={error} />
        </div>
      ) : (
        <form className="form-body local-ticket" onSubmit={create}>
          <p>{t('local.inviteHelp')}</p>
          <label>
            {t('local.user')}
            <input
              required
              autoComplete="off"
              maxLength={48}
              pattern="[a-zA-Z0-9_][a-zA-Z0-9_\-]{0,47}"
              value={user}
              onChange={(event) => setUser(event.target.value)}
              placeholder="morgan"
            />
          </label>
          <small>{t('local.badName')}</small>
          <div className="local-audience">
            <strong>{t('local.reader')}</strong>
            <p>{t('local.readAccess')}</p>
          </div>
          <ErrorNote text={error} />
          <button
            type="submit"
            className="primary"
            disabled={busy || !user.trim()}
          >
            <UserPlus />
            {busy ? t('common.loading') : t('local.create')}
          </button>
        </form>
      )}
    </Dialog>
  )
}
