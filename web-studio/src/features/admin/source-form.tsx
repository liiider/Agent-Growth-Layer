import i18n from '../../i18n'
import { useTranslation } from 'react-i18next'
import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { Check, CircleCheck, Info } from 'lucide-react'
import { connectors, message } from '../../shared/api'
import type { Source, Workspace } from '../../shared/api'
import { useClient } from '../../shared/client'
import { Dialog, ErrorNote } from '../../shared/ui'
import { AccessFields, slug } from './access'
import { DatasetPicker } from './datasets'
import './onboarding.css'

const scopes = {
  ragflow: 'datasets.id',
  mem0: 'wizard.memory',
  dify: 'wizard.user',
  langfuse: 'wizard.project',
}

const steps = [
  'wizard.connection',
  'wizard.scope',
  'wizard.access',
  'wizard.confirm',
]

export function SourceForm({
  data,
  name,
  close,
  done,
}: {
  data: Workspace
  name: string
  close: () => void
  done: (notice: string, created?: string) => void
}) {
  const { t } = useTranslation()
  const client = useClient()
  const [step, setStep] = useState(0)
  const [page, setPage] = useState(1)
  const [manual, setManual] = useState(false)
  const source = Object.hasOwn(data.sources, name)
    ? data.sources[name]
    : undefined
  const links = data.links.filter(
    (link) =>
      !Object.values(data.sources).some(
        (feed) => feed.credential_env === link.credential_env,
      ),
  )
  const [slot, setSlot] = useState(links[0]?.name)
  const [alias, setAlias] = useState(name || slot || '')
  const [scope, setScope] = useState('')
  const [app, setApp] = useState('')
  const [since, setSince] = useState('')
  const [retention, setRetention] = useState<Source['retention']>('reference')
  const [agents, setAgents] = useState<string[]>(source?.agents ?? [])
  const [agent, setAgent] = useState('')
  const [readers, setReaders] = useState<Record<string, string>>(
    source?.readers ?? {},
  )
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const link = links.find((item) => item.name === slot)
  const service = source ?? link
  const options = source?.options ?? link?.readers ?? []
  const title = source ? t('wizard.edit') : t('agents.connect')
  const selected = source
    ? data.links.find((item) => item.credential_env === source.credential_env)
    : link
  const heading = useRef<HTMLHeadingElement>(null)
  useEffect(() => {
    if (!source) heading.current?.focus()
  }, [step, source])
  if (!service)
    return (
      <Dialog title={title} onClose={close}>
        <div className="form-body">
          <h3>{t('wizard.noLinks')}</h3>
          {data.sample ? (
            <p>{t('wizard.sample')}</p>
          ) : (
            <>
              <p>{t('wizard.prepare')}</p>
              <p className="note">{t('wizard.example')}</p>
            </>
          )}
        </div>
      </Dialog>
    )

  const access = { agents, readers, revision: data.revision }
  const canContinue = step !== 0 || data.collector_ready
  async function submit(event: FormEvent) {
    event.preventDefault()
    if (busy) return
    setError('')
    const pending = agent.trim()
    const updated = pending ? [...new Set([...agents, pending])] : agents
    if (!source && step < steps.length - 1) {
      if (!canContinue) return
      if (step === 1 && Object.hasOwn(data.sources, alias)) {
        setError(i18n.t('wizard.duplicate'))
        return
      }
      if (step === 2) {
        setAgents(updated)
        setAgent('')
      }
      setStep(step + 1)
      return
    }
    setBusy(true)
    try {
      if (source) {
        await client.updateAccess(name, { ...access, agents: updated })
        done(i18n.t('wizard.saved'))
      } else {
        await client.addSource({
          ...access,
          name: alias,
          link: slot,
          scope,
          retention,
          app: app || null,
          since: since ? new Date(since).toISOString() : null,
        })
        done('', alias)
      }
    } catch (err) {
      setError(message(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Dialog title={title} onClose={close} wide>
      <form onSubmit={submit}>
        <div className="form-body">
          {source ? (
            <div className="note">
              <strong>{name}</strong> · {connectors[source.kind]} ·{' '}
              {source.scope}
            </div>
          ) : (
            <>
              <ol className="wizard-steps" aria-label={t('wizard.steps')}>
                {steps.map((label, index) => (
                  <li
                    key={label}
                    aria-current={index === step ? 'step' : undefined}
                    className={index < step ? 'past' : ''}
                  >
                    <span>
                      {index < step ? <Check size={14} /> : index + 1}
                    </span>
                    {t(label)}
                  </li>
                ))}
              </ol>
              <h3 className="step-heading" ref={heading} tabIndex={-1}>
                {t(steps[step])}
              </h3>
            </>
          )}
          {!source && step === 0 && (
            <>
              <div className="connection-summary">
                <strong>
                  <CircleCheck size={16} />{' '}
                  {data.sample ? t('wizard.simulation') : t('wizard.connected')}
                </strong>
                <dl>
                  <dt>{t('wizard.url')}</dt>
                  <dd>{data.endpoint}</dd>
                  <dt>{t('wizard.account')}</dt>
                  <dd>{data.account}</dd>
                  <dt>{t('wizard.directory')}</dt>
                  <dd>{data.directory}</dd>
                </dl>
              </div>
              <label>
                {t('wizard.approved')}
                <select
                  value={slot}
                  required
                  onChange={(event) => {
                    setSlot(event.target.value)
                    setAlias(event.target.value)
                    setScope('')
                    setApp('')
                    setSince('')
                    setReaders({})
                    setRetention('reference')
                    setAgents([])
                    setAgent('')
                    setPage(1)
                    setManual(false)
                  }}
                >
                  {links.map((item) => (
                    <option key={item.name} value={item.name}>
                      {connectors[item.kind]} · {item.name} · {item.url}
                    </option>
                  ))}
                </select>
              </label>

              {data.collector_ready ? (
                <p>{t('wizard.ready')}</p>
              ) : (
                <p className="error">{t('wizard.missing')}</p>
              )}
            </>
          )}
          {!source && step === 1 && (
            <>
              <div className="fields">
                <label>
                  {t('wizard.id')}
                  <input
                    required
                    maxLength={48}
                    value={alias}
                    pattern={slug}
                    placeholder={t('wizard.exampleID')}
                    title={t('wizard.format')}
                    onChange={(event) => setAlias(event.target.value)}
                  />
                </label>
                {link?.kind === 'ragflow' && link.admin_reader ? (
                  <DatasetPicker
                    key={slot}
                    link={slot}
                    page={page}
                    scope={scope}
                    select={setScope}
                    turn={setPage}
                    manual={manual}
                    setManual={setManual}
                  />
                ) : (
                  <label>
                    {t(scopes[service.kind])}
                    <input
                      required
                      value={scope}
                      maxLength={200}
                      pattern="[A-Za-z0-9_][A-Za-z0-9_.@+\-]{0,199}"
                      onChange={(event) => setScope(event.target.value)}
                    />
                  </label>
                )}
                {service.kind === 'dify' && (
                  <label>
                    {t('wizard.application')}
                    <input
                      required
                      value={app}
                      onChange={(event) => setApp(event.target.value)}
                    />
                  </label>
                )}
                {service.kind === 'langfuse' && (
                  <label>
                    {t('wizard.start')}
                    <input
                      required
                      type="datetime-local"
                      value={since}
                      onChange={(event) => setSince(event.target.value)}
                    />
                  </label>
                )}
              </div>
              <label>
                {t('wizard.retention')}
                <select
                  value={retention}
                  onChange={(event) =>
                    setRetention(
                      event.target.value === 'sealed' ? 'sealed' : 'reference',
                    )
                  }
                >
                  <option value="reference">{t('wizard.reference')}</option>
                  <option value="sealed">{t('wizard.sealed')}</option>
                </select>
              </label>
              <div className="note">
                <Info size={16} />
                {data.sample
                  ? data.coverage[service.kind]
                  : t('coverage.' + service.kind, {
                      defaultValue: data.coverage[service.kind],
                    })}{' '}
                {t('wizard.interval', { seconds: data.interval })}{' '}
                {service.credential_env}
                {t('wizard.end')}
              </div>
            </>
          )}
          {(source || step === 2) && (
            <AccessFields
              data={data}
              agents={agents}
              agent={agent}
              readers={readers}
              options={options}
              reserved={selected?.admin_reader}
              setAgent={setAgent}
              setAgents={setAgents}
              setReaders={setReaders}
              setError={setError}
            />
          )}
          {!source && step === 3 && (
            <>
              <dl className="review">
                <dt>{t('catalog.source')}</dt>
                <dd>
                  {alias} · {connectors[service.kind]}
                </dd>
                <dt>{t('wizard.url')}</dt>
                <dd>{service.url}</dd>
                <dt>{t(scopes[service.kind])}</dt>
                <dd>{scope}</dd>
                {app && (
                  <>
                    <dt>{t('wizard.application')}</dt>
                    <dd>{app}</dd>
                  </>
                )}
                {since && (
                  <>
                    <dt>{t('wizard.since')}</dt>
                    <dd>{since.replace('T', ' ')}</dd>
                  </>
                )}
                <dt>{t('wizard.retention')}</dt>
                <dd>
                  {retention === 'sealed'
                    ? t('wizard.sealed')
                    : t('wizard.reference')}
                </dd>
                <dt>{t('catalog.agents')}</dt>
                <dd>{agents.join(' · ') || t('catalog.unlinked')}</dd>
                <dt>{t('wizard.readers')}</dt>
                <dd>
                  {Object.keys(data.members)
                    .filter((member) => Object.hasOwn(readers, member))
                    .join(' · ') || t('access.none')}
                </dd>
                <dt>{t('wizard.frequency')}</dt>
                <dd>
                  {data.interval} {t('wizard.seconds')}
                </dd>
              </dl>
              {!Object.keys(readers).length && (
                <div className="note">{t('wizard.empty')}</div>
              )}
              <p>
                {t('wizard.after')}
                {retention === 'sealed'
                  ? t('wizard.permission')
                  : t('wizard.location')}
              </p>
            </>
          )}
          <ErrorNote text={error} />
        </div>
        <footer>
          {!source && step > 0 ? (
            <button
              type="button"
              disabled={busy}
              onClick={() => {
                setError('')
                setStep(step - 1)
              }}
            >
              {t('wizard.previous')}
            </button>
          ) : (
            <button type="button" disabled={busy} onClick={close}>
              {t('common.cancel')}
            </button>
          )}
          <button
            type="submit"
            className="primary"
            disabled={busy || (!source && !canContinue)}
          >
            {busy
              ? t('wizard.saving')
              : source
                ? t('wizard.save')
                : step === 3
                  ? t('wizard.sync')
                  : t('wizard.next')}
          </button>
        </footer>
      </form>
    </Dialog>
  )
}
