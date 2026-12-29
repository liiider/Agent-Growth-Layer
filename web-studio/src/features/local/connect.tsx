import { Download } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { connectors } from '../../shared/api'
import type { Kind } from '../../shared/api'
import { download } from '../../shared/download'
import { serviceOrigin, sourceTemplate } from '../../shared/setup'
import { Dialog } from '../../shared/ui'

export function Connect({ close }: { close: () => void }) {
  const { t } = useTranslation()
  const [kind, setKind] = useState<Kind>('ragflow')
  const [address, setAddress] = useState('')
  const origin = serviceOrigin(address.trim())
  return (
    <Dialog title={t('local.connect')} onClose={close}>
      <div className="form-body">
        <p>{t('local.keepWorkspace')}</p>
        <label>
          {t('first.source')}
          <select
            value={kind}
            onChange={(event) => setKind(event.target.value as Kind)}
          >
            {Object.entries(connectors).map(([value, name]) => (
              <option key={value} value={value}>
                {name}
              </option>
            ))}
          </select>
        </label>
        <label>
          {t('local.serviceAddress')}
          <input
            type="url"
            placeholder={'https://' + kind + '.example.org'}
            spellCheck={false}
            autoComplete="off"
            value={address}
            onChange={(event) => setAddress(event.target.value)}
          />
        </label>
        {address && !origin && <p role="alert">{t('local.addressHelp')}</p>}
        <button
          className="primary"
          disabled={!origin}
          onClick={() => {
            if (!origin) return
            download(
              'sources.env',
              new Blob([sourceTemplate(kind, origin)], { type: 'text/plain' }),
            )
          }}
        >
          <Download /> {t('local.template')}
        </button>
        <ol>
          <li>{t('local.placeTemplate')}</li>
          <li>{t('local.fillTemplate')}</li>
          <li>{t('local.restart')}</li>
        </ol>
        <p className="note">{t('local.assignReaders')}</p>
      </div>
    </Dialog>
  )
}
