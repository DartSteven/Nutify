/**
 * Keeps the browser install prompt until the user asks for it.
 */

type InstallPromptEvent = Event & { prompt: () => Promise<unknown> }

let pendingPrompt: InstallPromptEvent | null = null
const listeners = new Set<() => void>()

function update(prompt: InstallPromptEvent | null): void {
  pendingPrompt = prompt
  listeners.forEach((listener) => listener())
}

export function initializeInstallPrompt(): void {
  window.addEventListener('beforeinstallprompt', (event) => {
    event.preventDefault()
    update(event as InstallPromptEvent)
  })
  window.addEventListener('appinstalled', () => update(null))
}

export function subscribeInstallPrompt(listener: () => void): () => void {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

export function canInstall(): boolean {
  return pendingPrompt !== null
}

export async function showInstallPrompt(): Promise<void> {
  const prompt = pendingPrompt
  update(null)
  await prompt?.prompt()
}
