import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { UserPlus } from 'lucide-react'
import { request } from '../../app/http'
import { message } from '../../shared/api'
import { Dialog, ErrorNote, Loading } from '../../shared/ui'
import { useAudience } from './audience'

type Removal = { kind: 'revoke' | 'cancel'; user: string } | { kind: 'site' }

export function Readers({
  close,
  invite,
}: {
  close: () => void
  invite: (user: string) => void
}) {
  const { t } = useTranslation()
  const { audience, reload, failure } = useAudience()
  const [removal, setRemoval] = useState<Removal>()
  const [notice, setNotice] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function confirm(action: Removal) {
    if (busy || !audience) return
    setBusy(true)
    setError('')
    setNotice('')
    try {
      if (action.kind === 'site') {
        await request('local/site', 'PUT', {
          site: '',
          previous: audience.site,
        })
        setNotice(t('local.siteOff'))
      } else if (action.kind === 'cancel') {
        await request('local/cancel', 'POST', { user: action.user })
        setNotice(t('local.cancelled', { name: action.user }))
      } else {
        await request('local/revoke', 'POST', {
          user: action.user,
          revision: audience.revision,
        })
        setNotice(t('local.revoked', { name: action.user }))
      }
      setRemoval(undefined)
      await reload()
    } catch (err) {
      setError(message(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Dialog title={t('local.manage')} onClose={close}>
      <div className="form-body local-readers">
        <ErrorNote text={error || failure} />
        {notice && !removal && <p role="status">{notice}</p>}
        {!audience ? (
          !failure && <Loading />
        ) : removal ? (
          <>
            <strong>
              {removal.kind === 'site' ? audience.site : removal.user}
            </strong>
            <p>
              {t(
                removal.kind === 'site'
                  ? 'local.stopSiteHelp'
                  : removal.kind === 'revoke'
                    ? 'local.revokeHelp'
                    : 'local.cancelHelp',
              )}
            </p>
            <div className="local-actions">
              <button disabled={busy} onClick={() => setRemoval(undefined)}>
                {t('local.backToList')}
              </button>
              <button
                className="danger"
                disabled={busy}
                onClick={() => void confirm(removal)}
              >
                {busy ? t('common.loading') : t('local.confirmRemoval')}
              </button>
            </div>
          </>
        ) : (
          <>
            <p>{t('local.readAccess')}</p>
            <section>
              <h3>{t('local.active', { count: audience.readers.length })}</h3>
              {!audience.readers.length && (
                <small>{t('local.noReaders')}</small>
              )}
              {audience.readers.map((user) => (
                <div className="local-row" key={user}>
                  <strong>{user}</strong>
                  <button onClick={() => invite(user)}>
                    {t('local.reinvite')}
                  </button>
                  <button
                    className="danger-text"
                    onClick={() => setRemoval({ kind: 'revoke', user })}
                  >
                    {t('local.revoke')}
                  </button>
                </div>
              ))}
            </section>
            {audience.pending.length > 0 && (
              <section>
                <h3>
                  {t('local.pending', { count: audience.pending.length })}
                </h3>
                {audience.pending.map((user) => (
                  <div className="local-row" key={user}>
                    <strong>{user}</strong>
                    <button
                      onClick={() => setRemoval({ kind: 'cancel', user })}
                    >
                      {t('local.cancelInvite')}
                    </button>
                  </div>
                ))}
              </section>
            )}
            {audience.site && (
              <section>
                <h3>{t('local.address')}</h3>
                <div className="local-row">
                  <strong>{audience.site}</strong>
                  <button onClick={() => setRemoval({ kind: 'site' })}>
                    {t('local.stopSite')}
                  </button>
                </div>
              </section>
            )}
            <button className="primary" onClick={() => invite('')}>
              <UserPlus />
              {t('local.invite')}
            </button>
          </>
        )}
      </div>
    </Dialog>
  )
}
