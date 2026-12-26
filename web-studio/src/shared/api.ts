export type Session = {
  workspace: string
  member: string
  server: string
  admin: boolean
}

export const connectors = {
  ragflow: 'RAGFlow',
  mem0: 'Mem0',
  dify: 'Dify',
  langfuse: 'Langfuse',
}

export type Kind = keyof typeof connectors
type Endpoint = { url: string; kind: Kind; credential_env: string }
export type Link = Endpoint & { name: string; readers: string[] }
export type Access = { readers: Record<string, string>; agents: string[] }
export type Source = Endpoint &
  Access & {
    options: string[]
    scope: string
    app: string | null
    since: string | null
    retention: 'sealed' | 'reference'
  }

export type Workspace = {
  revision: string
  name: string
  admin_user: string
  directory: string
  interval: number
  members: Record<string, string>
  links: Link[]
  sources: Record<string, Source>
  coverage: Record<Kind, string>
}

export type SyncStatus = {
  mode?: 'active' | 'paused' | 'disabled'
  last_success?: string
  error?: string
  action?: string
  stored?: number
  available?: number
  remaining?: string | number
  confirmed?: number
  limited?: boolean
  running: boolean
}

export type StatusMap = Record<string, SyncStatus>
export type Item = {
  source: string
  kind: string
  key: string
  object_id: string
  original: string
  agents: string[]
  received_at: string
  updated_at: string | null
  version: number
  retention: string
}

export type Inbox = { items: Item[]; partial: boolean }
export type Detail = Item & {
  content: Record<string, unknown> | null
  history: { version: number; updated_at: string | null; received_at: string }[]
}

const errors: Record<string, string> = {
  invalid: '请检查输入格式、重复的来源范围或凭据引用。',
  forbidden: '当前身份无权访问，请核对工作区和目录授权。',
  credentials: '登录已失效或个人密钥有误，请重新登录。',
  not_visible: '无法查看这条记录，请重新加载目录并核对来源权限。',
  conflict: '配置已变化或代号重复，请刷新后重新编辑。',
  rate_limited: '请求过于频繁，请稍后重试。',
  unavailable: '暂时无法连接工作区，请检查服务后重试。',
}

export class ApiError extends Error {
  constructor(readonly code: string) {
    super(errors[code] ?? errors.unavailable)
  }
}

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
  if (response.status === 401 && path !== 'session') {
    window.dispatchEvent(new Event('session-expired'))
  }
  const body = await response.json()
  if (!response.ok || body.status !== 'ok') {
    throw new ApiError(body.error?.code ?? 'unavailable')
  }
  return body.result
}

export function message(error: unknown) {
  return error instanceof ApiError ? error.message : errors.unavailable
}

export function timestamp(value?: string | null) {
  return value
    ? new Date(value).toLocaleString('zh-CN', { hour12: false })
    : '暂无记录'
}
