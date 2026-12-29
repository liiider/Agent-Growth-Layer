import { useEffect, useState } from 'react'
import { request } from '../../app/http'
import { message } from '../../shared/api'

export type Audience = {
  readers: string[]
  pending: string[]
  revision: string
  site: string
}

export function useAudience() {
  const [audience, setAudience] = useState<Audience>()
  const [failure, setFailure] = useState('')

  async function reload(signal?: AbortSignal) {
    const data = await request<Audience>(
      'local/readers',
      'GET',
      undefined,
      signal,
    )
    setAudience(data)
    setFailure('')
    return data
  }

  useEffect(() => {
    const abort = new AbortController()
    reload(abort.signal).catch((err) => {
      if (!abort.signal.aborted) setFailure(message(err))
    })
    return () => abort.abort()
  }, [])

  return { audience, reload, failure }
}
