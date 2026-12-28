import './i18n'
import i18n from '../i18n'
import { Language } from '../i18n/language'
import { useTranslation } from 'react-i18next'
import { useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { Download, ExternalLink, RotateCcw } from 'lucide-react'
import { WorkspaceShell } from '../app/workspace'
import { ClientContext } from '../shared/client'
import { Feedback } from '../shared/feedback'
import { SampleClient } from './client'
import { Deployment } from './deployment'
import { Guide } from './guide'
import { PersonalWorkspace } from './personal/workspace'
import { useFolder } from './personal/folder'
import type { Material } from './personal/library'
import '../styles.css'
import './sample.css'

const labels: Record<string, string> = {
  alice: 'guide.alice',
  bob: 'guide.bob',
}

function Demo() {
  const { t } = useTranslation()
  const [, refresh] = useState(0)
  const changed = () => refresh((value) => value + 1)
  const [sample, setSample] = useState(() => new SampleClient(false, changed))
  const [practice, setPractice] = useState<SampleClient>()
  const [deploy, setDeploy] = useState(location.hash === '#deploy')
  const [generation, setGeneration] = useState(0)
  const [personal, setPersonal] = useState(location.hash === '#try')
  useEffect(() => {
    document.title = t(personal ? 'personal.titleBar' : 'guide.titleBar')
  }, [t, personal])
  const [records, setRecords] = useState<Material[]>([])
  const [dirty, setDirty] = useState(false)
  const folder = useFolder(personal)
  const unsaved = dirty || folder.session?.dirty
  useEffect(() => {
    function change() {
      setPersonal(location.hash === '#try')
      setDeploy(location.hash === '#deploy')
    }
    window.addEventListener('hashchange', change)
    return () => window.removeEventListener('hashchange', change)
  }, [])
  useEffect(() => {
    if (!unsaved) return
    function warn(event: BeforeUnloadEvent) {
      event.preventDefault()
      event.returnValue = true
    }
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [unsaved])
  const client = practice ?? sample
  const admin = client.member === 'alice'
  const session = {
    workspace: t('guide.store'),
    member: client.member,
    server: '',
    admin,
  }
  function restart() {
    if (practice) setPractice(new SampleClient(true, changed))
    else setSample(new SampleClient(false, changed))
    window.location.hash = practice ? 'sources' : 'catalog'
    setGeneration((value) => value + 1)
  }
  function togglePractice() {
    if (practice) {
      setPractice(undefined)
      window.location.hash = 'catalog'
    } else {
      setPractice(new SampleClient(true, changed))
      window.location.hash = 'sources'
    }
  }
  function switchMember(member: string) {
    client.member = member
    window.location.hash = 'catalog'
    changed()
  }
  const controls = (
    <div className="sample-tools">
      <Language />
      <span className="sample-marker">{t('feedback.demo')}</span>
      <select
        aria-label={t('guide.identity')}
        value={client.member}
        onChange={(event) => switchMember(event.target.value)}
      >
        {Object.keys(client.data.members).map((member) => (
          <option key={member} value={member}>
            {Object.hasOwn(labels, member) ? t(labels[member]) : member}
          </option>
        ))}
      </select>
      <button
        aria-label={t('guide.reset')}
        title={t('guide.reset')}
        onClick={restart}
      >
        <RotateCcw />
        <span>{t('guide.reset')}</span>
      </button>
    </div>
  )

  const extras = (
    <div className="sample-info">
      {!personal && <span>{t('guide.notice')}</span>}
      <div>
        <Feedback
          screen={personal ? 'personal' : practice ? 'practice' : 'demo'}
        />
        {location.protocol !== 'file:' && (
          <a href={location.href.split('#')[0]} download="agl-studio-demo.html">
            <Download size={14} />
            {t('guide.offline')}
          </a>
        )}
        <button className="text-action" onClick={() => setDeploy(true)}>
          {t('feedback.deploy')} <ExternalLink size={14} />
        </button>
      </div>
    </div>
  )

  return (
    <>
      {personal ? (
        <PersonalWorkspace
          folder={folder}
          records={records}
          onChange={(next, restored) => {
            setRecords(next)
            setDirty(!restored)
          }}
          onSave={() => setDirty(false)}
          extras={extras}
        />
      ) : (
        <ClientContext.Provider value={client}>
          <WorkspaceShell
            key={[
              generation,
              i18n.language,
              client.empty,
              client.member,
              client.published,
            ].join('/')}
            home={practice ? 'sources' : 'catalog'}
            session={session}
            controls={controls}
            guide={
              <>
                <Guide client={client} toggle={togglePractice} />
                {extras}
              </>
            }
          />
        </ClientContext.Provider>
      )}
      {deploy && (
        <Deployment
          close={() => {
            if (location.hash === '#deploy')
              history.replaceState(null, '', '#catalog')
            setDeploy(false)
          }}
        />
      )}
    </>
  )
}

createRoot(document.getElementById('app')!).render(<Demo />)
