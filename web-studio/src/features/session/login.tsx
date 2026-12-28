import { Language } from '../../i18n/language'
import { useTranslation } from 'react-i18next'
import { useState } from 'react'
import type { FormEvent } from 'react'
import { ArrowRight, Eye, EyeOff, KeyRound, LockKeyhole } from 'lucide-react'
import { message } from '../../shared/api'
import { request } from '../../app/http'
import type { Session } from '../../shared/api'
import { Brand, ErrorNote } from '../../shared/ui'
import { Illustration } from './illustration'
import { Feedback } from '../../shared/feedback'

export function Login({
  initialError,
  onLogin,
}: {
  initialError: string
  onLogin: (session: Session) => void
}) {
  const { t } = useTranslation()
  const [key, setKey] = useState('')
  const [show, setShow] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(initialError)
  async function submit(event: FormEvent) {
    event.preventDefault()
    if (busy) return
    setBusy(true)
    setError('')
    try {
      onLogin(
        await request<Session>('session', 'POST', { api_key: key.trim() }),
      )
    } catch (err) {
      setError(message(err))
      setKey('')
      setShow(false)
    } finally {
      setBusy(false)
    }
  }

  return (
    <main className="login">
      <section className="welcome">
        <Brand />
        <div className="welcome-content">
          <Illustration />
          <h2>{t('login.headline')}</h2>
          <p>{t('login.intro')}</p>
        </div>
        <small>Agent Growth Layer</small>
      </section>
      <section className="login-body">
        <Brand />
        <form onSubmit={submit}>
          <Language />
          <h1>{t('feedback.login')}</h1>
          <p>{t('login.keyHelp')}</p>
          <label htmlFor="personal-key">{t('login.key')}</label>
          <div className="key-field">
            <KeyRound size={18} />
            <input
              id="personal-key"
              type={show ? 'text' : 'password'}
              value={key}
              onChange={(event) => setKey(event.target.value)}
              placeholder={t('login.placeholder')}
              autoComplete="off"
              required
              maxLength={4096}
            />
            <button
              type="button"
              className="icon"
              aria-label={show ? t('login.hide') : t('login.show')}
              onClick={() => setShow(!show)}
            >
              {show ? <EyeOff /> : <Eye />}
            </button>
          </div>
          <ErrorNote text={error} />
          <button
            className="primary"
            type="submit"
            disabled={busy || !key.trim()}
          >
            {busy ? t('login.busy') : t('login.enter')}
            <ArrowRight size={17} />
          </button>
          <small>
            <LockKeyhole size={15} />
            {t('login.warning')}
          </small>
          <Feedback screen="login" />
        </form>
      </section>
    </main>
  )
}
