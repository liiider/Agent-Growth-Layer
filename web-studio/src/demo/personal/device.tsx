import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { HardDrive } from 'lucide-react'
import { Dialog } from '../../shared/ui'
import { archive, restore } from './library'
import type { Material } from './library'

const key = 'agl:personal:' + location.pathname

type Workspace = {
  records: Material[]
  snapshot: string | null
  dirty: boolean
  issue?:
    'device.blocked' | 'device.failed' | 'device.conflict' | 'device.invalid'
}

const empty: Workspace = { records: [], snapshot: null, dirty: false }

function openWorkspace(): Workspace {
  let snapshot
  try {
    snapshot = localStorage.getItem(key)
  } catch {
    // Private sessions can still use the workspace without browser storage.
    return empty
  }
  if (snapshot === null) return empty
  try {
    return { ...empty, snapshot, records: restore(snapshot).records }
  } catch {
    return { ...empty, snapshot, issue: 'device.invalid' }
  }
}

function persist(state: Workspace, save: boolean): Workspace {
  try {
    // Do not silently overwrite changes made in a different tab.
    if (localStorage.getItem(key) !== state.snapshot)
      return { ...state, issue: 'device.conflict' }
    const snapshot =
      save && state.records.length ? archive(state.records) : null
    if (snapshot === null) localStorage.removeItem(key)
    else localStorage.setItem(key, snapshot)
    return {
      records: state.records,
      snapshot,
      dirty: !!state.records.length && !save,
    }
  } catch {
    return {
      ...state,
      issue: state.snapshot === null ? 'device.blocked' : 'device.failed',
    }
  }
}

export function usePersonalWorkspace(active: boolean) {
  const [library, setLibrary] = useState<Workspace>(() =>
    active ? openWorkspace() : empty,
  )
  const [opened, setOpened] = useState(active)
  useEffect(() => {
    if (active && !opened) {
      setLibrary(openWorkspace())
      setOpened(true)
    }
  }, [active, opened])

  const remembered = library.snapshot !== null
  function change(records: Material[], saved: boolean) {
    const next = { ...library, records, dirty: !saved }
    setLibrary(remembered && !library.issue ? persist(next, true) : next)
  }
  return {
    ...library,
    remembered,
    change,
    saved() {
      setLibrary({ ...library, dirty: false })
    },
    remember(value: boolean) {
      setLibrary(persist(library, value))
    },
  }
}

export type PersonalLibrary = ReturnType<typeof usePersonalWorkspace>

export function DeviceControl({ library }: { library: PersonalLibrary }) {
  const { t } = useTranslation()
  const [open, setOpen] = useState(false)
  const { remembered, issue } = library
  const title = t(
    !remembered ? 'device.remember' : issue ? 'device.paused' : 'device.on',
  )
  return (
    <>
      <button
        onClick={() => setOpen(true)}
        disabled={issue === 'device.conflict'}
      >
        <HardDrive />
        {title}
      </button>
      {open && (
        <Dialog title={title} onClose={() => setOpen(false)}>
          <div className="form-body">
            <p>{t(remembered ? 'device.forget' : 'device.consent')}</p>
            <div className="note">{t('device.risk')}</div>
          </div>
          <footer>
            <button onClick={() => setOpen(false)}>{t('common.cancel')}</button>
            <button
              className={remembered ? 'danger' : 'primary'}
              onClick={() => {
                library.remember(!remembered)
                setOpen(false)
              }}
            >
              {t(remembered ? 'device.disable' : 'device.yes')}
            </button>
          </footer>
        </Dialog>
      )}
    </>
  )
}
