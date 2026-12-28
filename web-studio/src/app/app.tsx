import i18n from '../i18n'
import { useTranslation } from 'react-i18next'
import { useEffect, useState } from 'react'
import { ApiError, message } from '../shared/api'
import type { Session } from '../shared/api'
import { Loading } from '../shared/ui'
import { ClientContext } from '../shared/client'
import { Login } from '../features/session/login'
import { http, request } from './http'
import { WorkspaceShell } from './workspace'

export function App() {
  const { t } = useTranslation()
  useEffect(() => {
    document.title = t('nav.title')
  }, [t])
  const [session, setSession] = useState<Session | null>()
  const [error, setError] = useState('')
  useEffect(() => {
    const abort = new AbortController()
    const expired = () => {
      setError(i18n.t('nav.expired'))
      setSession(null)
    }
    window.addEventListener('session-expired', expired)
    request<Session>('session', 'GET', undefined, abort.signal)
      .then(setSession)
      .catch((err) => {
        if (abort.signal.aborted) return
        if (!(err instanceof ApiError && err.code === 'credentials'))
          setError(message(err))
        setSession(null)
      })
    return () => {
      abort.abort()
      window.removeEventListener('session-expired', expired)
    }
  }, [])
  if (session === undefined) return <Loading />
  if (!session) return <Login initialError={error} onLogin={setSession} />
  return (
    <ClientContext.Provider value={http}>
      <WorkspaceShell
        session={session}
        onLogout={async () => {
          await request('session', 'DELETE')
          history.replaceState(null, '', location.pathname + location.search)
          setSession(null)
          setError('')
        }}
      />
    </ClientContext.Provider>
  )
}
