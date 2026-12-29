import i18n from '../../i18n'
import { useEffect, useState } from 'react'
import { importFiles, inputMessage } from './library'
import { folderText, maxFiles, maxSize } from '../../shared/documents/formats'
import type { Material } from './library'

type Picker = (options: { mode: 'read' }) => Promise<FileSystemDirectoryHandle>
type Session = {
  directory: FileSystemDirectoryHandle
  records: Material[]
  checked: number
  error?: string
  dirty: boolean
  note: string
}

async function scan(
  directory: FileSystemDirectoryHandle,
  records: Material[],
  signal: AbortSignal,
) {
  const files: File[] = []
  let size = 0
  for await (const handle of directory.values()) {
    signal.throwIfAborted()
    if (
      handle.kind !== 'file' ||
      handle.name.startsWith('.') ||
      !folderText.test(handle.name)
    )
      continue
    const file = await (handle as FileSystemFileHandle).getFile()
    if (!file.size) continue
    size += file.size
    files.push(file)
    if (files.length > maxFiles || size > maxSize) break
  }
  if (!files.length) return { records: [], message: i18n.t('personal.noFiles') }
  const names = new Set(files.map((file) => file.name.trim()))
  const existing = records.filter((item) => names.has(item.title))
  const change = await importFiles(existing, files, signal)
  const removed = records.length - existing.length
  return {
    records: change.records,
    message: removed
      ? i18n.t('personal.removed', { number: removed })
      : change.records === existing
        ? ''
        : change.message,
  }
}

export function useFolder(active: boolean) {
  const [session, setSession] = useState<Session>()
  const pick = (window as Window & { showDirectoryPicker?: Picker })
    .showDirectoryPicker

  async function connect() {
    if (!pick) return
    try {
      const directory = await pick.call(window, { mode: 'read' })
      setSession({ directory, records: [], checked: 0, dirty: false, note: '' })
    } catch (err) {
      if (!(err instanceof DOMException && err.name === 'AbortError')) throw err
    }
  }

  useEffect(() => {
    if (!session || session.error) return
    if (!active) {
      if (session.checked) setSession({ ...session, checked: 0 })
      return
    }
    const controller = new AbortController()
    const { signal } = controller
    async function update(current: Session) {
      try {
        const result = await scan(current.directory, current.records, signal)
        if (signal.aborted) return
        setSession({
          ...current,
          checked: Date.now(),
          records: result.records,
          note: result.message,
          dirty: current.dirty || (!!result.message && !!result.records.length),
        })
      } catch (err) {
        if (!signal.aborted)
          setSession({ ...current, error: inputMessage(err) })
      }
    }
    const timer = window.setTimeout(
      () => void update(session),
      session.checked ? 15000 : 0,
    )
    return () => {
      window.clearTimeout(timer)
      controller.abort()
    }
  }, [active, session])

  return {
    supported: typeof pick === 'function',
    connect,
    session,
    refresh() {
      if (session) setSession({ ...session, checked: 0, error: undefined })
    },
    change(records: Material[], saved: boolean) {
      if (session) setSession({ ...session, records, dirty: !saved })
    },
    stop() {
      setSession(undefined)
    },
  }
}

export type Folder = ReturnType<typeof useFolder>
