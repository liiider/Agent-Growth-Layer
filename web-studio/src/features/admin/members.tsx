import i18n from '../../i18n'
import { useTranslation } from 'react-i18next'
import { useState } from 'react'
import type { FormEvent } from 'react'
import { UserPlus } from 'lucide-react'
import type { Workspace } from '../../shared/api'
import { message } from '../../shared/api'
import { useClient } from '../../shared/client'
import { Dialog, ErrorNote, Heading } from '../../shared/ui'

export function Members({
  data,
  edit,
  done,
}: {
  data: Workspace
  edit: (name: string) => void
  done: (notice: string) => void
}) {
  const { t } = useTranslation()
  const client = useClient()
  const [removing, setRemoving] = useState<string>()
  const [adding, setAdding] = useState(false)
  const [name, setName] = useState('')
  const [user, setUser] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  function close() {
    setRemoving(undefined)
    setAdding(false)
    setError('')
  }
  async function save(event: FormEvent) {
    event.preventDefault()
    if (busy) return
    setBusy(true)
    try {
      if (removing) {
        await client.removeMember(removing, data.revision)
        done(i18n.t('members.removed'))
      } else {
        await client.addMember({
          name,
          user,
          revision: data.revision,
        })
        done(i18n.t('members.added'))
      }
    } catch (err) {
      setError(message(err))
    } finally {
      setBusy(false)
    }
  }
  return (
    <>
      <Heading title={t('nav.members')} intro={t('members.intro')}>
        <button className="primary" onClick={() => setAdding(true)}>
          <UserPlus />
          {t('members.add')}
        </button>
      </Heading>
      <section className="panel">
        {Object.entries(data.members).map(([alias, id]) => {
          const access = Object.entries(data.sources).filter(([, source]) =>
            Object.hasOwn(source.readers, alias),
          )
          return (
            <div key={alias} className="line member">
              <div className="entity">
                <span className="avatar">{alias[0].toUpperCase()}</span>
                <div>
                  <strong>{alias}</strong>
                  <small>OpenViking · {id}</small>
                </div>
              </div>
              <div className="tags">
                {access.length ? (
                  access.map(([source]) => (
                    <button
                      key={source}
                      className="chip"
                      onClick={() => edit(source)}
                    >
                      {source}
                    </button>
                  ))
                ) : (
                  <small>{t('members.empty')}</small>
                )}
              </div>
              {id === data.admin_user ? (
                <small>{t('nav.admin')}</small>
              ) : (
                <button
                  aria-label={t('members.removeLabel') + alias}
                  className="danger-text"
                  onClick={() => setRemoving(alias)}
                >
                  {t('members.remove')}
                </button>
              )}
            </div>
          )
        })}
      </section>
      {Object.keys(data.sources).length > 0 && (
        <>
          <h2 className="section-title">{t('members.assign')}</h2>
          <section className="panel">
            {Object.entries(data.sources).map(([source, feed]) => (
              <div className="line" key={source}>
                <div>
                  <strong>{source}</strong>
                  <small>
                    {Object.keys(feed.readers).length} {t('members.count')}
                  </small>
                </div>
                <button onClick={() => edit(source)}>
                  {t('members.manage')}
                </button>
              </div>
            ))}
          </section>
        </>
      )}
      {(adding || removing) && (
        <Dialog
          title={adding ? t('members.add') : t('members.confirm')}
          onClose={close}
        >
          <form onSubmit={save}>
            <div className="form-body">
              {adding ? (
                <>
                  <label>
                    {t('members.id')}
                    <input
                      required
                      value={name}
                      maxLength={128}
                      placeholder={t('members.example')}
                      onChange={(event) => setName(event.target.value)}
                    />
                  </label>
                  <label>
                    {t('members.user')}
                    <input
                      required
                      value={user}
                      maxLength={128}
                      onChange={(event) => setUser(event.target.value)}
                    />
                  </label>
                  <p>
                    {t('members.check')} {data.directory} {t('members.scope')}
                  </p>
                </>
              ) : (
                <p>
                  {t('members.remove')} {removing} {t('members.effect')}
                </p>
              )}
              <ErrorNote text={error} />
            </div>
            <footer>
              <button type="button" onClick={close}>
                {t('common.cancel')}
              </button>
              <button
                type="submit"
                className={adding ? 'primary' : 'danger'}
                disabled={busy}
              >
                {adding ? t('members.confirmAdd') : t('members.confirmRemove')}
              </button>
            </footer>
          </form>
        </Dialog>
      )}
    </>
  )
}
