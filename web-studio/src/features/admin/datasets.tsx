import { useTranslation } from 'react-i18next'
import { useEffect, useState } from 'react'
import { ChevronLeft, ChevronRight } from 'lucide-react'
import { message } from '../../shared/api'
import type { Datasets } from '../../shared/api'
import { useClient } from '../../shared/client'
import { ErrorNote } from '../../shared/ui'

type PickerProps = {
  link: string
  scope: string
  page: number
  manual: boolean
  setManual: (value: boolean) => void
  select: (id: string) => void
  turn: (page: number) => void
}

export function DatasetPicker({
  link,
  scope,
  page,
  select,
  turn,
  manual,
  setManual,
}: PickerProps) {
  const { t } = useTranslation()
  const client = useClient()
  const [result, setResult] = useState<Datasets>()
  const [error, setError] = useState('')

  useEffect(() => {
    if (manual) return
    const abort = new AbortController()
    setError('')
    setResult(undefined)
    client
      .datasets(link, page, abort.signal)
      .then((data) => {
        if (!abort.signal.aborted) setResult(data)
      })
      .catch((err) => {
        if (!abort.signal.aborted) setError(message(err))
      })
    return () => abort.abort()
  }, [client, link, page, manual])

  function changePage(next: number) {
    select('')
    turn(next)
  }
  return (
    <div>
      <div className="picker-heading">
        <strong>{manual ? t('datasets.id') : t('datasets.available')}</strong>
        <button
          type="button"
          className="text-action"
          onClick={() => {
            setManual(!manual)
            changePage(1)
          }}
        >
          {manual ? t('datasets.back') : t('datasets.manual')}
        </button>
      </div>
      {manual ? (
        <input
          aria-label={t('datasets.id')}
          value={scope}
          required
          maxLength={200}
          onChange={(event) => select(event.target.value)}
        />
      ) : (
        <>
          <select
            required
            aria-label={t('datasets.available')}
            value={scope}
            onChange={(event) => select(event.target.value)}
          >
            <option value="">
              {result?.items.length
                ? t('datasets.choose')
                : error
                  ? t('datasets.failed')
                  : result
                    ? t('datasets.empty')
                    : t('common.loading')}
            </option>
            {result?.items.map((item) => (
              <option key={item.id} value={item.id}>
                {item.name} · {item.id}
              </option>
            ))}
          </select>
          <ErrorNote text={error} />
          {(page > 1 || result?.more) && (
            <div className="inline">
              <button
                type="button"
                disabled={page === 1}
                onClick={() => changePage(page - 1)}
              >
                <ChevronLeft />
                {t('shared.previous')}
              </button>
              <small>{t('datasets.page', { page })}</small>
              <button
                type="button"
                disabled={!result?.more}
                onClick={() => changePage(page + 1)}
              >
                {t('shared.next')}
                <ChevronRight />
              </button>
            </div>
          )}
        </>
      )}
    </div>
  )
}
