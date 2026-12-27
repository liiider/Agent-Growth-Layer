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
export type Link = Endpoint & {
  name: string
  readers: string[]
  admin_reader: string | null
}
export type Access = { readers: Record<string, string>; agents: string[] }
export type Source = Endpoint &
  Access & {
    options: string[]
    scope: string
    app: string | null
    since: string | null
    retention: 'sealed' | 'reference'
  }

export type AccessChange = Access & { revision: string }
export type NewSource = AccessChange &
  Pick<Source, 'scope' | 'app' | 'since' | 'retention'> & {
    name: string
    link: string
  }
export type NewMember = { name: string; user: string; revision: string }
export type Datasets = { items: { id: string; name: string }[]; more: boolean }

export type Workspace = {
  sample?: boolean
  revision: string
  name: string
  admin_user: string
  endpoint: string
  account: string
  collector_ready: boolean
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
  source_forbidden: '当前读取身份无权列出数据集，请核对 RAGFlow 授权。',
  source_credentials: 'RAGFlow 读取凭据无效，请联系运维更新。',
  source_unavailable: '无法连接到 RAGFlow，请核对已登记的地址与网络。',
  source_format: '无法识别数据集列表，请核对 RAGFlow 接口版本。',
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

export function message(error: unknown) {
  return error instanceof ApiError ? error.message : errors.unavailable
}

export function timestamp(value?: string | null) {
  return value
    ? new Date(value).toLocaleString('zh-CN', { hour12: false })
    : '暂无记录'
}
