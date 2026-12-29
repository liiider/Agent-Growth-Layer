import { useTranslation } from 'react-i18next'
import { ArrowLeft, Download, ExternalLink } from 'lucide-react'
import { strToU8, zipSync } from 'fflate'
import compose from '../../../deploy/local/compose.yaml?raw'
import guide from '../../../deploy/local/README.md?raw'
import startWindows from '../../../deploy/local/Start.cmd?raw'
import stopWindows from '../../../deploy/local/Stop.cmd?raw'
import startUnix from '../../../deploy/local/Start.command?raw'
import stopUnix from '../../../deploy/local/Stop.command?raw'
import { download } from '../shared/download'
import { Feedback } from '../shared/feedback'

const unix = (value: string) => strToU8(value.replaceAll('\r\n', '\n'))
const windows = (value: string) => strToU8(value.replace(/\r?\n/g, '\r\n'))

function bundle() {
  const executable = { os: 3, attrs: 0o100755 << 16 }
  const bytes = zipSync({
    'compose.yaml': unix(compose),
    'README.md': unix(guide),
    'Start.cmd': windows(startWindows),
    'Stop.cmd': windows(stopWindows),
    'Start.command': [unix(startUnix), executable],
    'Stop.command': [unix(stopUnix), executable],
  })
  download(
    'agl-local.zip',
    new Blob([Uint8Array.from(bytes)], { type: 'application/zip' }),
  )
}

export function LocalPackage({ onDownload }: { onDownload: () => void }) {
  const { t } = useTranslation()
  return (
    <section className="local-package">
      <h3>{t('deploy.noServer')}</h3>
      <p>{t('deploy.startLocal')}</p>
      <button
        type="button"
        className="primary"
        onClick={() => {
          bundle()
          onDownload()
        }}
      >
        <Download />
        {t('deploy.downloadLocal')}
      </button>
      <small>{t('deploy.localSetup')}</small>
    </section>
  )
}

export function LocalSteps({
  back,
  close,
}: {
  back: () => void
  close: () => void
}) {
  const { t } = useTranslation()
  return (
    <>
      <div className="form-body local-steps">
        <div>
          <h3>{t('deploy.unpack')}</h3>
          <p>{t('deploy.unpackHelp')}</p>
          <button onClick={bundle}>
            <Download />
            {t('deploy.downloadAgain')}
          </button>
        </div>
        <div>
          <h3>{t('deploy.runLocal')}</h3>
          <p>{t('deploy.localSetup')}</p>
          <a
            href="https://docs.docker.com/get-docker/"
            target="_blank"
            rel="noopener noreferrer"
          >
            {t('deploy.installDocker')} <ExternalLink size={14} />
          </a>
          <p>{t('deploy.firstLaunch')}</p>
        </div>
        <div>
          <h3>{t('deploy.firstShare')}</h3>
          <p>{t('deploy.firstShareHelp')}</p>
          <p>{t('deploy.stopLocal')}</p>
        </div>
      </div>
      <footer>
        <Feedback screen="deploy" />
        <button onClick={back}>
          <ArrowLeft />
          {t('deploy.back')}
        </button>
        <button className="primary" onClick={close}>
          {t('deploy.finish')}
        </button>
      </footer>
    </>
  )
}
