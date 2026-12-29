import { FileText, Upload } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import type { FormEvent } from 'react'
import { request } from '../../app/http'
import { ApiError, message } from '../../shared/api'
import type { SharedFile } from '../../shared/client'
import { maxSize } from '../../shared/documents/formats'
import { ErrorNote, Loading } from '../../shared/ui'
import { useAudience } from './audience'

type Version = { name: string; content: string; sha256: string }
export type Draft = {
  name: string
  content: string
  previous?: Version
  origin?: { title: string; version: number }
}
export type Receipt = {
  path: string
  sha256: string
  status: 'created' | 'updated' | 'unchanged'
}

export function textName(name: string) {
  const plain = name
    .trim()
    .replace(/[^\p{L}\p{N}_ ()+.,@-]/gu, '_')
    .replace(/^[. ]+|[. ]+$/g, '')
  if (!plain || /\.(txt|md|markdown|csv)$/i.test(plain)) return plain
  return plain + '.txt'
}

export function Review({
  initial,
  cancel,
  onPublished,
}: {
  initial: Draft
  cancel: () => void
  onPublished: (receipt: Receipt) => void
}) {
  const { t } = useTranslation()
  const { audience, reload, failure } = useAudience()
  const [draft, setDraft] = useState(initial)
  const [notice, setNotice] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const editor = useRef<HTMLTextAreaElement>(null)
  const name = textName(draft.name)
  const previous = name === draft.previous?.name ? draft.previous : undefined

  useEffect(() => {
    editor.current?.focus()
  }, [])

  async function conflict(fileName: string) {
    const latest = await reload()
    if (latest.revision !== audience?.revision) {
      setNotice(t('local.changed'))
      return
    }
    const file = await request<SharedFile>('shared/open', 'POST', {
      path: fileName,
    })
    if (!file.sha256 || file.content === null) throw new ApiError('not_visible')
    const current = {
      name: fileName,
      content: file.content,
      sha256: file.sha256,
    }
    setDraft({ ...draft, previous: current })
    setNotice(t(previous ? 'local.stale' : 'local.exists'))
  }

  async function publish(event: FormEvent) {
    event.preventDefault()
    if (!audience || busy) return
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
    setNotice('')
    try {
      const saved = await request<Receipt>('local/publish', 'POST', {
        name,
        content,
        revision: audience.revision,
        expected_sha256: previous?.sha256,
      })
      onPublished(saved)
    } catch (err) {
      if (err instanceof ApiError && err.code === 'conflict') {
        try {
          await conflict(name)
        } catch (refreshError) {
          setError(message(refreshError))
        }
      } else setError(message(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <form className="panel local-draft" onSubmit={publish}>
      <h2>
        <FileText size={19} />
        {t(previous ? 'local.reviewUpdate' : 'local.preview')}
      </h2>
      {draft.origin && (
        <p className="local-target">{t('local.savedVersion', draft.origin)}</p>
      )}
      <label>
        {t('local.name')}
        <input
          required
          disabled={busy}
          value={draft.name}
          placeholder={t('local.example')}
          onChange={(event) => {
            setDraft({ ...draft, name: event.target.value })
            setNotice('')
          }}
        />
      </label>
      {name && name !== draft.name && (
        <small>{t('local.saveAs', { name })}</small>
      )}
      {previous && (
        <details className="local-previous" open={!!notice}>
          <summary>{t('local.before')}</summary>
          <pre tabIndex={0}>{previous.content}</pre>
        </details>
      )}
      <label>
        {t('local.body')}
        <textarea
          ref={editor}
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
      {audience ? (
        <div className="local-audience">
          <strong>{t('local.audience')}</strong>
          <p>
            {audience.readers.length
              ? t('local.readers', { names: audience.readers.join(', ') })
              : t('local.onlyMe')}
          </p>
          <small>{t('local.future')}</small>
        </div>
      ) : (
        !failure && <Loading />
      )}
      {notice && (
        <p className="local-notice" role="status">
          {notice}
        </p>
      )}
      <ErrorNote text={error || failure} />
      <div className="local-actions">
        <button type="button" disabled={busy} onClick={cancel}>
          {t('local.cancel')}
        </button>
        <button
          type="submit"
          className="primary"
          disabled={
            busy || !audience || !draft.name.trim() || !draft.content.trim()
          }
        >
          <Upload />
          {busy
            ? t('common.loading')
            : t(previous ? 'local.update' : 'local.publish')}
        </button>
      </div>
    </form>
  )
}
