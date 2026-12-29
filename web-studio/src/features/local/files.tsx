import { ArrowUp, CheckCircle2, RefreshCw, UserPlus } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { http } from '../../app/http'
import type { Session } from '../../shared/api'
import { Heading } from '../../shared/ui'
import { Listing } from '../catalog/shared-folder'
import { Share } from './share'
import { Invite } from './invite'

export type Audience = { readers: string[]; revision: string }

export function Files({ session }: { session: Session }) {
  const { t } = useTranslation()
  const [trail, setTrail] = useState([{ path: '', offset: 0 }])
  const [revision, refresh] = useState(0)
  const [published, setPublished] = useState('')
  const [invite, setInvite] = useState(false)
  const current = trail[trail.length - 1]
  const parent = trail[trail.length - 2]

  function onPublished(name: string) {
    setPublished(name)
    setTrail([{ path: '', offset: 0 }])
    refresh((value) => value + 1)
  }

  return (
    <>
      <Heading
        title={t('local.title')}
        intro={session.admin ? t('local.intro') : t('local.readerIntro')}
      >
        {session.admin && (
          <button onClick={() => setInvite(true)}>
            <UserPlus />
            {t('local.invite')}
          </button>
        )}
      </Heading>
      {session.admin && <Share onPublished={onPublished} />}
      {published && (
        <div className="local-receipt" role="status">
          <CheckCircle2 size={19} />
          <span>{t('local.published', { name: published })}</span>
          <button className="text-action" onClick={() => setInvite(true)}>
            {t('local.shareNext')}
          </button>
        </div>
      )}
      <div className="local-section">
        <h2>{t('local.files')}</h2>
        <div className="inline">
          {parent && (
            <button onClick={() => setTrail(trail.slice(0, -1))}>
              <ArrowUp />
              {parent.path === current.path
                ? t('shared.previous')
                : t('shared.up')}
            </button>
          )}
          <button onClick={() => refresh(revision + 1)}>
            <RefreshCw />
            {t('shared.refresh')}
          </button>
        </div>
      </div>
      <Listing
        key={JSON.stringify([current, revision])}
        reader={http.shared!}
        location={current}
        empty={t(session.admin ? 'local.empty' : 'local.readerEmpty')}
        change={(position) => setTrail([...trail, position])}
      />
      {invite && <Invite close={() => setInvite(false)} />}
    </>
  )
}
