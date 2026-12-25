/**
 * Browser push subscription of the current device.
 */

import { registerPushDevice } from '../api/settingsNotifications'

export type PushSupport = 'supported' | 'insecure' | 'needs-install' | 'unsupported'

function isAppleTouchDevice(): boolean {
  return /iPad|iPhone|iPod/.test(navigator.userAgent)
    || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1)
}

export function isInstalled(): boolean {
  return window.matchMedia('(display-mode: standalone)').matches
}

export function getPushSupport(): PushSupport {
  if (!window.isSecureContext) {
    return 'insecure'
  }
  if ('serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window) {
    return 'supported'
  }
  return isAppleTouchDevice() && !isInstalled() ? 'needs-install' : 'unsupported'
}

export function registerServiceWorker(): void {
  if (window.isSecureContext && 'serviceWorker' in navigator && import.meta.env.PROD) {
    navigator.serviceWorker.register('/service-worker.js').catch((error: unknown) => {
      console.warn('Service worker registration failed', error)
    })
  }
}

function decodeKey(value: string): Uint8Array<ArrayBuffer> {
  const padded = value.replace(/-/g, '+').replace(/_/g, '/') + '='.repeat((4 - (value.length % 4)) % 4)
  return Uint8Array.from(atob(padded), (character) => character.charCodeAt(0))
}

/** Identifies a subscription without exposing its address. */
async function fingerprintOf(subscription: PushSubscription): Promise<string> {
  const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(subscription.endpoint))
  return Array.from(new Uint8Array(digest), (byte) => byte.toString(16).padStart(2, '0')).join('')
}

export async function currentFingerprint(): Promise<string | null> {
  const registration = await navigator.serviceWorker.getRegistration('/')
  const subscription = await registration?.pushManager.getSubscription()
  return subscription ? fingerprintOf(subscription) : null
}

function deviceLabel(): string {
  const agent = navigator.userAgent
  const browser = [['Edg/', 'Edge'], ['OPR/', 'Opera'], ['Firefox/', 'Firefox'], ['Chrome/', 'Chrome'], ['Safari/', 'Safari']]
    .find(([token]) => agent.includes(token))?.[1] ?? 'Browser'
  const system = isAppleTouchDevice() ? 'iOS' : [['Android', 'Android'], ['Windows', 'Windows'], ['Mac OS', 'macOS'], ['Linux', 'Linux']]
    .find(([token]) => agent.includes(token))?.[1]
  return system ? `${browser} · ${system}` : browser
}

export async function enablePush(publicKey: string): Promise<void> {
  if (await Notification.requestPermission() !== 'granted') {
    throw new Error('Notifications are blocked for this site in the browser settings.')
  }
  await navigator.serviceWorker.register('/service-worker.js')
  const registration = await navigator.serviceWorker.ready
  // A subscription left from another server key cannot be reused.
  await (await registration.pushManager.getSubscription())?.unsubscribe()
  const subscription = await registration.pushManager.subscribe({
    userVisibleOnly: true,
    applicationServerKey: decodeKey(publicKey),
  })
  try {
    await registerPushDevice(subscription.toJSON(), deviceLabel())
  } catch (error) {
    await subscription.unsubscribe()
    throw error
  }
}

export async function disablePush(): Promise<void> {
  const registration = await navigator.serviceWorker.getRegistration('/')
  await (await registration?.pushManager.getSubscription())?.unsubscribe()
}
