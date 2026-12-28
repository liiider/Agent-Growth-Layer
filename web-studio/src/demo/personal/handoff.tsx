import { useLayoutEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Copy, Download } from 'lucide-react'
import { Dialog, ErrorNote } from '../../shared/ui'
import { download } from '../download'
import type { Material } from './library'
import { handoffText } from './packet'

export function Handoff({
  item,
  visible,
  recipient,
  prepare,
  close,
}: {
  item: Material
  visible: Material[]
  recipient: string
  prepare: (records: Material[], agent: string) => void
  close: () => void
}) {
  const { t } = useTranslation()
  const [agent, setAgent] = useState(recipient || item.agents[0] || '')
  const [includeOthers, setIncludeOthers] = useState(false)
  const [changesOnly, setChangesOnly] = useState(false)
  const [task, setTask] = useState('')
  const [notice, setNotice] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  // A folder refresh can replace the selection while the browser requests clipboard permission.
  const onPrepare = useRef<typeof prepare | null>(null)
  useLayoutEffect(() => {
    onPrepare.current = prepare
    return () => {
      onPrepare.current = null
    }
  }, [prepare])
  const linked = visible.filter((record) => record.agents.includes(agent))
  const selection = includeOthers ? linked : [item]
  const records = changesOnly
    ? selection.filter((record) => !record.prepared?.includes(agent))
    : selection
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
      if (agent) onPrepare.current?.(records, agent)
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
        {agent && (
          <label>
            {t('handoff.recipient')}
            <select
              value={agent}
              onChange={(event) => {
                setAgent(event.target.value)
                setIncludeOthers(false)
              }}
            >
              {item.agents.map((name) => (
                <option key={name}>{name}</option>
              ))}
            </select>
          </label>
        )}
        {agent && (
          <div className="handoff-scope">
            {linked.length > 1 && (
              <label className="scope-option">
                <input
                  type="checkbox"
                  checked={includeOthers}
                  onChange={(event) => setIncludeOthers(event.target.checked)}
                />
                {t('handoff.more', { number: linked.length - 1 })}
              </label>
            )}
            <label className="scope-option">
              <input
                type="checkbox"
                checked={changesOnly}
                onChange={(event) => setChangesOnly(event.target.checked)}
              />
              {t('handoff.changes')}
            </label>
            <small>{t('handoff.tracking')}</small>
          </div>
        )}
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
                    {record.title} ·{' '}
                    {t('catalog.version', { number: record.history.length })}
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
