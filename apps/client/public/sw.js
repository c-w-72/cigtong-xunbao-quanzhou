/* 刺桐寻宝 PWA Service Worker（仅生产构建注册）
 * 策略：应用外壳导航 network-first（离线回退缓存 index.html）；
 * 同源静态资源（JS/CSS/图片/字体/静态地图与 AR 资源）stale-while-revalidate；
 * /api/ 不经过 SW 缓存，业务数据离线由离线研学包（localStorage）负责，避免缓存个人隐私接口。
 */
const CACHE_NAME = 'haisi-pwa-shell-v2'
const CORE_ASSETS = ['/', '/index.html', '/manifest.webmanifest', '/pwa-192.png', '/pwa-512.png']

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches
      .open(CACHE_NAME)
      .then((cache) => Promise.allSettled(CORE_ASSETS.map((url) => cache.add(url))))
      .then(() => self.skipWaiting())
  )
})

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) =>
        Promise.all(keys.filter((key) => key.startsWith('haisi-pwa-') && key !== CACHE_NAME).map((key) => caches.delete(key)))
      )
      .then(() => self.clients.claim())
  )
})

self.addEventListener('fetch', (event) => {
  const request = event.request
  if (request.method !== 'GET') return
  const url = new URL(request.url)
  if (url.origin !== self.location.origin) return
  if (url.pathname.startsWith('/api/')) return

  if (request.mode === 'navigate') {
    event.respondWith(
      fetch(request)
        .then((response) => {
          if (response && response.ok && url.pathname !== '/static/map/index.html') {
            const copy = response.clone()
            caches.open(CACHE_NAME).then((cache) => cache.put('/index.html', copy))
          }
          return response
        })
        .catch(async () => {
          const cached =
            (await caches.match(request, { ignoreSearch: true })) ||
            (await caches.match('/index.html')) ||
            (await caches.match('/'))
          return (
            cached ||
            new Response('<!doctype html><meta charset="utf-8"><p>当前离线，且尚未缓存应用页面；请联网打开一次后再离线使用。</p>', {
              status: 503,
              headers: { 'Content-Type': 'text/html; charset=utf-8' }
            })
          )
        })
    )
    return
  }

  event.respondWith(
    caches.match(request).then((cached) => {
      const network = fetch(request)
        .then((response) => {
          if (response && response.ok) {
            const copy = response.clone()
            caches.open(CACHE_NAME).then((cache) => cache.put(request, copy))
          }
          return response
        })
        .catch(() => null)
      if (cached) {
        event.waitUntil(network.catch(() => null))
        return cached
      }
      return network.then((response) => response || new Response('', { status: 504, statusText: 'Offline' }))
    })
  )
})

self.addEventListener('message', (event) => {
  if (event.data && event.data.type === 'SKIP_WAITING') self.skipWaiting()
})
