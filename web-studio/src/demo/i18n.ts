import i18n from '../i18n'
import en from './locales/en'
import zh from './locales/zh-CN'

// Keep sample documents and personal-workspace copy out of the production app.
i18n.addResourceBundle('en', 'translation', en, true)
i18n.addResourceBundle('zh-CN', 'translation', zh, true)
