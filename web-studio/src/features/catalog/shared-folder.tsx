import { useTranslation } from 'react-i18next'
import { useEffect, useState } from 'react'
import {
  ArrowUp,
  ChevronRight,
  FileText,
  Folder,
  RefreshCw,
} from 'lucide-react'
import type { SharedFile, SharedPage, SharedReader } from '../../shared/client'
import { message } from '../../shared/api'
import {
  Dialog,
  Empty,
  ErrorNote,
  Heading,
  Loading,
  SearchBox,
} from '../../shared/ui'
import './shared-folder.css'

function basename(path: string) {
  return path.slice(path.lastIndexOf('/') + 1)
}

type Edit = (path: string, content: string, sha256: string) => void

function FileDialog({
  reader,
  path,
  close,
  edit,
}: {
  edit?: Edit
  reader: SharedReader
  path: string
  close: () => void
}) {
  const { t } = useTranslation()
  const [file, setFile] = useState<SharedFile>()
  const [error, setError] = useState('')
  useEffect(() => {
    const abort = new AbortController()
    reader
      .open(path, abort.signal)
      .then(setFile)
      .catch((err) => {
        if (!abort.signal.aborted) setError(message(err))
      })
    return () => abort.abort()
  }, [reader, path])
  return (
    <Dialog title={basename(path)} wide onClose={close}>
      <div className="form-body shared-text">
        {error ? (
          <ErrorNote text={error} />
        ) : !file ? (
          <Loading />
        ) : (
          <>
            <div>
              <small>{t('shared.location')}</small>
              <code>{file.uri}</code>
            </div>
            {file.original && (
              <div>
                <small>{t('shared.original', { number: file.version })}</small>
                <a
                  href={file.original}
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  {file.original}
                </a>
              </div>
            )}
            <pre tabIndex={0}>{file.content ?? t('shared.reference')}</pre>
            {edit && file.sha256 && file.content !== null && (
              <button
                onClick={() => {
                  if (!file.sha256 || file.content === null) return
                  close()
                  edit(path, file.content, file.sha256)
                }}
              >
                {t('local.edit')}
              </button>
            )}
          </>
        )}
      </div>
    </Dialog>
  )
}

type Location = { path: string; offset: number }
export function Listing({
  reader,
  location,
  change,
  empty,
  edit,
}: {
  edit?: Edit
  reader: SharedReader
  location: Location
  change: (position: Location) => void
  empty?: string
}) {
  const { t } = useTranslation()
  const [data, setData] = useState<SharedPage>()
  const [error, setError] = useState('')
  const [query, setQuery] = useState('')
  const [selected, setSelected] = useState('')
  const { path, offset } = location
  useEffect(() => {
    const abort = new AbortController()
    reader
      .list(path, offset, abort.signal)
      .then(setData)
      .catch((err) => {
        if (!abort.signal.aborted) setError(message(err))
      })
    return () => abort.abort()
  }, [reader, path, offset])

  if (error) return <ErrorNote text={error} />
  if (!data) return <Loading />
  const items = data.items.filter((row) =>
    basename(row.path).toLowerCase().includes(query.trim().toLowerCase()),
  )
  const next = data.next_offset
  return (
    <section className="shared-files panel">
      <div className="toolbar">
        <code>{path ? data.directory + '/' + path : data.directory}</code>
        <SearchBox
          value={query}
          onChange={setQuery}
          placeholder={t('shared.search')}
        />
      </div>
      {items.length ? (
        items.map((row) => {
          const folder = row.type === 'folder'
          return (
            <button
              key={row.path}
              className="shared-row"
              aria-label={basename(row.path)}
              onClick={() =>
                folder
                  ? change({ path: row.path, offset: 0 })
                  : setSelected(row.path)
              }
            >
              {folder ? <Folder /> : <FileText />}
              <strong>{basename(row.path)}</strong>
              <small>{folder ? t('shared.folder') : t('shared.file')}</small>
              <ChevronRight />
            </button>
          )
        })
      ) : (
        <Empty>
          {query.trim() ? t('shared.noMatches') : (empty ?? t('shared.empty'))}
        </Empty>
      )}
      {next !== null && (
        <button onClick={() => change({ path, offset: next })}>
          {t('shared.next')}
          <ChevronRight />
        </button>
      )}
      {selected && (
        <FileDialog
          path={selected}
          reader={reader}
          edit={edit}
          close={() => setSelected('')}
        />
      )}
    </section>
  )
}

export function SharedFolder({ reader }: { reader: SharedReader }) {
  const { t } = useTranslation()
  const [trail, setTrail] = useState<Location[]>([{ path: '', offset: 0 }])
  const [revision, refresh] = useState(0)
  const current = trail[trail.length - 1]
  const parent = trail[trail.length - 2]
  return (
    <>
      <Heading title={t('nav.shared')} intro={t('shared.intro')}>
        <div className="inline">
          {parent && (
            <button onClick={() => setTrail(trail.slice(0, -1))}>
              <ArrowUp />
              {parent.path === current.path
                ? t('shared.previous')
                : t('shared.up')}
            </button>
          )}
          <button onClick={() => refresh(revision + 1)}>
            <RefreshCw />
            {t('shared.refresh')}
          </button>
        </div>
      </Heading>
      <Listing
        key={JSON.stringify([current, revision])}
        reader={reader}
        location={current}
        change={(position) => setTrail([...trail, position])}
      />
    </>
  )
}
