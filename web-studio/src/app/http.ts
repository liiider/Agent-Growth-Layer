import { ApiError } from '../shared/api'
import type { WorkspaceClient } from '../shared/client'

export async function request<T>(
  path: string,
  method = 'GET',
  data?: unknown,
  signal?: AbortSignal,
): Promise<T> {
  const response = await fetch('/api/v1/' + path, {
    method,
    headers: { 'Content-Type': 'application/json', 'X-AGL-Request': 'studio' },
    body: data === undefined ? undefined : JSON.stringify(data),
    signal,
  })
  if (
    response.status === 401 &&
    !['session', 'local/join', 'local/open'].includes(path)
  ) {
    window.dispatchEvent(new Event('session-expired'))
  }
  const body = await response.json()
  if (!response.ok || body.status !== 'ok') {
    throw new ApiError(body.error?.code ?? 'unavailable')
  }
  return body.result
}

export const http: WorkspaceClient = {
  shared: {
    list: (path, offset, signal) =>
      request('shared/list', 'POST', { path, offset }, signal),
    open: (path, signal) => request('shared/open', 'POST', { path }, signal),
  },
  workspace: (signal) => request('admin/workspace', 'GET', undefined, signal),
  status: (signal) => request('admin/status', 'GET', undefined, signal),
  datasets: (link, page, signal) =>
    request(
      'admin/links/' + link + '/datasets?page=' + page,
      'GET',
      undefined,
      signal,
    ),
  addSource: (source) => request('admin/sources', 'POST', source),
  updateAccess: (name, access) =>
    request('admin/sources/' + name, 'PUT', access),
  control: (name, action) =>
    request('admin/sources/' + name + '/' + action, 'POST'),
  addMember: (member) => request('admin/members', 'POST', member),
  removeMember: (name, revision) =>
    request(
      'admin/members/' + encodeURIComponent(name) + '?revision=' + revision,
      'DELETE',
    ),
  inbox(signal, { source, agent }) {
    const query = new URLSearchParams()
    if (source) query.set('source', source)
    if (agent) query.set('agent', agent)
    return request(
      'inbox' + (query.size ? '?' + query : ''),
      'GET',
      undefined,
      signal,
    )
  },
  record(source, key, agent, signal) {
    const query = new URLSearchParams({ source, key })
    if (agent) query.set('agent', agent)
    return request('record?' + query, 'GET', undefined, signal)
  },
}
