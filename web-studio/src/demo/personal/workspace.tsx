import i18n from '../../i18n'
import { Language } from '../../i18n/language'
import { useTranslation } from 'react-i18next'
import { useEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import {
  ArrowLeft,
  FolderSync,
  RefreshCw,
  CheckCircle2,
  Download,
  FilePlus2,
  FileText,
  FolderOpen,
  LockKeyhole,
  Files,
} from 'lucide-react'
import { Brand, Dialog, Empty, ErrorNote, SearchBox } from '../../shared/ui'
import { Editor, Reader } from './editor'
import { archive, importFiles, inputMessage, latest } from './library'
import type { Material, Change } from './library'
import type { Folder } from './folder'
import { fileTypes } from '../../shared/documents/formats'
import { DeviceControl } from './device'
import type { PersonalLibrary } from './device'
import './workspace.css'
import { download } from '../../shared/download'

function matches(item: Material, query: string, agent: string) {
  if (agent && !item.agents.includes(agent)) return false
  const term = query.toLowerCase().trim()
  return (
    !term ||
    [item.title, ...item.agents, latest(item).text].some((value) =>
      value.toLowerCase().includes(term),
    )
  )
}

function snippet(item: Material, query: string) {
  const text = latest(item).text
  const index = text.toLowerCase().indexOf(query.toLowerCase().trim())
  const start = Math.max(0, index - 10)
  return (start ? '…' : '') + text.slice(start, start + 80)
}

export function PersonalWorkspace({
  library,
  folder,
  extras,
}: {
  library: PersonalLibrary
  folder: Folder
  extras: ReactNode
}) {
  const { t } = useTranslation()
  const { records: copies, change: onChange } = library
  const picker = useRef<HTMLInputElement>(null)
  const [selected, setSelected] = useState('')
  const [query, setQuery] = useState('')
  const [agent, setAgent] = useState('')
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  const reading = useRef<AbortController | null>(null)
  const [progress, setProgress] = useState('')
  const busy = !!progress
  useEffect(() => () => reading.current?.abort(), [])
  const [editor, setEditor] = useState<'add' | 'edit' | 'remove'>()
  const [dragging, setDragging] = useState(false)
  const { session } = folder
  const records = session
    ? session.error || !session.checked
      ? []
      : session.records
    : copies
  const empty = !records.length
  const agents = [...new Set(records.flatMap((item) => item.agents))]
  const visible = records.filter((item) => matches(item, query, agent))
  const current = visible.find((item) => item.title === selected) ?? visible[0]

  function accept(change: Change) {
    setError('')
    setMessage(change.message)
    setSelected(change.selected)
    setQuery('')
    setAgent('')
    setEditor(undefined)
    if (change.records !== records) {
      if (session) folder.change(change.records, false)
      else onChange(change.records, !!change.restored)
    }
  }

  async function load(files: File[]) {
    if (!files.length || busy || session) return
    const controller = new AbortController()
    reading.current = controller
    setProgress(t('personal.busy'))
    setError('')
    setMessage('')
    try {
      const result = await importFiles(
        records,
        files,
        controller.signal,
        (title, number) => {
          setProgress(
            t('personal.progress', { title, number, total: files.length }),
          )
        },
      )
      if (!controller.signal.aborted) accept(result)
    } catch (err) {
      if (!controller.signal.aborted) setError(inputMessage(err))
    } finally {
      reading.current = null
      setProgress('')
    }
  }

  function associate(names: string[]) {
    const next = records.map((item) =>
      item === current
        ? {
            ...item,
            agents: names,
            prepared: item.prepared?.filter((name) => names.includes(name)),
          }
        : item,
    )
    archive(next)
    accept({
      records: next,
      selected: current.title,
      message: i18n.t('personal.linked'),
    })
  }

  function prepare(items: Material[], name: string) {
    const next = records.map((item) => {
      if (!items.includes(item) || item.prepared?.includes(name)) return item
      return { ...item, prepared: [...(item.prepared ?? []), name] }
    })
    if (!next.some((item, index) => item !== records[index])) return
    try {
      archive(next)
    } catch {
      setError(t('handoff.untracked'))
      return
    }
    if (session) folder.change(next, false)
    else onChange(next, false)
  }

  function removeCopy() {
    if (!current || session) return
    const remaining = records.filter((item) => item !== current)
    setEditor(undefined)
    setQuery('')
    setAgent('')
    setSelected(remaining[0]?.title ?? '')
    setError('')
    setMessage(t('personal.gone', { title: current.title }))
    onChange(remaining, !remaining.length)
  }

  async function connect() {
    setError('')
    setMessage('')
    try {
      await folder.connect()
    } catch {
      setError(i18n.t('personal.noAccess'))
    }
  }

  function stop() {
    if (!session) return
    folder.stop()
    onChange(records, !session.dirty || !records.length)
    setAgent('')
    setQuery('')
    setError('')
    setMessage(records.length ? i18n.t('personal.stopped') : '')
  }

  function exportLatest() {
    const parts = visible.map(
      (item) =>
        item.title +
        i18n.t('personal.exportVersion', { number: item.history.length }) +
        '\n' +
        latest(item).text,
    )
    download(
      'agl-context.txt',
      new Blob([parts.join('\n\n---\n\n')], {
        type: 'text/plain;charset=utf-8',
      }),
    )
    setError('')
    setMessage(i18n.t('personal.exported'))
  }

  function save() {
    const file = new Blob([archive(records)], { type: 'application/json' })
    download(
      'workspace-' + new Date().toISOString().slice(0, 10) + '.agl.json',
      file,
    )
    if (session) folder.change(records, true)
    else library.saved()
    setError('')
    setMessage(i18n.t('personal.saved'))
  }

  const choose = () => picker.current?.click()
  const button = (
    <button className="primary" onClick={choose}>
      <FolderOpen />
      {empty ? t('personal.pick') : t('personal.more')}
    </button>
  )
  return (
    <div
      className={dragging ? 'personal dragging' : 'personal'}
      onDragOver={(event) => {
        event.preventDefault()
        if (!session && event.dataTransfer.types.includes('Files'))
          setDragging(true)
      }}
      onDragLeave={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget as Node | null))
          setDragging(false)
      }}
      onDrop={(event) => {
        event.preventDefault()
        setDragging(false)
        if (!event.currentTarget.querySelector('dialog[open]'))
          void load(Array.from(event.dataTransfer.files))
      }}
    >
      <div className="local-nav">
        <Brand />
        <Language />
        <a href="#catalog">
          <ArrowLeft size={15} />
          {t('feedback.demo')}
        </a>
      </div>
      <main>
        <div className="local-intro">
          <div>
            <h1>{t('feedback.personal')}</h1>
            <p>
              {session
                ? t('personal.watch')
                : empty
                  ? t('personal.intro')
                  : t('personal.hint')}
            </p>
          </div>
          {!empty && (
            <div className="local-actions">
              <button onClick={save} disabled={busy}>
                <Download />
                {t('personal.save')}
              </button>
              {!session && (
                <>
                  <button onClick={() => setEditor('add')} disabled={busy}>
                    <FilePlus2 />
                    {t('personal.paste')}
                  </button>
                  {button}
                </>
              )}
            </div>
          )}
        </div>
        <input
          type="file"
          hidden
          multiple
          ref={picker}
          aria-label={t('personal.picker')}
          accept={fileTypes}
          disabled={busy}
          onChange={(event) => {
            void load(Array.from(event.target.files ?? []))
            event.target.value = ''
          }}
        />
        {session && (
          <section className="folder-status">
            <div>
              <strong>
                <FolderSync size={16} /> {session.directory.name}
              </strong>
              <small>
                {session.error
                  ? t('personal.paused')
                  : !session.checked
                    ? t('personal.reading')
                    : t('personal.status') +
                      new Date(session.checked).toLocaleTimeString()}
              </small>
              {session.checked > 0 && !session.error && session.note && (
                <small>{session.note}</small>
              )}
            </div>
            <div className="local-actions">
              <button
                onClick={folder.refresh}
                disabled={!session.error && !session.checked}
              >
                <RefreshCw />
                {t('personal.sync')}
              </button>
              <button
                onClick={stop}
                disabled={!session.error && !session.checked}
              >
                {records.length ? t('personal.keep') : t('personal.stop')}
              </button>
            </div>
          </section>
        )}
        {library.issue && <ErrorNote text={t(library.issue)} />}
        <ErrorNote text={session?.error || error} />
        {busy ? (
          <div role="status" className="local-status">
            <span>{progress}</span>
            <button onClick={() => reading.current?.abort()}>
              {t('common.cancel')}
            </button>
          </div>
        ) : (
          message && (
            <div role="status" className="local-status">
              <CheckCircle2 size={16} />
              {message}
            </div>
          )
        )}
        {(!session || !empty) && (
          <div
            inert={busy}
            className={'panel ' + (empty ? 'local-start' : 'local-library')}
          >
            {empty ? (
              <>
                <section className="drop-target">
                  <Files size={44} strokeWidth={1.5} />
                  <h2>{t('personal.drop')}</h2>
                  <p>
                    {t('personal.supports')}
                    <br />
                    {t('personal.textOnly')}
                    <br />
                    {t('personal.limits')}
                  </p>
                  <div className="local-actions">
                    {button}
                    {folder.supported && (
                      <button onClick={connect}>
                        <FolderSync />
                        {t('personal.connect')}
                      </button>
                    )}
                  </div>
                  <small>{t('personal.reopen')}</small>
                  {folder.supported && (
                    <small className="folder-hint">
                      {t('personal.directory')}
                    </small>
                  )}
                </section>
                <section>
                  <h2>{t('personal.pasteTitle')}</h2>
                  <Editor records={records} save={accept} />
                </section>
              </>
            ) : (
              <>
                <section className="local-list" aria-label={t('personal.list')}>
                  <SearchBox
                    value={query}
                    onChange={setQuery}
                    placeholder={t('personal.search')}
                  />
                  <select
                    aria-label={t('personal.filter')}
                    value={agent}
                    onChange={(event) => setAgent(event.target.value)}
                  >
                    <option value="">{t('catalog.allAgents')}</option>
                    {agents.map((name) => (
                      <option key={name}>{name}</option>
                    ))}
                  </select>
                  <small>
                    {visible.length} / {records.length} {t('personal.total')}
                  </small>
                  <div className="local-results">
                    {visible.map((item) => (
                      <button
                        key={item.title}
                        aria-pressed={current === item}
                        onClick={() => setSelected(item.title)}
                      >
                        <strong>
                          <FileText size={16} />
                          <span>{item.title}</span>
                        </strong>
                        <small>{snippet(item, query)}</small>
                        <span>
                          {t('catalog.version', {
                            number: item.history.length,
                          })}
                          {item.agents.length > 0 &&
                            ' · ' + item.agents.join(' · ')}
                        </span>
                      </button>
                    ))}
                  </div>
                  {!!visible.length && (
                    <button className="export-text" onClick={exportLatest}>
                      <Download />
                      {t('personal.export', { number: visible.length })}
                    </button>
                  )}
                </section>
                {current ? (
                  <Reader
                    key={current.title + ':' + current.history.length}
                    item={current}
                    query={query}
                    edit={session ? undefined : () => setEditor('edit')}
                    remove={session ? undefined : () => setEditor('remove')}
                    associate={associate}
                    visible={visible}
                    agent={agent}
                    prepare={prepare}
                  />
                ) : (
                  <Empty>
                    {t('personal.noResults')}
                    <button
                      onClick={() => {
                        setQuery('')
                        setAgent('')
                      }}
                    >
                      {t('personal.clear')}
                    </button>
                  </Empty>
                )}
              </>
            )}
          </div>
        )}
        <div className="privacy-note" inert={busy}>
          <LockKeyhole size={16} />
          <span>
            {t(
              library.remembered && !library.issue
                ? 'device.stored'
                : 'personal.privacy',
            )}
          </span>
          {!session && (!empty || library.remembered) && (
            <DeviceControl library={library} />
          )}
        </div>
        {extras}
      </main>
      {editor === 'remove' && current && (
        <Dialog
          title={t('personal.remove')}
          onClose={() => setEditor(undefined)}
        >
          <div className="form-body">
            <p>{t('personal.effect', { title: current.title })}</p>
          </div>
          <footer>
            <button onClick={() => setEditor(undefined)}>
              {t('common.cancel')}
            </button>
            <button className="danger" onClick={removeCopy}>
              {t('personal.confirm')}
            </button>
          </footer>
        </Dialog>
      )}
      {(editor === 'edit' || editor === 'add') && (
        <Dialog
          title={editor === 'edit' ? t('personal.revise') : t('personal.paste')}
          onClose={() => setEditor(undefined)}
          wide
        >
          <div className="form-body">
            <Editor
              records={records}
              item={editor === 'edit' ? current : undefined}
              save={accept}
            />
          </div>
        </Dialog>
      )}
    </div>
  )
}
