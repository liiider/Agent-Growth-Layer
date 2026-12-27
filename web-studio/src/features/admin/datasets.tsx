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
        <strong>{manual ? '数据集 ID' : '可读数据集'}</strong>
        <button
          type="button"
          className="text-action"
          onClick={() => {
            setManual(!manual)
            changePage(1)
          }}
        >
          {manual ? '返回列表' : '手动填写 ID'}
        </button>
      </div>
      {manual ? (
        <input
          aria-label="数据集 ID"
          value={scope}
          required
          maxLength={200}
          onChange={(event) => select(event.target.value)}
        />
      ) : (
        <>
          <select
            required
            aria-label="可读数据集"
            value={scope}
            onChange={(event) => select(event.target.value)}
          >
            <option value="">
              {result?.items.length
                ? '选择一个数据集'
                : error
                  ? '读取失败'
                  : result
                    ? '没有可读的数据集'
                    : '正在读取…'}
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
                上一页
              </button>
              <small>第 {page} 页</small>
              <button
                type="button"
                disabled={!result?.more}
                onClick={() => changePage(page + 1)}
              >
                下一页
                <ChevronRight />
              </button>
            </div>
          )}
        </>
      )}
    </div>
  )
}
