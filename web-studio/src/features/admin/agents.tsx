import { useTranslation } from 'react-i18next'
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
  const { t } = useTranslation()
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
      <Heading title={t('nav.agents')} intro={t('agents.intro')}>
        <button className="primary" onClick={() => edit('')}>
          <Plus />
          {t('agents.connect')}
        </button>
      </Heading>
      <section className="panel">
        <div className="toolbar">
          <SearchBox
            placeholder={t('agents.search')}
            value={query}
            onChange={setQuery}
          />
        </div>
        {!matches.length ? (
          <Empty>{query ? t('agents.noResults') : t('agents.empty')}</Empty>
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
          <h2 className="section-title">{t('agents.manage')}</h2>
          <section className="panel">
            {sources.map(([name, feed]) => (
              <div className="line" key={name}>
                <div>
                  <strong>{name}</strong>
                  <small>
                    {connectors[feed.kind]} · {feed.agents.length}{' '}
                    {t('agents.count')}
                  </small>
                </div>
                <button onClick={() => edit(name)}>
                  <Link2 />
                  {t('agents.edit')}
                </button>
              </div>
            ))}
          </section>
        </>
      )}
    </>
  )
}
