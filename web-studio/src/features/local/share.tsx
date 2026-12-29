import { FileText, Files, Upload, ClipboardPen, Plus } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import type { FormEvent } from 'react'
import { request } from '../../app/http'
import { ApiError, message } from '../../shared/api'
import { documentTypes, maxSize } from '../../shared/documents/formats'
import { inputMessage, readDocument } from '../../shared/documents/reader'
import { ErrorNote } from '../../shared/ui'
import type { Audience } from './files'

type Draft = { name: string; content: string; audience: Audience }

function textName(name: string) {
  const plain = name
    .trim()
    .replace(/[^\p{L}\p{N}_ ()+.,@-]/gu, '_')
    .replace(/^[. ]+|[. ]+$/g, '')
  if (!plain || /\.(txt|md|markdown|csv)$/i.test(plain)) return plain
  return plain + '.txt'
}

export function Share({
  onPublished,
}: {
  onPublished: (name: string) => void
}) {
  const { t } = useTranslation()
  const input = useRef<HTMLInputElement>(null)
  const active = useRef<AbortController | null>(null)
  const [draft, setDraft] = useState<Draft>()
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
      const audience = await request<Audience>(
        'local/readers',
        'GET',
        undefined,
        controller.signal,
      )
      setDraft({ name: textName(file?.name ?? ''), content, audience })
    } catch (err) {
      if (!controller.signal.aborted)
        setError(err instanceof ApiError ? message(err) : inputMessage(err))
    } finally {
      setBusy(false)
    }
  }

  async function publish(event: FormEvent) {
    event.preventDefault()
    if (!draft || busy) return
    const name = textName(draft.name)
    const content = draft.content
    if (!name || new TextEncoder().encode(name).length > 255) {
      setError(t('local.invalidName'))
      return
    }
    if (new TextEncoder().encode(content).length > maxSize) {
      setError(t('documents.tooLarge'))
      return
    }
    setBusy(true)
    setError('')
    try {
      const saved = await request<{ path: string }>('local/publish', 'POST', {
        name,
        content,
        revision: draft.audience.revision,
      })
      setDraft(undefined)
      onPublished(saved.path)
    } catch (err) {
      if (err instanceof ApiError && err.code === 'conflict') {
        try {
          const audience = await request<Audience>('local/readers')
          setDraft({ ...draft, audience })
          setError(
            t(
              audience.revision === draft.audience.revision
                ? 'local.exists'
                : 'local.changed',
            ),
          )
        } catch (refreshError) {
          setError(message(refreshError))
        }
      } else setError(message(err))
    } finally {
      setBusy(false)
    }
  }

  if (draft)
    return (
      <form className="panel local-draft" onSubmit={publish}>
        <h2>
          <FileText size={19} />
          {t('local.preview')}
        </h2>
        <label>
          {t('local.name')}
          <input
            required
            disabled={busy}
            value={draft.name}
            placeholder={t('local.example')}
            onChange={(event) =>
              setDraft({ ...draft, name: event.target.value })
            }
          />
        </label>
        <label>
          {t('local.body')}
          <textarea
            required
            disabled={busy}
            value={draft.content}
            rows={8}
            placeholder={t('local.pasteHere')}
            onChange={(event) =>
              setDraft({ ...draft, content: event.target.value })
            }
          />
        </label>
        <div className="local-audience">
          <strong>{t('local.audience')}</strong>
          <p>
            {draft.audience.readers.length
              ? t('local.readers', { names: draft.audience.readers.join(', ') })
              : t('local.onlyMe')}
          </p>
          <small>{t('local.future')}</small>
        </div>
        <ErrorNote text={error} />
        <div className="local-actions">
          <button
            type="button"
            disabled={busy}
            onClick={() => {
              setDraft(undefined)
              setError('')
            }}
          >
            {t('local.cancel')}
          </button>
          <button
            type="submit"
            className="primary"
            disabled={busy || !draft.name.trim() || !draft.content.trim()}
          >
            <Upload />
            {busy ? t('common.loading') : t('local.publish')}
          </button>
        </div>
      </form>
    )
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
