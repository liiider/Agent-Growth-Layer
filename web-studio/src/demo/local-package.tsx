import { useTranslation } from 'react-i18next'
import { Download } from 'lucide-react'
import { strToU8, zipSync } from 'fflate'
import compose from '../../../deploy/local/compose.yaml?raw'
import guide from '../../../deploy/local/README.md?raw'
import startWindows from '../../../deploy/local/Start.cmd?raw'
import stopWindows from '../../../deploy/local/Stop.cmd?raw'
import startUnix from '../../../deploy/local/Start.command?raw'
import stopUnix from '../../../deploy/local/Stop.command?raw'
import { download } from '../shared/download'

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

export function LocalPackage() {
  const { t } = useTranslation()
  return (
    <section className="local-package">
      <h3>{t('deploy.noServer')}</h3>
      <p>{t('deploy.startLocal')}</p>
      <button type="button" className="primary" onClick={bundle}>
        <Download />
        {t('deploy.downloadLocal')}
      </button>
      <small>{t('deploy.localSetup')}</small>
    </section>
  )
}
