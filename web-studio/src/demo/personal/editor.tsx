import { useTranslation } from 'react-i18next'
import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { ArrowRight, Copy, FilePenLine, Link2, Send, Users } from 'lucide-react'
import { Handoff } from './handoff'
import { Rehearsal } from './rehearsal'
import { ErrorNote } from '../../shared/ui'
import { timestamp } from '../../shared/api'
import { addEntries, inputMessage, latest, parseAgents } from './library'
import type { Change, Material } from './library'

export function Editor({
  records,
  item,
  save,
}: {
  records: Material[]
  item?: Material
  save: (change: Change) => void
}) {
  const { t } = useTranslation()
  const [title, setTitle] = useState(item?.title ?? '')
  const [body, setBody] = useState(item ? latest(item).text : '')
  const [error, setError] = useState('')
  function submit(event: FormEvent) {
    event.preventDefault()
    const name = title.trim() || body.trim().split(/\r?\n/, 1)[0].slice(0, 48)
    try {
      save(
        addEntries(
          records,
          [{ source: item?.source ?? 'note', title: name, text: body }],
          !!item,
        ),
      )
    } catch (err) {
      setError(inputMessage(err))
    }
  }
  return (
    <form className="local-editor" onSubmit={submit} autoComplete="off">
      {item ? (
        <p>{t('personal.editing', { title: item.title })}</p>
      ) : (
        <label>
          {t('personal.title')} <span>{t('personal.optional')}</span>
          <input
            maxLength={255}
            value={title}
            onChange={(event) => setTitle(event.target.value)}
            placeholder={t('personal.titleHint')}
          />
        </label>
      )}
      <label>
        {t('personal.body')}
        <textarea
          required
          rows={item ? 10 : 5}
          spellCheck={false}
          placeholder={t('personal.pasteHint')}
          value={body}
          onChange={(event) => setBody(event.target.value)}
        />
      </label>
      <ErrorNote text={error} />
      <button
        className="primary"
        disabled={!body.trim() || (!!item && latest(item).text === body)}
      >
        {item ? t('personal.saveVersion') : t('personal.add')} <ArrowRight />
      </button>
    </form>
  )
}

function Body({ text, query }: { text: string; query: string }) {
  const box = useRef<HTMLPreElement>(null)
  const mark = useRef<HTMLElement>(null)
  const term = query.trim().toLowerCase()
  const index = term ? text.toLowerCase().indexOf(term) : -1
  useEffect(() => {
    const parent = box.current
    const hit = mark.current
    if (!parent) return
    parent.scrollTop = hit
      ? hit.getBoundingClientRect().top -
        parent.getBoundingClientRect().top +
        parent.scrollTop -
        parent.clientHeight / 3
      : 0
  }, [term, text])
  return (
    <pre ref={box} tabIndex={0}>
      {index < 0 ? (
        text
      ) : (
        <>
          {text.slice(0, index)}
          <mark ref={mark}>{text.slice(index, index + term.length)}</mark>
          {text.slice(index + term.length)}
        </>
      )}
    </pre>
  )
}

export function Reader({
  item,
  query,
  edit,
  remove,
  associate,
  visible,
  agent,
  prepare,
}: {
  item: Material
  query: string
  edit?: () => void
  remove?: () => void
  associate: (agents: string[]) => void
  visible: Material[]
  agent: string
  prepare: (items: Material[], name: string) => void
}) {
  const { t } = useTranslation()
  const [dialog, setDialog] = useState<'handoff' | 'rehearsal'>()
  const [version, setVersion] = useState(item.history.length)
  const [agents, setAgents] = useState(item.agents.join(', '))
  const [notice, setNotice] = useState('')
  const [error, setError] = useState('')
  const current = item.history[version - 1]
  const historical = version !== item.history.length

  async function copy() {
    try {
      await navigator.clipboard.writeText(current.text)
      setNotice(t('personal.copied', { number: version }))
    } catch {
      setNotice(t('personal.blocked'))
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault()
    try {
      const names = parseAgents(agents)
      associate(names)
      setAgents(names.join(', '))
      setError('')
    } catch (err) {
      setError(inputMessage(err))
    }
  }

  return (
    <article className="local-reader">
      <header>
        <div>
          <h2>{item.title}</h2>
          <small>
            {item.source === 'file' ? t('personal.file') : t('personal.text')}{' '}
            {t('personal.recorded')}{' '}
            {timestamp(new Date(current.received).toISOString())}
          </small>
        </div>
        <select
          aria-label={t('personal.versions')}
          value={version}
          onChange={(event) => {
            setVersion(Number(event.target.value))
            setNotice('')
          }}
        >
          {item.history
            .map((_, index) => (
              <option key={index} value={index + 1}>
                {t('catalog.version', { number: index + 1 })}
                {index === item.history.length - 1 ? t('personal.latest') : ''}
              </option>
            ))
            .reverse()}
        </select>
      </header>
      {historical && (
        <div className="note">
          {t('personal.earlier')}
          <button
            className="text-action"
            onClick={() => {
              setVersion(item.history.length)
              setNotice('')
            }}
          >
            {t('personal.back')}
          </button>
        </div>
      )}
      <Body text={current.text} query={historical ? '' : query} />
      <div className="local-actions">
        {!historical && (
          <>
            <button className="primary" onClick={() => setDialog('handoff')}>
              <Send />
              {t('handoff.start')}
            </button>
            <button onClick={() => setDialog('rehearsal')}>
              <Users />
              {t('rehearsal.start')}
            </button>
          </>
        )}
        <button onClick={copy}>
          <Copy />
          {t('personal.copy')}
        </button>
        {!historical && edit && (
          <button onClick={edit}>
            <FilePenLine />
            {t('personal.revise')}
          </button>
        )}
        {!historical && remove && (
          <button className="text-action remove-copy" onClick={remove}>
            {t('personal.remove')}
          </button>
        )}
      </div>
      {notice && <small role="status">{notice}</small>}
      <form className="association" onSubmit={submit} autoComplete="off">
        <label htmlFor="local-agents">
          <Link2 size={17} />
          {t('personal.link')}
        </label>
        <div className="inline">
          <input
            id="local-agents"
            placeholder={t('personal.agentHint')}
            value={agents}
            maxLength={1600}
            onChange={(event) => setAgents(event.target.value)}
          />
          <button disabled={agents === item.agents.join(', ')}>
            {t('personal.saveAgents')}
          </button>
        </div>
        <small>{t('personal.linkHelp')}</small>
        <ErrorNote text={error} />
      </form>
      {dialog === 'handoff' && (
        <Handoff
          item={item}
          visible={visible}
          recipient={agent}
          prepare={prepare}
          close={() => setDialog(undefined)}
        />
      )}
      {dialog === 'rehearsal' && (
        <Rehearsal item={item} close={() => setDialog(undefined)} />
      )}
    </article>
  )
}
