/** Languages with a catalog, and the choice stored in this browser. */

type Catalog = Record<string, string>

type Language = {
  /** Name of the language in that language. */
  name: string
  load: () => Promise<{ default: Catalog }>
}

export const SOURCE_LANGUAGE = 'en'

// Adding a language: create its catalog file and list it here.
const CATALOGS: Record<string, Language> = {
  'zh-CN': { name: '简体中文', load: () => import('./catalogs/zh-CN.json') },
}

const STORAGE_KEY = 'nutify.language'

export const LANGUAGE_OPTIONS = [
  { value: 'system', name: 'Browser language' },
  { value: SOURCE_LANGUAGE, name: 'English' },
  ...Object.entries(CATALOGS).map(([value, language]) => ({ value, name: language.name })),
]

export function getLanguagePreference(): string {
  try {
    const stored = window.localStorage.getItem(STORAGE_KEY)
    return LANGUAGE_OPTIONS.some((option) => option.value === stored) ? String(stored) : 'system'
  } catch {
    return 'system'
  }
}

/** Texts are translated while pages render, so a reload applies the new choice everywhere. */
export function setLanguagePreference(value: string): void {
  window.localStorage.setItem(STORAGE_KEY, value)
  window.location.reload()
}

function matchBrowserLanguage(): string {
  for (const tag of navigator.languages) {
    const locale = new Intl.Locale(tag)
    if (locale.language === SOURCE_LANGUAGE) {
      return SOURCE_LANGUAGE
    }
    const script = locale.maximize().script
    const match = Object.keys(CATALOGS).find((code) => {
      const candidate = new Intl.Locale(code)
      return candidate.language === locale.language && candidate.maximize().script === script
    })
    if (match) {
      return match
    }
  }
  return SOURCE_LANGUAGE
}

export function getActiveLanguage(): string {
  const preference = getLanguagePreference()
  return preference === 'system' ? matchBrowserLanguage() : preference
}

export async function fetchCatalog(language: string): Promise<Catalog> {
  const entry = CATALOGS[language]
  return entry ? (await entry.load()).default : {}
}
