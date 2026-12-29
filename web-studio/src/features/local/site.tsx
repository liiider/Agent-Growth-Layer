import { useTranslation } from 'react-i18next'

export function ReaderSite({
  address,
  change,
  disabled,
}: {
  address: string
  change: (address: string) => void
  disabled: boolean
}) {
  const { t } = useTranslation()
  return (
    <section className="local-site">
      <label>
        {t('local.address')}
        <input
          type="url"
          autoComplete="off"
          required
          spellCheck={false}
          disabled={disabled}
          placeholder="https://studio.example.org"
          maxLength={265}
          value={address}
          onChange={(event) => change(event.target.value)}
        />
      </label>
      <small>{t('local.siteHelp')}</small>
      <details>
        <summary>{t('local.siteGuide')}</summary>
        <p>{t('local.proxy')}</p>
        <code>tailscale serve --https=8443 http://127.0.0.1:8767</code>
        <small>{t('local.tailscale')}</small>
      </details>
    </section>
  )
}
