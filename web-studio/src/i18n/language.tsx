import { useTranslation } from 'react-i18next'
import { Languages } from 'lucide-react'

export function Language() {
  const { i18n } = useTranslation()
  const english = i18n.language === 'en'
  const target = english ? 'zh-CN' : 'en'

  function change() {
    void i18n.changeLanguage(target)
    if (location.protocol === 'file:') return
    const url = new URL(location.href)
    url.searchParams.set('lang', target)
    history.replaceState(history.state, '', url)
  }

  return (
    <button
      type="button"
      className="language"
      lang={target}
      aria-label={english ? '切换为中文' : 'Switch to English'}
      onClick={change}
    >
      <Languages />
      {english ? '中文' : 'EN'}
    </button>
  )
}
