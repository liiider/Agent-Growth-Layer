import { useTranslation } from 'react-i18next'
import { useState } from 'react'
import {
  CheckCircle2,
  ChevronRight,
  ExternalLink,
  KeyRound,
  Network,
  Users,
} from 'lucide-react'
import { connectors } from '../../shared/api'
import type { Kind, Workspace } from '../../shared/api'
import { Heading } from '../../shared/ui'
import { connectionFields } from '../../shared/setup'

function Preparation({ collector }: { collector: boolean }) {
  const { t } = useTranslation()
  const [kind, setKind] = useState<Kind>('ragflow')
  const variables = connectionFields(
    kind,
    'https://' + kind + '.example.org',
    collector,
  )

  return (
    <div>
      <span className="metric-icon">
        <KeyRound size={18} />
      </span>
      <div>
        <h2>{t('first.setup')}</h2>
        <p>
          {t('first.guide')} <code>studio.env</code>
          {t('first.configure')}
        </p>
        <select
          aria-label={t('first.source')}
          value={kind}
          onChange={(event) => setKind(event.target.value as Kind)}
        >
          {Object.entries(connectors).map(([key, label]) => (
            <option key={key} value={key}>
              {label}
            </option>
          ))}
        </select>
        <pre className="env-example">
          {variables.map(([key, value]) => (
            <span key={key}>
              <code>{key}</code>={value}
              {'\n'}
            </span>
          ))}
        </pre>
        <p>
          {t('first.keys')}
          {kind === 'ragflow' && t('first.reader')}
        </p>
        <p>
          {t('first.command')}{' '}
          <code>docker compose up -d --wait --force-recreate</code>
          {t('first.again')}
        </p>
        <a href={t('first.url')} target="_blank" rel="noopener noreferrer">
          {t('first.docs')}
          <ExternalLink size={14} />
        </a>
      </div>
    </div>
  )
}

export function FirstSource({
  data,
  start,
}: {
  data: Workspace
  start: () => void
}) {
  const { t } = useTranslation()
  const ready = data.links.length > 0 && data.collector_ready
  return (
    <>
      <Heading
        title={t('first.title')}
        intro={data.sample ? t('first.intro') : t('first.read')}
      />
      <section className="panel first-source">
        <div className="connected">
          <CheckCircle2 size={18} />
          <span>
            {data.sample ? t('first.simulated') : t('first.connected')}
          </span>
          <code>{data.directory}</code>
          {!data.sample && <a href="#shared">{t('first.open')}</a>}
        </div>
        {!data.links.length ? (
          <Preparation collector={data.collector_ready} />
        ) : (
          <div>
            <span className="metric-icon">
              <Network size={18} />
            </span>
            <div>
              <h2>
                {data.links.length} {t('first.count')}
              </h2>
              <p>
                {data.links
                  .map((link) => connectors[link.kind] + ' · ' + link.name)
                  .join(' · ')}
              </p>
              {ready ? (
                <>
                  <p>{t('first.select')}</p>
                  <button className="primary" onClick={start}>
                    {t('agents.connect')}
                    <ChevronRight />
                  </button>
                </>
              ) : (
                <p role="alert">{t('first.collector')}</p>
              )}
            </div>
          </div>
        )}
        <div>
          <span className="metric-icon">
            <Users size={18} />
          </span>
          <div>
            <h2>{t('first.invite')}</h2>
            <p>{t(data.local ? 'local.assignReaders' : 'first.start')}</p>
            <a href={data.local ? '#shared' : '#members'}>
              {t(data.local ? 'local.manage' : 'first.manage')}
            </a>
          </div>
        </div>
      </section>
    </>
  )
}
