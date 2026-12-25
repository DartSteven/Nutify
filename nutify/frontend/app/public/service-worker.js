/*
 * Shows push notifications. It has no fetch handler on purpose: UPS data must
 * always come from the server, never from a cache.
 */

self.addEventListener('install', () => self.skipWaiting())
self.addEventListener('activate', (event) => event.waitUntil(self.clients.claim()))

self.addEventListener('push', (event) => {
  let message = {}
  try {
    message = event.data ? event.data.json() : {}
  } catch {
    message = {}
  }
  event.waitUntil(
    self.registration.showNotification(message.title || 'Nutify', {
      body: message.body || 'Open Nutify for details.',
      tag: message.tag || 'nutify',
      renotify: true,
      icon: '/frontend-dist/app-icon-192.png',
    }),
  )
})

self.addEventListener('notificationclick', (event) => {
  event.notification.close()
  event.waitUntil(
    self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then((windows) => {
      const open = windows.find((client) => 'focus' in client)
      return open ? open.focus() : self.clients.openWindow('/')
    }),
  )
})
