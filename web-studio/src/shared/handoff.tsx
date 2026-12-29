import { useLayoutEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Copy, Download } from 'lucide-react'
import { Dialog, ErrorNote } from './ui'
import { download } from './download'
import { handoffText } from './packet'
import type { Reference } from './packet'
import './handoff.css'

export function HandoffDialog({
  records,
  agent = '',
  prepare,
  close,
  children,
}: {
  records: Reference[]
  agent?: string
  prepare?: () => void
  close: () => void
  children?: ReactNode
}) {
  const { t } = useTranslation()
  const [task, setTask] = useState('')
  const [notice, setNotice] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  // A folder refresh can replace the selection while the browser requests clipboard permission.
  const onPrepare = useRef<(() => void) | undefined>(undefined)
  useLayoutEffect(() => {
    onPrepare.current = prepare
    return () => {
      onPrepare.current = undefined
    }
  }, [prepare])
  const packet = handoffText(records, agent, task)

  async function deliver(copy: boolean) {
    setError('')
    setNotice('')
    setBusy(true)
    try {
      if (copy) await navigator.clipboard.writeText(packet)
      else
        download(
          'agl-handoff.md',
          new Blob([packet], { type: 'text/markdown;charset=utf-8' }),
        )
      setNotice(t(copy ? 'handoff.copied' : 'handoff.downloaded'))
      onPrepare.current?.()
    } catch {
      setError(t('handoff.failed'))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Dialog title={t('handoff.start')} onClose={close} wide>
      <div
        className="form-body handoff"
        onChange={() => {
          setNotice('')
          setError('')
        }}
      >
        <p>{t('handoff.hint')}</p>
        {children}
        <label>
          {t('handoff.task')}
          <textarea
            rows={2}
            maxLength={2000}
            spellCheck={false}
            value={task}
            placeholder={t('handoff.placeholder')}
            onChange={(event) => setTask(event.target.value)}
          />
        </label>
        <div>
          <strong>{t('handoff.preview', { number: records.length })}</strong>
          {records.length ? (
            <>
              <ul className="handoff-titles">
                {records.map((record) => (
                  <li key={record.title}>
                    {record.title} · {record.version}
                  </li>
                ))}
              </ul>
              <pre tabIndex={0}>{packet}</pre>
            </>
          ) : (
            <p>{t('handoff.none')}</p>
          )}
        </div>
        <ErrorNote text={error} />
      </div>
      <footer>
        {notice && <small role="status">{notice}</small>}
        <button
          disabled={busy || !records.length}
          onClick={() => void deliver(false)}
        >
          <Download />
          {t('handoff.download')}
        </button>
        <button
          className="primary"
          disabled={busy || !records.length}
          onClick={() => void deliver(true)}
        >
          <Copy />
          {t('handoff.copy')}
        </button>
      </footer>
    </Dialog>
  )
}
