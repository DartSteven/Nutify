const STORAGE_KEY = 'nutify.realtimeNotice'

/** Explains once per browser session why a page opened in Real Time mode. */
export function notifyRealtimeModeEnforced() {
  const { notify } = window as Window & { notify?: (text: string, level: string, timeout?: number) => void }
  if (typeof notify !== 'function' || window.sessionStorage.getItem(STORAGE_KEY)) {
    return
  }
  window.sessionStorage.setItem(STORAGE_KEY, 'shown')
  notify(
    'Real Time mode enforced: waiting for 1 hour of data collection. You can switch to other modes from the time range menu.',
    'warning',
    5000,
  )
}
