import { useState } from 'react'
import { createRoot } from 'react-dom/client'
import { Download, ExternalLink, RotateCcw } from 'lucide-react'
import { WorkspaceShell } from '../app/workspace'
import { ClientContext } from '../shared/client'
import { SampleClient } from './client'
import { Deployment } from './deployment'
import { Guide } from './guide'
import '../styles.css'
import './sample.css'

const labels: Record<string, string> = {
  alice: '客服 · Alice（管理员）',
  bob: '售后 · Bob',
}

function Demo() {
  const [, refresh] = useState(0)
  const changed = () => refresh((value) => value + 1)
  const [sample, setSample] = useState(() => new SampleClient(false, changed))
  const [practice, setPractice] = useState<SampleClient>()
  const [deploy, setDeploy] = useState(false)
  const [generation, setGeneration] = useState(0)
  const client = practice ?? sample
  const admin = client.member === 'alice'
  const session = {
    workspace: client.data.name,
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
      <span className="sample-marker">示例工作区</span>
      <select
        aria-label="体验身份"
        value={client.member}
        onChange={(event) => switchMember(event.target.value)}
      >
        {Object.keys(client.data.members).map((member) => (
          <option key={member} value={member}>
            {Object.hasOwn(labels, member) ? labels[member] : member}
          </option>
        ))}
      </select>
      <button aria-label="重置示例" title="重置示例" onClick={restart}>
        <RotateCcw />
        <span>重置示例</span>
      </button>
    </div>
  )

  return (
    <ClientContext.Provider value={client}>
      <WorkspaceShell
        key={[generation, client.empty, client.member, client.published].join(
          '/',
        )}
        home={practice ? 'sources' : 'catalog'}
        session={session}
        controls={controls}
        guide={
          <>
            <Guide client={client} toggle={togglePractice} />
            <div className="sample-info">
              <span>示例数据仅保留在当前页面，刷新后重置。</span>
              <div>
                {location.protocol !== 'file:' && (
                  <a
                    href={location.href.split('#')[0]}
                    download="agl-studio-demo.html"
                  >
                    <Download size={14} />
                    离线体验版
                  </a>
                )}
                <button className="text-action" onClick={() => setDeploy(true)}>
                  部署自己的工作区
                  <ExternalLink size={14} />
                </button>
              </div>
            </div>
          </>
        }
      />
      {deploy && <Deployment close={() => setDeploy(false)} />}
    </ClientContext.Provider>
  )
}

createRoot(document.getElementById('app')!).render(<Demo />)
