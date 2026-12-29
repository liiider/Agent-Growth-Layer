import { Check, Copy, UserPlus } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import type { FormEvent } from 'react'
import { request } from '../../app/http'
import { ApiError, message } from '../../shared/api'
import { Dialog, ErrorNote, Loading } from '../../shared/ui'
import { useAudience } from './audience'
import { ReaderSite } from './site'
import { documentFragment } from './links'
import type { FileTarget } from './links'

type Ticket = { token: string; expires_in: number; site: string }

export function Invite({
  initial,
  target,
  close,
}: {
  initial: string
  target?: FileTarget
  close: () => void
}) {
  const { t } = useTranslation()
  const { audience, failure } = useAudience()
  const [user, setUser] = useState(initial)
  const [remote, setRemote] = useState<boolean>()
  const [address, setAddress] = useState('')
  const anotherDevice = remote ?? !!audience?.site
  const [ticket, setTicket] = useState<Ticket>()
  const [copied, setCopied] = useState<'link' | 'note'>()
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const link = ticket
    ? (ticket.site || location.origin) +
      '/' +
      documentFragment(target, ticket.token)
    : ''
  const note = ticket
    ? [
        t('local.addressed', { name: user }),
        target && t('local.firstFile', { name: target.name }),
        t(ticket.site ? 'local.openRemote' : 'local.openHere', {
          minutes: ticket.expires_in / 60,
        }),
        t('local.readAccess'),
      ]
        .filter(Boolean)
        .join('\n')
    : ''

  async function create(event: FormEvent) {
    event.preventDefault()
    if (busy || !audience) return
    setBusy(true)
    setError('')
    try {
      let site = anotherDevice ? audience.site : ''
      if (anotherDevice && !site) {
        try {
          const connected = await request<{ site: string }>(
            'local/site',
            'PUT',
            {
              site: address.trim(),
              previous: '',
            },
          )
          site = connected.site
        } catch (err) {
          setError(
            err instanceof ApiError && err.code === 'invalid'
              ? t('local.invalidSite')
              : message(err),
          )
          return
        }
      }
      setTicket(
        await request<Ticket>('local/invite', 'POST', {
          user: user.trim(),
          site,
        }),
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
  async function copy(kind: 'link' | 'note') {
    setError('')
    try {
      const text = kind === 'note' ? note + '\n' + link : link
      await navigator.clipboard.writeText(text)
      setCopied(kind)
    } catch {
      setError(t('local.manual'))
    }
  }
  return (
    <Dialog title={t('local.invite')} onClose={close}>
      {ticket ? (
        <div className="form-body local-ticket">
          <p className="local-note">{note}</p>
          <label>
            {t('local.link')}
            <input
              readOnly
              spellCheck={false}
              value={link}
              onFocus={(event) => event.target.select()}
            />
          </label>
          <button className="primary" onClick={() => void copy('note')}>
            {copied === 'note' ? <Check /> : <Copy />}
            {t(copied === 'note' ? 'local.copied' : 'local.copyNote')}
          </button>
          <button onClick={() => void copy('link')}>
            {copied === 'link' ? <Check /> : <Copy />}
            {t(copied === 'link' ? 'local.copied' : 'local.copy')}
          </button>
          <small>{t('local.privacy')}</small>
          <ErrorNote text={error} />
        </div>
      ) : !audience ? (
        <div className="form-body">
          {failure ? <ErrorNote text={failure} /> : <Loading />}
        </div>
      ) : (
        <form className="form-body local-ticket" onSubmit={create}>
          <p>{t('local.inviteHelp')}</p>
          {target && (
            <p className="local-target">
              {t('local.inviteTarget', { name: target.name })}
            </p>
          )}
          <label>
            {t('local.user')}
            <input
              required
              autoComplete="off"
              disabled={busy}
              maxLength={48}
              pattern="[a-zA-Z0-9_][a-zA-Z0-9_\-]{0,47}"
              value={user}
              onChange={(event) => setUser(event.target.value)}
              placeholder="morgan"
            />
          </label>
          <small>{t('local.badName')}</small>
          <fieldset className="local-options" disabled={busy}>
            <legend>{t('local.where')}</legend>
            <label>
              <input
                type="radio"
                name="device"
                checked={!anotherDevice}
                onChange={() => setRemote(false)}
              />
              {t('local.thisComputer')}
            </label>
            <label>
              <input
                type="radio"
                name="device"
                checked={anotherDevice}
                onChange={() => setRemote(true)}
              />
              {t('local.anotherDevice')}
            </label>
          </fieldset>
          {anotherDevice &&
            (audience.site ? (
              <small className="local-domain">{audience.site}</small>
            ) : (
              <ReaderSite
                address={address}
                change={setAddress}
                disabled={busy}
              />
            ))}
          {(audience.readers.includes(user) ||
            audience.pending.includes(user)) && (
            <small className="local-notice">{t('local.privacy')}</small>
          )}
          <div className="local-audience">
            <strong>{t('local.reader')}</strong>
            <p>{t('local.readAccess')}</p>
          </div>
          <ErrorNote text={error} />
          <button
            type="submit"
            className="primary"
            disabled={
              busy ||
              !user.trim() ||
              (anotherDevice && !audience.site && !address.trim())
            }
          >
            <UserPlus />
            {busy
              ? t('common.loading')
              : t(
                  anotherDevice && !audience.site
                    ? 'local.enableInvite'
                    : 'local.create',
                )}
          </button>
        </form>
      )}
    </Dialog>
  )
}
