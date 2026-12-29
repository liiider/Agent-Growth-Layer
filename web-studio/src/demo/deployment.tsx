import i18n from '../i18n'
import { useTranslation } from 'react-i18next'
import { useState } from 'react'
import type { FormEvent } from 'react'
import { LockKeyhole } from 'lucide-react'
import { connectors } from '../shared/api'
import type { Kind } from '../shared/api'
import { connectionFields } from '../shared/setup'
import { Feedback } from '../shared/feedback'
import { Startup } from './startup'
import { LocalPackage, LocalSteps } from './local-package'
import { Dialog, ErrorNote } from '../shared/ui'

const identity = '[A-Za-z0-9_][A-Za-z0-9_.\\-]{0,127}'

function serviceOrigin(value: string) {
  if (!/^https:\/\/[A-Za-z0-9.:[\]-]+\/?$/.test(value) || !URL.canParse(value))
    return
  const url = new URL(value)
  if (url.hostname && url.port !== '0' && !url.username && !url.password)
    return url.origin
}

function validDirectory(value: string) {
  const prefix = 'viking://resources/'
  return (
    value.startsWith(prefix) &&
    value
      .slice(prefix.length)
      .split('/')
      .every(
        (part) =>
          /^[\p{L}\p{N}_ ().,@+-]+$/u.test(part) &&
          !/^[. ]|[. ]$/.test(part) &&
          new TextEncoder().encode(part).length <= 255,
      )
  )
}

// Generate only the initial non-secret settings. No endpoint is contacted from the demo.
export function Deployment({ close }: { close: () => void }) {
  const { t } = useTranslation()
  const [endpoint, setEndpoint] = useState('')
  const [account, setAccount] = useState('')
  const [admin, setAdmin] = useState('')
  const [directory, setDirectory] = useState('')
  const [error, setError] = useState('')
  const [settings, setSettings] = useState('')
  const [showLocal, setShowLocal] = useState(false)
  const [kind, setKind] = useState<Kind | ''>('')
  const [source, setSource] = useState('')

  function generate(event: FormEvent) {
    event.preventDefault()
    const origin = serviceOrigin(endpoint)
    if (!origin) {
      setError(i18n.t('deploy.originError'))
      return
    }
    if (admin === 'agl-collector') {
      setError(i18n.t('deploy.adminError'))
      return
    }
    if (directory && !validDirectory(directory)) {
      setError(i18n.t('deploy.directoryError'))
      return
    }
    setError('')
    const fields = [
      'AGL_OV_URL=' + origin,
      'AGL_ACCOUNT=' + account,
      'AGL_ADMIN_USER=' + admin,
    ]
    if (directory) fields.push('AGL_DIRECTORY=' + directory)
    if (kind) {
      const url = serviceOrigin(source)
      if (!url) {
        setError(i18n.t('deploy.sourceError'))
        return
      }
      fields.push(...connectionFields(kind, url).map((row) => row.join('=')))
    }
    setSettings(fields.join('\n') + '\n')
  }

  if (showLocal)
    return (
      <Dialog key="local" title={t('deploy.localTitle')} onClose={close} wide>
        <LocalSteps back={() => setShowLocal(false)} close={close} />
      </Dialog>
    )

  return (
    <Dialog title={t('feedback.deploy')} onClose={close} wide>
      {settings ? (
        <Startup
          admin={admin}
          kind={kind}
          settings={settings}
          edit={() => setSettings('')}
          close={close}
        />
      ) : (
        <form onSubmit={generate} autoComplete="off">
          <div className="form-body">
            <LocalPackage onDownload={() => setShowLocal(true)} />
            <h3>{t('deploy.existing')}</h3>
            <div className="note">
              <LockKeyhole size={16} />
              <span>{t('deploy.local')}</span>
            </div>
            <label>
              {t('deploy.endpoint')}
              <input
                required
                maxLength={255}
                value={endpoint}
                placeholder="https://openviking.example.org"
                onChange={(event) => setEndpoint(event.target.value)}
              />
            </label>
            <p>{t('deploy.endpointHelp')}</p>
            <div className="fields">
              <label>
                {t('deploy.account')}
                <input
                  required
                  pattern={identity}
                  value={account}
                  placeholder="company"
                  onChange={(e) => setAccount(e.target.value)}
                />
              </label>
              <label>
                {t('deploy.admin')}
                <input
                  required
                  pattern={identity}
                  value={admin}
                  placeholder="alice-ov"
                  onChange={(e) => setAdmin(e.target.value)}
                />
              </label>
            </div>
            <label>
              {t('deploy.directory')}
              <input
                maxLength={1024}
                value={directory}
                placeholder="viking://resources/support"
                onChange={(e) => setDirectory(e.target.value)}
              />
            </label>
            <p>{t('deploy.directoryHelp')}</p>
            <label>
              {t('deploy.source')}
              <select
                value={kind}
                onChange={(event) => {
                  setKind(event.target.value as Kind | '')
                  setSource('')
                  setError('')
                }}
              >
                <option value="">{t('deploy.skip')}</option>
                {Object.entries(connectors).map(([name, label]) => (
                  <option key={name} value={name}>
                    {label}
                  </option>
                ))}
              </select>
            </label>
            {kind && (
              <div>
                <label>
                  {t('deploy.sourceURL')}
                  <input
                    required
                    maxLength={255}
                    value={source}
                    onChange={(event) => setSource(event.target.value)}
                    placeholder={'https://' + kind + '.example.org'}
                  />
                </label>
                <p>
                  {t('deploy.credentials')}
                  {(kind === 'dify' || kind === 'langfuse') &&
                    t('deploy.simulated')}
                </p>
              </div>
            )}
            <ErrorNote text={error} />
          </div>
          <footer>
            <Feedback screen="deploy" />
            <button type="button" onClick={close}>
              {t('common.cancel')}
            </button>
            <button className="primary">{t('deploy.generate')}</button>
          </footer>
        </form>
      )}
    </Dialog>
  )
}
