import { useTranslation } from 'react-i18next'
import { useState } from 'react'
import {
  Copy,
  Download,
  ExternalLink,
  MessageSquareText,
  Share2,
} from 'lucide-react'
import project from '../../../pyproject.toml?raw'
import { Dialog } from './ui'
import './feedback.css'

const version = project.match(/^version = "([^"]+)"/m)?.[1]
const screens = {
  demo: 'feedback.demo',
  practice: 'feedback.practice',
  personal: 'feedback.personal',
  deploy: 'feedback.deploy',
  login: 'feedback.login',
  sources: 'nav.sources',
  members: 'nav.members',
  agents: 'nav.agents',
  shared: 'nav.shared',
  catalog: 'nav.catalog',
}
const topics = [
  'feedback.issue',
  'feedback.help',
  'feedback.suggestion',
  'feedback.done',
] as const

// Only fixed choices and the build version may enter a public URL.
export function Feedback({ screen }: { screen: keyof typeof screens }) {
  const { t } = useTranslation()
  const [open, setOpen] = useState(false)
  const [comment, setComment] = useState('')
  const [notice, setNotice] = useState('')
  const [topic, setTopic] = useState<string>(topics[0])
  const shareable = typeof navigator.share === 'function'
  const title = t('feedback.trial') + t(screens[screen]) + ' · ' + t(topic)
  const summary =
    'AGL Studio ' + version + ' · ' + t(screens[screen]) + ' · ' + t(topic)
  const body = [
    summary,
    '',
    t('feedback.goal'),
    '',
    t('feedback.result'),
    '',
    t('feedback.comment'),
  ].join('\n')
  const note = comment.trim() ? summary + '\n\n' + comment.trim() : body
  async function send(share: boolean) {
    setNotice('')
    try {
      if (share) await navigator.share({ title, text: note })
      else {
        await navigator.clipboard.writeText(note)
        setNotice(t('feedback.copied'))
      }
    } catch (error) {
      if (error instanceof DOMException && error.name === 'AbortError') return
      setNotice(t('feedback.blocked'))
    }
  }
  const url =
    'https://github.com/liiider/Agent-Growth-Layer/issues/new?' +
    new URLSearchParams({ title, body })
  return (
    <>
      <button
        className="text-action feedback-link"
        type="button"
        onClick={() => setOpen(true)}
      >
        <MessageSquareText size={16} />
        {t('feedback.feedback')}
      </button>
      {open && (
        <Dialog
          title={t('feedback.feedback')}
          onClose={() => {
            setOpen(false)
            setComment('')
            setNotice('')
          }}
        >
          <div
            className="form-body feedback-form"
            onChange={() => setNotice('')}
          >
            <div>
              <strong>{t(screens[screen])}</strong>
              <small>AGL Studio · {version}</small>
            </div>
            <label>
              {t('feedback.type')}
              <select
                value={topic}
                onChange={(event) =>
                  setTopic(topics[event.target.selectedIndex])
                }
              >
                {topics.map((item) => (
                  <option key={item} value={item}>
                    {t(item)}
                  </option>
                ))}
              </select>
            </label>
            <p>{t('feedback.instructions')}</p>
            <label>
              {t('feedback.yours')}
              <textarea
                maxLength={1600}
                rows={3}
                value={comment}
                spellCheck={false}
                onChange={(event) => setComment(event.target.value)}
                placeholder={t('feedback.prompt')}
              />
            </label>
            <div className="feedback-actions">
              <button className="primary" onClick={() => void send(false)}>
                <Copy />
                {t('feedback.copy')}
              </button>
              {shareable && (
                <button onClick={() => void send(true)}>
                  <Share2 />
                  {t('feedback.share')}
                </button>
              )}
              <a
                download="agl-feedback.txt"
                href={
                  'data:text/plain;charset=utf-8,' + encodeURIComponent(note)
                }
              >
                <Download size={15} />
                {t('feedback.download')}
              </a>
            </div>
            {notice && <small role="status">{notice}</small>}
            <div className="note">{t('feedback.privacy')}</div>
            <a href={url} target="_blank" rel="noopener noreferrer">
              {t('feedback.open')} <ExternalLink size={15} />
            </a>
          </div>
        </Dialog>
      )}
    </>
  )
}
