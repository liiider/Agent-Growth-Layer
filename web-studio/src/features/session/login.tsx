import { useState } from 'react'
import type { FormEvent } from 'react'
import { ArrowRight, Eye, EyeOff, KeyRound, LockKeyhole } from 'lucide-react'
import { message } from '../../shared/api'
import { request } from '../../app/http'
import type { Session } from '../../shared/api'
import { Brand, ErrorNote } from '../../shared/ui'
import { Illustration } from './illustration'

export function Login({
  initialError,
  onLogin,
}: {
  initialError: string
  onLogin: (session: Session) => void
}) {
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
          <h2>一份资料，多个 Agent 共享</h2>
          <p>集中管理来源与授权，追溯每一次修订。</p>
        </div>
        <small>Agent Growth Layer</small>
      </section>
      <section className="login-body">
        <Brand />
        <form onSubmit={submit}>
          <h1>登录工作区</h1>
          <p>使用你的 OpenViking 个人 API 密钥。</p>
          <label htmlFor="personal-key">个人密钥</label>
          <div className="key-field">
            <KeyRound size={18} />
            <input
              id="personal-key"
              type={show ? 'text' : 'password'}
              value={key}
              onChange={(event) => setKey(event.target.value)}
              placeholder="输入个人 API 密钥"
              autoComplete="off"
              required
              maxLength={4096}
            />
            <button
              type="button"
              className="icon"
              aria-label={show ? '隐藏密钥' : '显示密钥'}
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
            {busy ? '正在登录…' : '进入工作区'}
            <ArrowRight size={17} />
          </button>
          <small>
            <LockKeyhole size={15} />
            请勿使用根密钥或同步账号密钥。
          </small>
        </form>
      </section>
    </main>
  )
}
