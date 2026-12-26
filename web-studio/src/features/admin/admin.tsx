import { useEffect, useState } from 'react'
import { RefreshCw } from 'lucide-react'
import { message, request } from '../../shared/api'
import type { Workspace } from '../../shared/api'
import { ErrorNote, Loading } from '../../shared/ui'
import { Agents } from './agents'
import { Members } from './members'
import { Sources } from './sources'
import { SourceForm } from './source-form'

export function Admin({ page }: { page: 'sources' | 'agents' | 'members' }) {
  const [data, setData] = useState<Workspace>()
  const [error, setError] = useState('')
  const [revision, setRevision] = useState(0)
  const [editor, setEditor] = useState<string | null>(null)
  const [notice, setNotice] = useState('')

  useEffect(() => {
    const controller = new AbortController()
    request<Workspace>('admin/workspace', 'GET', undefined, controller.signal)
      .then(setData)
      .catch((err) => {
        if (!controller.signal.aborted) setError(message(err))
      })
    return () => controller.abort()
  }, [revision])

  useEffect(() => {
    if (!notice) return
    const timer = setTimeout(() => setNotice(''), 4000)
    return () => clearTimeout(timer)
  }, [notice])

  function reload(text = '') {
    setNotice(text)
    setEditor(null)
    setData(undefined)
    setError('')
    setRevision((value) => value + 1)
  }

  if (error)
    return (
      <>
        <ErrorNote text={error} />
        <button onClick={() => reload()}>
          <RefreshCw />
          重试
        </button>
      </>
    )
  if (!data) return <Loading />
  return (
    <>
      {notice && (
        <div className="toast" role="status">
          {notice}
        </div>
      )}
      {page === 'sources' && <Sources data={data} edit={setEditor} />}
      {page === 'agents' && <Agents data={data} edit={setEditor} />}
      {page === 'members' && (
        <Members data={data} edit={setEditor} done={reload} />
      )}
      {editor !== null && (
        <SourceForm
          data={data}
          name={editor}
          close={() => setEditor(null)}
          done={reload}
        />
      )}
    </>
  )
}
