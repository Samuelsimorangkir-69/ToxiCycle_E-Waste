// ToxicCycle PWA Service Worker
const CACHE_NAME = 'toxiccycle-v2'
const ASSETS_TO_CACHE = [
  '/manifest.json',
  '/images/pwa/icon-192.svg',
  '/images/pwa/icon-512.svg',
  '/images/pwa/icon-maskable.svg'
]

// 1. Install event: pre-cache essential PWA icons & manifest only
self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(ASSETS_TO_CACHE))
  )
  self.skipWaiting()
})

// 2. Activate event: purge old caches (including v1 that cached bare HTML)
self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(
        keys.filter((key) => key !== CACHE_NAME).map((key) => caches.delete(key))
      )
    )
  )
  self.clients.claim()
})

// 3. Fetch event: Cache-first only for PWA icons/manifest; let Next.js handle everything else normally
self.addEventListener('fetch', (event) => {
  const { request } = event
  if (request.method !== 'GET') return

  const url = new URL(request.url)
  if (url.origin !== self.location.origin) return

  if (
    url.pathname.startsWith('/images/pwa/') ||
    url.pathname === '/manifest.json'
  ) {
    event.respondWith(
      caches.match(request).then((cached) => {
        if (cached) return cached
        return fetch(request).then((response) => {
          if (response && response.status === 200) {
            const clone = response.clone()
            caches.open(CACHE_NAME).then((cache) => cache.put(request, clone))
          }
          return response
        })
      })
    )
  }
})
