import { Link2 } from 'lucide-react'
import { useState } from 'react'
import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'

export function ShareActions({
  link,
  label,
  scope,
  copied,
  children,
}: {
  link: string
  label: string
  scope: string
  copied: string
  children: ReactNode
}) {
  const { t } = useTranslation()
  const [result, setResult] = useState<'copied' | 'manual'>()
  async function copy() {
    try {
      await navigator.clipboard.writeText(link)
      setResult('copied')
    } catch {
      setResult('manual')
    }
  }
  return (
    <>
      <div className="inline">
        <button type="button" onClick={() => void copy()}>
          <Link2 />
          {label}
        </button>
        {children}
      </div>
      <small>{scope}</small>
      {result && (
        <p role="status">{result === 'copied' ? copied : t('local.manual')}</p>
      )}
      {result === 'manual' && (
        <input
          aria-label={label}
          readOnly
          value={link}
          onFocus={(event) => event.target.select()}
        />
      )}
    </>
  )
}
