import i18n from '../i18n'
import { useTranslation } from 'react-i18next'
import { useState } from 'react'
import { ArrowLeft, Copy, Download, ExternalLink } from 'lucide-react'
import { strToU8, zipSync } from 'fflate'
import template from '../../../deploy/compose.yaml?raw'
import { connectors } from '../shared/api'
import type { Kind } from '../shared/api'
import { connectionFields } from '../shared/setup'
import { download } from '../shared/download'
import { Feedback } from '../shared/feedback'

const compose = template.replaceAll('\r\n', '\n')
const command = 'docker compose up -d --wait'
const studio = 'http://127.0.0.1:8765'

function DownloadFile({ name, text }: { name: string; text: string }) {
  return (
    <a
      className="download-config"
      download={name}
      href={'data:text/plain;charset=utf-8,' + encodeURIComponent(text)}
    >
      <Download size={16} />
      {name}
    </a>
  )
}

export function Startup({
  settings,
  admin,
  kind,
  edit,
  close,
}: {
  settings: string
  admin: string
  kind: Kind | ''
  edit: () => void
  close: () => void
}) {
  const { t } = useTranslation()
  const [copy, setCopy] = useState('')
  const docs =
    'https://github.com/liiider/Agent-Growth-Layer/blob/main/docs/' +
    (i18n.language === 'en' ? 'deployment.en.md' : 'deployment.md')
  const keys = kind
    ? connectionFields(kind, 'https://example.org')
        .filter(([, value]) => !value)
        .map(([key]) => key)
    : []
  const instructions = [
    'AGL Studio · 首次部署 / First launch',
    '将文件解压到仅运维可写的新目录。不要覆盖已有配置。 / Extract to a new operator-only directory.',
    ...(kind
      ? [
          '先在服务器编辑 studio.env，依次补齐下列三个不同的密钥。 / Fill these separate keys on the server first.',
          keys[0] +
            ' · OpenViking agl-collector 个人密钥 / Dedicated collector key',
          keys[1] +
            ' · ' +
            connectors[kind] +
            ' 同步只读密钥 / Read-only sync key',
          keys[2] +
            ' · ' +
            connectors[kind] +
            ' 管理员本人的只读密钥 / Administrator’s personal reader',
          '请勿分享或提交 studio.env。 / Keep studio.env private.',
        ]
      : []),
    '在解压目录执行 / Run from this directory',
    command,
    '打开并用管理员的个人密钥登录 / Sign in with your personal OpenViking key',
    studio,
    kind
      ? '从来源管理选择接入来源。 / Connect the source in Studio.'
      : '选择打开共享目录。 / Open the shared directory.',
    docs,
  ].join('\n')

  function bundle() {
    const files = zipSync(
      {
        'compose.yaml': strToU8(compose),
        'studio.env': strToU8(settings),
        'START.txt': strToU8(instructions),
      },
      { level: 0 },
    )
    download(
      'agl-studio-start.zip',
      new Blob([Uint8Array.from(files)], { type: 'application/zip' }),
    )
  }
  async function copyCommand() {
    try {
      await navigator.clipboard.writeText(command)
      setCopy(i18n.t('deploy.copied'))
    } catch {
      setCopy(i18n.t('deploy.blocked'))
    }
  }
  return (
    <>
      <div className="form-body">
        <div>
          <h3>{t('deploy.download')}</h3>
          <p>{t('deploy.contents')}</p>
          <button className="primary bundle" onClick={bundle}>
            <Download />
            {t('deploy.zip')}
          </button>
          <div className="config-downloads">
            <DownloadFile name="compose.yaml" text={compose} />
            <DownloadFile name="studio.env" text={settings} />
          </div>
        </div>
        {kind && (
          <div>
            <h3>{t('deploy.keys')}</h3>
            <p>{t('deploy.keyHelp', { source: connectors[kind] })}</p>
            <pre>{keys.join('\n')}</pre>
            <p>{t('deploy.protect')}</p>
          </div>
        )}
        <div>
          <h3>
            {kind ? 3 : 2}
            {t('deploy.start')}
          </h3>
          <div className="launch-command">
            <code>{command}</code>
            <button
              aria-label={t('deploy.copy')}
              className="icon"
              onClick={copyCommand}
            >
              <Copy />
            </button>
          </div>
          {copy && <small role="status">{copy}</small>}
        </div>
        <div>
          <h3>
            {kind ? 4 : 3}
            {t('deploy.login')}
          </h3>
          <p>
            {t('deploy.open')}{' '}
            <a href={studio} target="_blank" rel="noopener noreferrer">
              {studio}
            </a>
            {t('deploy.signIn', { admin })}
            {kind ? t('deploy.connect') : t('deploy.read')}
          </p>
        </div>
        <a href={docs} target="_blank" rel="noopener noreferrer">
          {t('deploy.docs')} <ExternalLink size={14} />
        </a>
      </div>
      <footer>
        <Feedback screen="deploy" />
        <button onClick={edit}>
          <ArrowLeft />
          {t('deploy.edit')}
        </button>
        <button className="primary" onClick={close}>
          {t('deploy.finish')}
        </button>
      </footer>
    </>
  )
}
