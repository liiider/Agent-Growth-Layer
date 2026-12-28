import { useTranslation } from 'react-i18next'
import { useEffect, useRef } from 'react'
import { AlertCircle, Inbox, LoaderCircle, Search, X } from 'lucide-react'
import type { ReactNode } from 'react'

export function Brand() {
  return (
    <div className="brand">
      <svg width="36" height="36" viewBox="0 0 36 36" aria-hidden="true">
        <rect width="36" height="36" rx="10" fill="currentColor" />
        <path d="m6 13 12-6 12 6-12 6z" fill="white" />
        <path
          d="m6 18 12 6 12-6M6 23l12 6 12-6"
          stroke="white"
          strokeWidth="2.4"
          fill="none"
        />
      </svg>
      <strong>
        AGL <span>Studio</span>
      </strong>
    </div>
  )
}

export function ErrorNote({ text }: { text: string }) {
  return text ? (
    <p role="alert" className="error">
      <AlertCircle size={17} />
      {text}
    </p>
  ) : null
}

export function Loading() {
  const { t } = useTranslation()
  return (
    <div role="status" className="loading">
      <LoaderCircle className="spin" />
      {t('common.loading')}
    </div>
  )
}

export function Empty({ children }: { children: ReactNode }) {
  return (
    <div className="empty">
      <Inbox size={32} />
      <div>{children}</div>
    </div>
  )
}

export function Heading({
  title,
  intro,
  children,
}: {
  title: string
  intro: string
  children?: ReactNode
}) {
  return (
    <header className="heading">
      <div>
        <h1>{title}</h1>
        <p>{intro}</p>
      </div>
      {children}
    </header>
  )
}

export function SearchBox({
  value,
  onChange,
  placeholder,
}: {
  value: string
  onChange: (value: string) => void
  placeholder: string
}) {
  return (
    <div className="search-box">
      <Search size={16} />
      <input
        type="search"
        value={value}
        placeholder={placeholder}
        aria-label={placeholder}
        onChange={(event) => onChange(event.target.value)}
      />
    </div>
  )
}

export function Dialog({
  title,
  children,
  onClose,
  wide,
}: {
  title: string
  children: ReactNode
  onClose: () => void
  wide?: boolean
}) {
  const { t } = useTranslation()
  const dialog = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const element = dialog.current!
    element.showModal()
    return () => element.close()
  }, [])
  return (
    <dialog
      ref={dialog}
      aria-label={title}
      className={wide ? 'wide' : ''}
      onCancel={onClose}
    >
      <div className="dialog-heading">
        <h2>{title}</h2>
        <button
          type="button"
          aria-label={t('common.close')}
          className="icon"
          onClick={onClose}
        >
          <X />
        </button>
      </div>
      {children}
    </dialog>
  )
}
