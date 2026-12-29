import { Language } from '../i18n/language'
import { useTranslation } from 'react-i18next'
import { useEffect, useState } from 'react'
import {
  Bot,
  ChevronRight,
  FolderOpen,
  FolderTree,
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
import { SharedFolder } from '../features/catalog/shared-folder'
import { useClient } from '../shared/client'
import { Feedback } from '../shared/feedback'

const pages = {
  sources: { title: 'nav.sources', icon: Network },
  agents: { title: 'nav.agents', icon: Bot },
  members: { title: 'nav.members', icon: Users },
  catalog: { title: 'nav.catalog', icon: FolderOpen },
  shared: { title: 'nav.shared', icon: FolderTree },
}

type Page = keyof typeof pages

function currentPage(
  session: Session,
  home: Page,
  hasShared: boolean,
  hash: string,
): Page {
  const name = hash.slice(1).split('?')[0]
  if (hasShared && name === 'shared') return 'shared'
  if (
    session.admin &&
    (name === 'sources' ||
      name === 'agents' ||
      (name === 'members' && !session.local))
  )
    return name
  return (!session.admin && !session.local) || name === 'catalog'
    ? 'catalog'
    : home
}

export function WorkspaceShell({
  session,
  onLogout,
  home = 'sources',
  controls,
  guide,
  files,
}: {
  session: Session
  onLogout?: () => Promise<void>
  home?: Page
  controls?: ReactNode
  guide?: ReactNode
  files?: ReactNode
}) {
  const { t } = useTranslation()
  const { shared } = useClient()
  const [hash, setHash] = useState(() => window.location.hash)
  const page = currentPage(session, home, !!shared, hash)
  const [open, setOpen] = useState(false)
  const [error, setError] = useState('')
  useEffect(() => {
    function changePage() {
      setHash(window.location.hash)
      setOpen(false)
    }
    window.addEventListener('hashchange', changePage)
    return () => window.removeEventListener('hashchange', changePage)
  }, [])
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
        <nav aria-label={t('nav.navigation')}>
          {(Object.keys(pages) as Page[]).map((key) => {
            if (session.local && key === 'members') return null
            if (
              key === 'shared' ? !shared : !session.admin && key !== 'catalog'
            )
              return null
            const { icon: Icon, title } = pages[key]
            return (
              <a
                key={key}
                href={'#' + key}
                aria-current={key === page ? 'page' : undefined}
                onClick={() => setOpen(false)}
              >
                <Icon size={18} />
                {t(title)}
              </a>
            )
          })}
        </nav>
        <div className="account">
          <span className="avatar">{session.member[0].toUpperCase()}</span>
          <div>
            <strong>{session.member}</strong>
            <small>{session.admin ? t('nav.admin') : t('nav.member')}</small>
          </div>
          {onLogout && (
            <button
              title={t('nav.logout')}
              aria-label={t('nav.logout')}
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
            aria-label={t('nav.menu')}
          >
            {open ? <X /> : <Menu />}
          </button>
          <span className="breadcrumb">
            {t('nav.workspace')} <ChevronRight size={14} />
          </span>
          <strong>{t(pages[page].title)}</strong>
          {controls ?? (
            <>
              <span className="version">OpenViking {session.server}</span>
              <Language />
              <Feedback screen={page} />
            </>
          )}
        </div>
        <main>
          {guide}
          <ErrorNote text={error} />
          {page === 'shared' ? (
            (files ?? (shared && <SharedFolder reader={shared} />))
          ) : page === 'catalog' ? (
            <Catalog hash={shared ? hash : ''} />
          ) : (
            <Admin page={page} />
          )}
        </main>
      </div>
    </div>
  )
}
