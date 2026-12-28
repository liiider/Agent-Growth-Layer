import i18n from '../i18n'
import { ApiError } from '../shared/api'
import type {
  AccessChange,
  Detail,
  Item,
  NewMember,
  NewSource,
  Source,
  SyncStatus,
  Workspace,
} from '../shared/api'
import type { WorkspaceClient } from '../shared/client'
import { examples, library, sampleWorkspace } from './sample'

// One tab owns one sample. No tokens, HTTP transport, browser storage or real source URLs.
export class SampleClient implements WorkspaceClient {
  readonly data: Workspace
  member = 'alice'
  published?: number
  private readonly start = Date.now() - 3600000
  private readonly modes = new Map<string, SyncStatus['mode']>()
  private readonly synced = new Map<string, number>()

  constructor(
    readonly empty: boolean,
    private readonly changed: () => void,
  ) {
    this.data = sampleWorkspace(empty)
  }

  private admin(revision?: string) {
    if (this.member !== 'alice') throw new ApiError('forbidden')
    if (revision && revision !== this.data.revision)
      throw new ApiError('conflict')
  }

  private commit() {
    this.data.revision = String(Number(this.data.revision) + 1)
    this.changed()
  }

  async workspace() {
    this.admin()
    const workspace = structuredClone(this.data)
    workspace.name = i18n.t('guide.store')
    workspace.coverage.ragflow = i18n.t('sample.coverage')
    workspace.coverage.mem0 = i18n.t('sample.memories')
    return workspace
  }

  async datasets(name: string) {
    this.admin()
    if (
      !this.data.links.some(
        (link) => link.name === name && link.kind === 'ragflow',
      )
    )
      throw new ApiError('forbidden')
    const linked = Object.values(this.data.sources)
    return {
      items: library
        .filter(
          (item) =>
            !linked.some(
              (feed) => feed.kind === 'ragflow' && feed.scope === item.id,
            ),
        )
        .map((item) => ({ ...item, name: i18n.t(item.name) })),
      more: false,
    }
  }

  private mode(name: string) {
    return this.modes.get(name) ?? 'active'
  }

  private records(name: string, feed: Source) {
    return examples(name, feed, this.start, this.published)
  }

  get policy() {
    return Object.entries(this.data.sources).find(
      ([, feed]) => feed.scope === 'policies' && feed.kind === 'ragflow',
    )
  }

  get policyActive() {
    return !!this.policy && this.mode(this.policy[0]) === 'active'
  }

  get canPublish() {
    return this.policyActive && !this.published
  }

  publish() {
    this.admin()
    if (!this.canPublish || !this.policy) return
    this.published = Date.now()
    this.synced.set(this.policy[0], this.published)
    this.changed()
  }

  async status() {
    this.admin()
    return Object.fromEntries(
      Object.entries(this.data.sources).map(([name, feed]) => {
        const mode = this.mode(name)
        const count = this.records(name, feed).length
        return [
          name,
          {
            mode,
            running: false,
            remaining: 0,
            stored: count,
            available: mode === 'active' ? count : 0,
            last_success: new Date(
              this.synced.get(name) ?? this.start,
            ).toISOString(),
          },
        ]
      }),
    )
  }

  async addSource(input: NewSource) {
    this.admin(input.revision)
    const link = this.data.links.find((item) => item.name === input.link)
    const sources = Object.values(this.data.sources)
    if (
      !link ||
      (link.kind === 'ragflow' &&
        !library.some((item) => item.id === input.scope))
    )
      throw new ApiError('invalid')
    if (
      Object.hasOwn(this.data.sources, input.name) ||
      sources.some(
        (feed) =>
          feed.credential_env === link.credential_env ||
          (feed.kind === link.kind && feed.scope === input.scope),
      )
    )
      throw new ApiError('conflict')
    const { scope, retention, agents, readers } = input
    this.data.sources[input.name] = {
      kind: link.kind,
      url: link.url,
      credential_env: link.credential_env,
      options: link.readers,
      scope,
      retention,
      readers,
      agents,
      app: null,
      since: null,
    }
    this.synced.set(input.name, Date.now())
    this.commit()
  }

  private source(name: string) {
    if (!Object.hasOwn(this.data.sources, name))
      throw new ApiError('not_visible')
    return this.data.sources[name]
  }

  async updateAccess(name: string, access: AccessChange) {
    this.admin(access.revision)
    this.data.sources[name] = {
      ...this.source(name),
      readers: access.readers,
      agents: access.agents,
    }
    this.commit()
  }

  async control(name: string, action: 'pause' | 'resume' | 'disable' | 'sync') {
    this.admin()
    this.source(name)
    if (action === 'pause' || action === 'disable') {
      this.modes.set(name, action === 'pause' ? 'paused' : 'disabled')
    } else {
      this.modes.set(name, 'active')
      this.synced.set(name, Date.now())
    }
    this.changed()
  }

  async addMember({ name, user, revision }: NewMember) {
    this.admin(revision)
    if (
      ![name, user].every((id) =>
        /^[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,127}$/.test(id),
      )
    )
      throw new ApiError('invalid')
    if (
      Object.hasOwn(this.data.members, name) ||
      Object.values(this.data.members).includes(user)
    )
      throw new ApiError('conflict')
    this.data.members = { ...this.data.members, [name]: user }
    this.commit()
  }

  async removeMember(name: string, revision: string) {
    this.admin(revision)
    if (name === 'alice') throw new ApiError('forbidden')
    delete this.data.members[name]
    for (const source of Object.values(this.data.sources))
      delete source.readers[name]
    this.commit()
  }

  private visible(): Detail[] {
    return Object.entries(this.data.sources).flatMap(([name, feed]) =>
      this.mode(name) === 'active' && Object.hasOwn(feed.readers, this.member)
        ? this.records(name, feed)
        : [],
    )
  }

  async inbox() {
    const items: Item[] = this.visible().map((record) => {
      const {
        source,
        kind,
        key,
        object_id,
        original,
        agents,
        received_at,
        updated_at,
        version,
        retention,
      } = record
      return {
        source,
        kind,
        key,
        object_id,
        original,
        agents,
        received_at,
        updated_at,
        version,
        retention,
      }
    })
    return { items, partial: false }
  }

  async record(name: string, key: string, agent: string) {
    const detail = this.visible().find(
      (item) =>
        item.source === name &&
        item.key === key &&
        (!agent || item.agents.includes(agent)),
    )
    if (!detail) throw new ApiError('not_visible')
    return detail
  }
}
