import { Clipboard, Link2, Pencil, UserPlus } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { http } from '../../app/http'
import { HandoffDialog } from '../../shared/handoff'
import type { Reference } from '../../shared/packet'
import { FileDialog } from '../catalog/shared-folder'
import { fileLink } from './links'
import type { FileTarget } from './links'
import type { Draft } from './review'

export function Document({
  target,
  owner,
  edit,
  invite,
  close,
}: {
  target: FileTarget
  owner: boolean
  edit?: (draft: Draft) => void
  invite: (target: FileTarget) => void
  close: () => void
}) {
  const { t } = useTranslation()
  const [handoff, setHandoff] = useState<Reference>()
  const [notice, setNotice] = useState('')
  const [manual, setManual] = useState('')

  async function copy(link: string) {
    try {
      await navigator.clipboard.writeText(link)
      setNotice(t('local.linkCopied'))
      setManual('')
    } catch {
      setManual(link)
      setNotice(t('local.manual'))
    }
  }

  if (handoff) return <HandoffDialog records={[handoff]} close={close} />

  return (
    <FileDialog path={target.name} reader={http.shared!} close={close}>
      {({ uri, content, sha256, reader_site }) => {
        if (!sha256 || content === null) return null
        const name = target.name
        const version = sha256.slice(0, 12)
        const current = { name, version }
        const link = fileLink(current, reader_site)
        const changed = target.version && target.version !== version
        return (
          <section className="document-tools">
            <div className="document-version">
              <code>{t('local.revision', { version })}</code>
              {changed && <span role="status">{t('local.newer')}</span>}
            </div>
            <div className="inline">
              <button onClick={() => void copy(link)}>
                <Link2 />
                {t('local.copyFile')}
              </button>
              {owner && (
                <button
                  onClick={() => {
                    close()
                    invite(current)
                  }}
                >
                  <UserPlus />
                  {t('local.invite')}
                </button>
              )}
              {edit && (
                <button
                  onClick={() => {
                    close()
                    edit({ name, content, previous: { name, content, sha256 } })
                  }}
                >
                  <Pencil />
                  {t('local.edit')}
                </button>
              )}
              <button
                className="primary"
                onClick={() =>
                  setHandoff({
                    title: name,
                    source: uri,
                    version: 'SHA-256 · ' + version,
                    content,
                  })
                }
              >
                <Clipboard />
                {t('handoff.start')}
              </button>
            </div>
            <small>
              {t('local.linkScope', { site: new URL(link).origin })}
            </small>
            {notice && <p role="status">{notice}</p>}
            {manual && (
              <input
                aria-label={t('local.copyFile')}
                readOnly
                value={manual}
                onFocus={(event) => event.target.select()}
              />
            )}
          </section>
        )
      }}
    </FileDialog>
  )
}
