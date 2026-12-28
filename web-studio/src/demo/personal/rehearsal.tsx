import { useTranslation } from 'react-i18next'
import { useState } from 'react'
import { Dialog } from '../../shared/ui'
import { latest } from './library'
import type { Material } from './library'

export function Rehearsal({
  item,
  close,
}: {
  item: Material
  close: () => void
}) {
  const { t } = useTranslation()
  const [reader, setReader] = useState(false)
  const [shared, setShared] = useState(false)
  const [revision, setRevision] = useState({
    number: item.history.length,
    text: latest(item).text,
  })
  const [draft, setDraft] = useState(revision.text)
  const [ownerAgent = 'support', readerAgent = 'after-sales'] = item.agents
  function publish() {
    setRevision({ number: revision.number + 1, text: draft })
    setReader(true)
  }

  return (
    <Dialog title={t('rehearsal.start')} onClose={close} wide>
      <div className="form-body rehearsal">
        <p>{t('rehearsal.hint')}</p>
        <div className="practice-roles">
          <button aria-pressed={!reader} onClick={() => setReader(false)}>
            {t('rehearsal.owner')}
            <small>{ownerAgent}</small>
          </button>
          <button aria-pressed={reader} onClick={() => setReader(true)}>
            {t('rehearsal.reader')}
            <small>{readerAgent}</small>
          </button>
        </div>
        {reader && !shared ? (
          <div className="note" role="status">
            {t('rehearsal.denied')}
          </div>
        ) : (
          <>
            <strong>
              {item.title} · {t('catalog.version', { number: revision.number })}
            </strong>
            {reader ? (
              <>
                <pre tabIndex={0}>{revision.text}</pre>
                <p>{t('rehearsal.received')}</p>
              </>
            ) : shared ? (
              <>
                <label>
                  {t('rehearsal.draft')}
                  <textarea
                    spellCheck={false}
                    rows={6}
                    value={draft}
                    onChange={(event) => setDraft(event.target.value)}
                  />
                </label>
                <p>{t('rehearsal.edit')}</p>
              </>
            ) : (
              <>
                <pre tabIndex={0}>{revision.text}</pre>
                <p>{t('rehearsal.unshared')}</p>
              </>
            )}
          </>
        )}
      </div>
      {!reader && (
        <footer>
          <button
            className={shared ? '' : 'primary'}
            onClick={() => {
              setShared(!shared)
              setReader(true)
            }}
          >
            {t(shared ? 'rehearsal.revoke' : 'rehearsal.share')}
          </button>
          {shared && (
            <button
              className="primary"
              disabled={!draft.trim() || draft === revision.text}
              onClick={publish}
            >
              {t('rehearsal.publish')}
            </button>
          )}
        </footer>
      )}
    </Dialog>
  )
}
