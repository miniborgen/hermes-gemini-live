const CACHE = 'mini-live-shell-v121'
const NOTIFICATION_CACHE = 'mini-live-notification-return-v67'
const SHELL = ['./', './styles.css', './app.js', './state.mjs', './notification-return.mjs', './presence-webgl.mjs', './audio-worklet.js', './manifest.webmanifest', './fonts/source-serif-4.woff2', './fonts/inter.woff2', './fonts/jetbrains-mono.woff2', './icons/mini-live-planet-v74-192.png', './icons/mini-live-planet-v74-512.png']
const EVENT_ID = /^[A-Za-z0-9._:-]{1,128}$/

function eventRequest (eventId) {
  return new Request(new URL(`__notification_return__/${encodeURIComponent(eventId)}`, self.registration.scope).href)
}

async function persistNotificationOpen (message) {
  const eventId = String(message.id || '')
  if (!EVENT_ID.test(eventId)) return null
  const cache = await caches.open(NOTIFICATION_CACHE)
  await cache.put(eventRequest(eventId), new Response(JSON.stringify(message), {
    headers: { 'content-type': 'application/json', 'cache-control': 'no-store' }
  }))
  return eventId
}

async function requestNotificationOpen (eventId) {
  if (!EVENT_ID.test(String(eventId || ''))) return null
  const cache = await caches.open(NOTIFICATION_CACHE)
  const request = eventRequest(eventId)
  const response = await cache.match(request)
  if (!response) return null
  try {
    const message = await response.json()
    if (Number(message.expiresAt || 0) <= Date.now()) {
      await cache.delete(request)
      return null
    }
    return message
  } catch {
    await cache.delete(request)
    return null
  }
}

async function ackNotificationOpen (eventId) {
  if (!EVENT_ID.test(String(eventId || ''))) return false
  const cache = await caches.open(NOTIFICATION_CACHE)
  return cache.delete(eventRequest(eventId))
}

self.addEventListener('install', (event) => {
  event.waitUntil(caches.open(CACHE).then((cache) => cache.addAll(SHELL)))
  self.skipWaiting()
})

self.addEventListener('activate', (event) => {
  event.waitUntil(caches.keys().then((keys) => Promise.all(keys.filter((key) => key !== CACHE && key !== NOTIFICATION_CACHE).map((key) => caches.delete(key)))))
  self.clients.claim()
})

self.addEventListener('message', (event) => {
  if (event.data?.type === 'activate-update') self.skipWaiting()
})

self.addEventListener('fetch', (event) => {
  const request = event.request
  if (request.method !== 'GET' || request.url.includes('/relay') || request.url.includes('/api/') || request.url.includes('/health') || request.url.includes('/status') || request.url.includes('/lanes')) {
    event.respondWith(fetch(request, { cache: 'no-store' }))
    return
  }
  if (request.mode === 'navigate') {
    event.respondWith(fetch(request, { cache: 'no-store' }).then((response) => {
      const copy = response.clone()
      caches.open(CACHE).then((cache) => cache.put('./', copy))
      return response
    }).catch(() => caches.match('./')))
    return
  }
  event.respondWith(caches.match(request).then((cached) => cached || fetch(request).then((response) => {
    const copy = response.clone()
    caches.open(CACHE).then((cache) => cache.put(request, copy))
    return response
  })))
})

self.addEventListener('message', (event) => {
  if (event.data?.type === 'request-notification-open') {
    event.waitUntil(requestNotificationOpen(String(event.data.id || '')).then((message) => {
      if (message) event.source?.postMessage(message)
    }))
    return
  }
  if (event.data?.type === 'ack-notification-open') {
    event.waitUntil(ackNotificationOpen(String(event.data.id || '')))
  }
})

self.addEventListener('notificationclick', (event) => {
  event.notification.close()
  const data = event.notification.data || {}
  const message = {
    type: 'notification-open', id: data.id || '', sourceLane: data.sourceLane || '',
    title: data.title || 'Mini wants to talk', announcement: data.announcement || '',
    createdAt: data.createdAt || 0, expiresAt: data.expiresAt || 0
  }
  event.waitUntil((async () => {
    const eventId = await persistNotificationOpen(message)
    if (!eventId) return
    const windows = await clients.matchAll({ type: 'window', includeUncontrolled: true })
    const existing = windows.find((client) => client.url.startsWith(self.registration.scope))
    if (existing) {
      existing.postMessage(message)
      return existing.focus()
    }
    const target = new URL(data.url || './', self.registration.scope)
    target.searchParams.set('notification', eventId)
    return clients.openWindow(target.href)
  })())
})

self.addEventListener('push', (event) => {
  event.waitUntil((async () => {
    let data = {}
    try { data = event.data?.json() || {} } catch {}
    const message = {
      type: 'notification-open', id: data.id || '', sourceLane: data.sourceLane || '',
      title: data.title || 'Mini wants to talk', announcement: data.announcement || '',
      createdAt: data.createdAt || 0, expiresAt: data.expiresAt || 0
    }
    if (!EVENT_ID.test(String(message.id)) || !message.sourceLane || !message.announcement) return
    await self.registration.showNotification(message.title, {
      body: message.announcement,
      icon: './icons/mini-live-planet-v74-192.png',
      badge: './icons/mini-live-planet-v74-192.png',
      tag: message.id,
      data: { url: './', ...message }
    })
  })())
})
