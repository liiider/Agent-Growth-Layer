import i18n from 'i18next'
import { initReactI18next } from 'react-i18next'
import en from './locales/en'
import zh from './locales/zh-CN'

const requested = new URLSearchParams(window.location.search).get('lang')
const locale =
  requested === 'en' || requested === 'zh-CN'
    ? requested
    : navigator.language.startsWith('zh')
      ? 'zh-CN'
      : 'en'

i18n.on('languageChanged', (language) => {
  document.documentElement.lang = language
})
void i18n.use(initReactI18next).init({
  lng: locale,
  fallbackLng: 'zh-CN',
  supportedLngs: ['zh-CN', 'en'],
  resources: { en: { translation: en }, 'zh-CN': { translation: zh } },
  interpolation: { escapeValue: false },
  initAsync: false,
  returnNull: false,
})

export default i18n
