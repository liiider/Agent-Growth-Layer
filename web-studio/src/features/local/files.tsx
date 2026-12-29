import { CheckCircle2, Network, UserPlus, Users } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { http } from '../../app/http'
import type { Session } from '../../shared/api'
import { Heading } from '../../shared/ui'
import { SharedFolder } from '../catalog/shared-folder'
import { Connect } from './connect'
import { Share } from './share'
import { Invite } from './invite'
import { Readers } from './readers'
import { Review } from './review'
import type { Draft, Receipt } from './review'
import { Document } from './document'
import { currentTarget } from './links'
import type { FileTarget } from './links'

type Invitation = { user: string; target?: FileTarget }

export function Files({ session }: { session: Session }) {
  const { t } = useTranslation()
  const [revision, refresh] = useState(0)
  const [published, setPublished] = useState<Receipt>()
  const [invite, setInvite] = useState<Invitation>()
  const [target, setTarget] = useState<FileTarget | undefined>(currentTarget)
  const [managing, setManaging] = useState(false)
  const [connecting, setConnecting] = useState(false)
  const [draft, setDraft] = useState<Draft>()

  useEffect(() => {
    const navigate = () => setTarget(currentTarget())
    window.addEventListener('hashchange', navigate)
    return () => window.removeEventListener('hashchange', navigate)
  }, [])

  function closeDocument() {
    setTarget(undefined)
    if (location.hash)
      history.replaceState(null, '', location.pathname + location.search)
  }

  function onPublished(receipt: Receipt) {
    setDraft(undefined)
    setPublished(receipt)
    refresh((value) => value + 1)
  }

  return (
    <>
      <Heading
        title={t('local.title')}
        intro={session.admin ? t('local.intro') : t('local.readerIntro')}
      >
        {session.admin && (
          <div className="inline local-owner-actions">
            {!session.sources && (
              <button onClick={() => setConnecting(true)}>
                <Network />
                {t('local.connect')}
              </button>
            )}
            <button onClick={() => setManaging(true)}>
              <Users />
              {t('local.manage')}
            </button>
            <button onClick={() => setInvite({ user: '' })}>
              <UserPlus />
              {t('local.invite')}
            </button>
          </div>
        )}
      </Heading>
      {session.admin &&
        (draft ? (
          <Review
            initial={draft}
            cancel={() => setDraft(undefined)}
            onPublished={onPublished}
          />
        ) : (
          <Share prepareDraft={setDraft} />
        ))}
      {published && !draft && (
        <div className="local-receipt" role="status">
          <CheckCircle2 size={19} />
          <span>
            {t(
              published.status === 'created'
                ? 'local.published'
                : published.status === 'updated'
                  ? 'local.updated'
                  : 'local.unchanged',
              { name: published.path },
            )}
          </span>
          <button
            className="text-action"
            onClick={() =>
              setInvite({
                user: '',
                target: {
                  name: published.path,
                  version: published.sha256.slice(0, 12),
                },
              })
            }
          >
            {t('local.shareNext')}
          </button>
        </div>
      )}
      <SharedFolder
        key={revision}
        title={t('local.files')}
        reader={http.shared!}
        empty={t(session.admin ? 'local.empty' : 'local.readerEmpty')}
        open={(name) => setTarget({ name })}
      />
      {target && (
        <Document
          key={JSON.stringify(target)}
          target={target}
          owner={session.admin}
          close={closeDocument}
          edit={session.admin && !draft ? setDraft : undefined}
          invite={(file) => setInvite({ user: '', target: file })}
        />
      )}
      {connecting && <Connect close={() => setConnecting(false)} />}
      {managing && (
        <Readers
          close={() => setManaging(false)}
          invite={(name) => {
            setManaging(false)
            setInvite({ user: name })
          }}
        />
      )}
      {invite !== undefined && (
        <Invite
          initial={invite.user}
          target={invite.target}
          close={() => setInvite(undefined)}
        />
      )}
    </>
  )
}
