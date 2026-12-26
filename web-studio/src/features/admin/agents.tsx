import { useState } from 'react'
import { Bot, Link2, Plus } from 'lucide-react'
import { connectors } from '../../shared/api'
import type { Workspace } from '../../shared/api'
import { Empty, Heading, SearchBox } from '../../shared/ui'

export function Agents({
  data,
  edit,
}: {
  data: Workspace
  edit: (name: string) => void
}) {
  const [query, setQuery] = useState('')
  const sources = Object.entries(data.sources)
  const agents = Array.from(
    new Set(sources.flatMap(([, feed]) => feed.agents)),
  ).sort()
  const matches = agents.filter((agent) =>
    agent.includes(query.trim().toLowerCase()),
  )
  return (
    <>
      <Heading
        title="Agent 关联"
        intro="按来源维护关联。多个 Agent 共用同一份同步进度和修订历史。"
      >
        <button className="primary" onClick={() => edit('')}>
          <Plus />
          接入来源
        </button>
      </Heading>
      <section className="panel">
        <div className="toolbar">
          <SearchBox
            placeholder="搜索 Agent 代号"
            value={query}
            onChange={setQuery}
          />
        </div>
        {!matches.length ? (
          <Empty>
            {query
              ? '未找到匹配的 Agent'
              : '暂无关联。选择下方来源即可添加 Agent。'}
          </Empty>
        ) : (
          matches.map((agent) => (
            <div className="line" key={agent}>
              <div className="entity">
                <span className="kind dify">
                  <Bot />
                </span>
                <strong>{agent}</strong>
              </div>
              <div className="tags">
                {sources
                  .filter(([, feed]) => feed.agents.includes(agent))
                  .map(([name]) => (
                    <button
                      className="chip"
                      key={name}
                      onClick={() => edit(name)}
                    >
                      {name}
                      <Link2 />
                    </button>
                  ))}
              </div>
            </div>
          ))
        )}
      </section>
      {sources.length > 0 && (
        <>
          <h2 className="section-title">按来源调整关联</h2>
          <section className="panel">
            {sources.map(([name, feed]) => (
              <div className="line" key={name}>
                <div>
                  <strong>{name}</strong>
                  <small>
                    {connectors[feed.kind]} · {feed.agents.length} 个 Agent
                  </small>
                </div>
                <button onClick={() => edit(name)}>
                  <Link2 />
                  管理关联
                </button>
              </div>
            ))}
          </section>
        </>
      )}
    </>
  )
}
