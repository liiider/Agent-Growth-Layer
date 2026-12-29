import { Files, ClipboardPen, Plus } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { documentTypes } from '../../shared/documents/formats'
import { inputMessage, readDocument } from '../../shared/documents/reader'
import { ErrorNote } from '../../shared/ui'
import type { Draft } from './review'
import { textName } from './review'

export function Share({
  prepareDraft,
}: {
  prepareDraft: (draft: Draft) => void
}) {
  const { t } = useTranslation()
  const input = useRef<HTMLInputElement>(null)
  const active = useRef<AbortController | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [dragging, setDragging] = useState(false)

  useEffect(() => () => active.current?.abort(), [])

  async function prepare(files?: FileList) {
    if (busy) return
    if (files && files.length !== 1) {
      setError(t('local.single'))
      return
    }
    const controller = new AbortController()
    active.current = controller
    setBusy(true)
    setError('')
    try {
      const file = files?.[0]
      const content = file ? await readDocument(file, controller.signal) : ''
      if (file && (!content.trim() || content.includes('\0'))) {
        setError(t('documents.invalidText'))
        return
      }
      prepareDraft({ name: textName(file?.name ?? ''), content })
    } catch (err) {
      if (!controller.signal.aborted) setError(inputMessage(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <section
      className={'local-drop panel' + (dragging ? ' active' : '')}
      onDragOver={(event) => {
        event.preventDefault()
        setDragging(true)
      }}
      onDragLeave={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget as Node | null))
          setDragging(false)
      }}
      onDrop={(event) => {
        event.preventDefault()
        setDragging(false)
        void prepare(event.dataTransfer.files)
      }}
    >
      <div className="local-drop-icon">
        <Files size={27} />
      </div>
      <div className="local-drop-text">
        <h2>{t('local.add')}</h2>
        <p>{t('local.formats')}</p>
        <small>{t('local.previewHelp')}</small>
      </div>
      <input
        hidden
        type="file"
        accept={documentTypes}
        ref={input}
        onChange={(event) => {
          if (event.target.files?.length) void prepare(event.target.files)
          event.target.value = ''
        }}
      />
      <div className="local-actions">
        <button
          className="primary"
          disabled={busy}
          onClick={() => input.current?.click()}
        >
          <Plus />
          {busy ? t('common.loading') : t('local.choose')}
        </button>
        <button disabled={busy} onClick={() => void prepare()}>
          <ClipboardPen />
          {t('local.paste')}
        </button>
      </div>
      <ErrorNote text={error} />
    </section>
  )
}
