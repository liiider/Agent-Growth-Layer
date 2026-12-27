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
import type { ReactNode } from 'react'
import { message } from '../shared/api'
import type { Session } from '../shared/api'
import { Brand, ErrorNote } from '../shared/ui'

import { Admin } from '../features/admin/admin'
import { Catalog } from '../features/catalog/catalog'

const pages = {
  sources: { title: '来源管理', icon: Network },
  agents: { title: 'Agent 关联', icon: Bot },
  members: { title: '成员权限', icon: Users },
  catalog: { title: '上下文目录', icon: FolderOpen },
}

type Page = keyof typeof pages

function currentPage(admin: boolean, home: Page): Page {
  const name = window.location.hash.slice(1)
  if (admin && (name === 'sources' || name === 'agents' || name === 'members'))
    return name
  return !admin || name === 'catalog' ? 'catalog' : home
}

export function WorkspaceShell({
  session,
  onLogout,
  home = 'sources',
  controls,
  guide,
}: {
  session: Session
  onLogout?: () => Promise<void>
  home?: Page
  controls?: ReactNode
  guide?: ReactNode
}) {
  const [page, setPage] = useState(() => currentPage(session.admin, home))
  const [open, setOpen] = useState(false)
  const [error, setError] = useState('')
  useEffect(() => {
    function changePage() {
      setPage(currentPage(session.admin, home))
      setOpen(false)
    }
    window.addEventListener('hashchange', changePage)
    return () => window.removeEventListener('hashchange', changePage)
  }, [session.admin, home])
  async function logout() {
    try {
      await onLogout?.()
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
          {onLogout && (
            <button
              title="退出登录"
              aria-label="退出登录"
              className="icon"
              onClick={logout}
            >
              <LogOut />
            </button>
          )}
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
          {controls ?? (
            <span className="version">OpenViking {session.server}</span>
          )}
        </div>
        <main>
          {guide}
          <ErrorNote text={error} />
          {page === 'catalog' ? <Catalog /> : <Admin page={page} />}
        </main>
      </div>
    </div>
  )
}
