import { ArrowRight, FolderLock, Laptop, LogOut } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { http, request } from '../../app/http'
import { WorkspaceShell } from '../../app/workspace'
import { ClientContext } from '../../shared/client'
import i18n from '../../i18n'
import { Language } from '../../i18n/language'
import { ApiError, message } from '../../shared/api'
import type { Session } from '../../shared/api'
import { Brand, ErrorNote, Loading } from '../../shared/ui'
import { Feedback } from '../../shared/feedback'
import { Files } from './files'
import { recordTarget } from '../catalog/links'
import { currentTarget, documentFragment } from './links'
import './local.css'

function takeEntry() {
  const fragment = new URLSearchParams(window.location.hash.slice(1))
  const owner = fragment.get('open')
  const invitation = fragment.get('join')
  if (owner || invitation) {
    const fragment = documentFragment(currentTarget())
    history.replaceState(
      null,
      '',
      location.pathname + location.search + fragment,
    )
  }
  return { owner, invitation }
}

const initial = takeEntry()

export default function Local() {
  const { t } = useTranslation()
  const [session, setSession] = useState<Session | null>()
  const [invitation, setInvitation] = useState(initial.invitation)
  const [remember, setRemember] = useState(false)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    document.title = t('local.title') + ' · AGL Studio'
  }, [t])
  useEffect(() => {
    const abort = new AbortController()
    const expired = () => {
      setError(i18n.t('local.expired'))
      setSession(null)
    }
    function entryChanged() {
      const params = new URLSearchParams(location.hash.slice(1))
      if (params.has('join') || params.has('open')) location.reload()
    }
    window.addEventListener('hashchange', entryChanged)
    window.addEventListener('session-expired', expired)
    const owner = initial.owner
    initial.owner = null
    initial.invitation = null
    const pending = owner
      ? request<Session>('local/open', 'POST', { token: owner }, abort.signal)
      : request<Session>('session', 'GET', undefined, abort.signal)
    pending.then(setSession).catch((err) => {
      if (abort.signal.aborted) return
      if (!(err instanceof ApiError && err.code === 'credentials'))
        setError(message(err))
      else if (owner) setError(i18n.t('local.expired'))
      setSession(null)
    })
    return () => {
      abort.abort()
      window.removeEventListener('hashchange', entryChanged)
      window.removeEventListener('session-expired', expired)
    }
  }, [])

  async function signOut() {
    setBusy(true)
    try {
      await request('session', 'DELETE')
      setSession(null)
      setError('')
    } catch (err) {
      setError(message(err))
    } finally {
      setBusy(false)
    }
  }

  async function join() {
    setBusy(true)
    setError('')
    try {
      setSession(
        await request<Session>('local/join', 'POST', {
          token: invitation,
          remember,
        }),
      )
      setInvitation(null)
    } catch (err) {
      setError(
        err instanceof ApiError && err.code === 'credentials'
          ? t('local.badInvite')
          : message(err),
      )
    } finally {
      setBusy(false)
    }
  }

  if (session === undefined) return <Loading />
  if (session?.sources && !invitation)
    return (
      <ClientContext.Provider value={http}>
        <WorkspaceShell
          session={session}
          home="shared"
          onLogout={signOut}
          guide={<ErrorNote text={error} />}
          files={<Files session={session} />}
        />
      </ClientContext.Provider>
    )
  return (
    <div className="local-app">
      <header className="local-top">
        <Brand />
        <div className="inline">
          <Language />
          <Feedback screen="shared" />
          {session && (
            <button
              className="icon"
              disabled={busy}
              title={t('nav.logout')}
              aria-label={t('nav.logout')}
              onClick={signOut}
            >
              <LogOut />
            </button>
          )}
        </div>
      </header>
      {session && !invitation ? (
        <main className="local-content">
          <div className="local-person">
            <span className="avatar">{session.member[0].toUpperCase()}</span>
            <div>
              <strong>{session.member}</strong>
              <small>
                {session.admin ? t('local.owner') : t('local.reader')}
              </small>
            </div>
            <span>
              <Laptop size={16} /> OpenViking {session.server}
            </span>
          </div>
          <ErrorNote text={error} />
          {recordTarget(location.hash) && (
            <ErrorNote text={t('errors.not_visible')} />
          )}
          <Files session={session} />
        </main>
      ) : (
        <main className="local-gate panel">
          <span className="metric-icon">
            <FolderLock size={21} />
          </span>
          <h1>{invitation ? t('local.invited') : t('local.signIn')}</h1>
          <p>
            {invitation
              ? session
                ? t('local.separate')
                : t('local.readAccess')
              : t('local.reopen')}
          </p>
          <ErrorNote text={error} />
          {invitation && !session && (
            <>
              <label className="local-remember">
                <input
                  type="checkbox"
                  checked={remember}
                  disabled={busy}
                  onChange={(event) => setRemember(event.target.checked)}
                />
                <span>
                  {t('local.remember')}
                  <small>{t('local.personalDevice')}</small>
                </span>
              </label>
              <button className="primary" disabled={busy} onClick={join}>
                {busy ? t('common.loading') : t('local.accept')} <ArrowRight />
              </button>
            </>
          )}
          {invitation && session && (
            <button onClick={() => setInvitation(null)}>
              {t('local.back')}
            </button>
          )}
        </main>
      )}
    </div>
  )
}
