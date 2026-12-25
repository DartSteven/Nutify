/**
 * Text translation. The English text itself is the catalog key, so missing
 * entries simply stay in English.
 *
 * Keys may contain {0}, {1}... for the parts that change, for example
 * "Updated {0} ago". The same marks give their position in the translation.
 */

import { fetchCatalog, getActiveLanguage } from './languages'

type Pattern = { expression: RegExp; text: string }

const CACHE_LIMIT = 2000

const texts = new Map<string, string>()
const patterns: Pattern[] = []
const matched = new Map<string, string>()

function addEntry(source: string, text: string): void {
  if (!/\{\d\}/.test(source)) {
    texts.set(source, text)
    return
  }
  const body = source
    .split(/(\{\d\})/)
    .map((part) => (/^\{\d\}$/.test(part) ? '(.+?)' : part.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')))
    .join('')
  patterns.push({ expression: new RegExp(`^${body}$`), text })
}

export async function initializeTranslations(): Promise<void> {
  try {
    const language = getActiveLanguage()
    for (const [source, text] of Object.entries(await fetchCatalog(language))) {
      addEntry(source, text)
    }
    document.documentElement.lang = language
  } catch (error) {
    console.error('Unable to load the translation catalog', error)
  }
}

function matchPattern(source: string): string {
  const known = matched.get(source)
  if (known !== undefined) {
    return known
  }
  let result = source
  for (const { expression, text } of patterns) {
    const match = expression.exec(source)
    if (match) {
      result = text.replace(/\{(\d)\}/g, (_, index: string) => texts.get(match[Number(index) + 1]) ?? match[Number(index) + 1])
      break
    }
  }
  if (matched.size >= CACHE_LIMIT) {
    matched.clear()
  }
  matched.set(source, result)
  return result
}

/** Translate one text, keeping the spaces around it. */
export function t(source: string): string {
  if (texts.size === 0 || !/[A-Za-z]{2}/.test(source)) {
    return source
  }
  const trimmed = source.trim()
  const key = trimmed.replace(/\s+/g, ' ')
  const translated = texts.get(key) ?? matchPattern(key)
  return translated === key ? source : source.replace(trimmed, () => translated)
}

export function confirmAction(message: string): boolean {
  return window.confirm(t(message))
}

export function showAlert(message: string): void {
  window.alert(t(message))
}
