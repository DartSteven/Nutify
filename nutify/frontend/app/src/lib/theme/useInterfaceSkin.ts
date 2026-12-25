import { useSyncExternalStore } from 'react'

import { APPEARANCE_EVENT, getAppearancePreference, type InterfaceSkin } from './appearance'

function subscribe(callback: () => void): () => void {
  window.addEventListener(APPEARANCE_EVENT, callback)
  window.addEventListener('storage', callback)
  return () => {
    window.removeEventListener(APPEARANCE_EVENT, callback)
    window.removeEventListener('storage', callback)
  }
}

/** The interface skin selected in this browser. */
export function useInterfaceSkin(): InterfaceSkin {
  return useSyncExternalStore(subscribe, () => getAppearancePreference().skin)
}
