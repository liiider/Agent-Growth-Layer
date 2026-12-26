import { useEffect, useState } from 'react'
import {
  Bot,
  ChevronRight,
  FolderOpen,
  Layers3,
  LogOut,
  Menu,
  Network,
  Users,
  X,
} from 'lucide-react'
import { ApiError, message, request } from '../shared/api'
import type { Session } from '../shared/api'
import { Brand, ErrorNote, Loading } from '../shared/ui'
import { Login } from '../features/session/login'
import { Admin } from '../features/admin/admin'
import { Catalog } from '../features/catalog/catalog'

const pages = {
  sources: { title: '来源管理', icon: Network },
  agents: { title: 'Agent 关联', icon: Bot },
  members: { title: '成员权限', icon: Users },
  catalog: { title: '上下文目录', icon: FolderOpen },
}

type Page = keyof typeof pages

function currentPage(admin: boolean): Page {
  const name = window.location.hash.slice(1)
  if (admin && (name === 'sources' || name === 'agents' || name === 'members'))
    return name
  return !admin || name === 'catalog' ? 'catalog' : 'sources'
}

function WorkspaceShell({
  session,
  onLogout,
}: {
  session: Session
  onLogout: () => void
}) {
  const [page, setPage] = useState(() => currentPage(session.admin))
  const [open, setOpen] = useState(false)
  const [error, setError] = useState('')
  useEffect(() => {
    function changePage() {
      setPage(currentPage(session.admin))
      setOpen(false)
    }
    window.addEventListener('hashchange', changePage)
    return () => window.removeEventListener('hashchange', changePage)
  }, [session.admin])
  async function logout() {
    try {
      await request('session', 'DELETE')
      history.replaceState(null, '', location.pathname)
      onLogout()
    } catch (err) {
      setError(message(err))
    }
  }
  return (
    <div className="shell">
      <aside className={open ? 'sidebar expanded' : 'sidebar'}>
        <Brand />
        <div className="workspace-label">
          <Layers3 size={17} />
          <span>{session.workspace}</span>
        </div>
        <nav aria-label="工作区导航">
          {(Object.keys(pages) as Page[]).map((key) => {
            if (!session.admin && key !== 'catalog') return null
            const { icon: Icon, title } = pages[key]
            return (
              <a
                key={key}
                href={'#' + key}
                aria-current={key === page ? 'page' : undefined}
                onClick={() => setOpen(false)}
              >
                <Icon size={18} />
                {title}
              </a>
            )
          })}
        </nav>
        <div className="account">
          <span className="avatar">{session.member[0].toUpperCase()}</span>
          <div>
            <strong>{session.member}</strong>
            <small>{session.admin ? '管理员' : '工作区成员'}</small>
          </div>
          <button
            title="退出登录"
            aria-label="退出登录"
            className="icon"
            onClick={logout}
          >
            <LogOut />
          </button>
        </div>
      </aside>
      <div className="main">
        <div className="topbar">
          <button
            className="icon menu"
            onClick={() => setOpen(!open)}
            aria-expanded={open}
            aria-label="展开导航"
          >
            {open ? <X /> : <Menu />}
          </button>
          <span className="breadcrumb">
            工作区 <ChevronRight size={14} />
          </span>
          <strong>{pages[page].title}</strong>
          <span className="version">OpenViking {session.server}</span>
        </div>
        <main>
          <ErrorNote text={error} />
          {page === 'catalog' ? <Catalog /> : <Admin key={page} page={page} />}
        </main>
      </div>
    </div>
  )
}

export function App() {
  const [session, setSession] = useState<Session | null>()
  const [error, setError] = useState('')
  useEffect(() => {
    const abort = new AbortController()
    const expired = () => {
      setError('登录已过期，请重新登录。')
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
    <WorkspaceShell
      session={session}
      onLogout={() => {
        setSession(null)
        setError('')
      }}
    />
  )
}
