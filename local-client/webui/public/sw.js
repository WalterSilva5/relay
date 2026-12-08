// Service worker do Relay web (PWA).
//
// REGRA: nunca servir o app shell (HTML) do cache. Só os arquivos de
// `/assets/` são cacheados — eles têm hash no nome, então um bundle novo
// nunca colide com um antigo. HTML e sw.js vão sempre para a rede.
//
// Antes cacheávamos `/` e `/index.html`: quando a rede falhava (ou o desktop
// abria antes do sidecar), a janela carregava um HTML antigo que apontava
// para um JS antigo — e reiniciar o app não adiantava, porque o cache
// continuava. Esse era o "Method Not Allowed" fantasma do Exportar PDF.
const CACHE = 'relay-v3'
const SHELL_IMUTAVEL = ['/icon-192.png', '/icon-512.png', '/icon-maskable-512.png']

self.addEventListener('install', (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL_IMUTAVEL)).catch(() => {}))
  self.skipWaiting()
})

self.addEventListener('activate', (e) => {
  e.waitUntil(
    caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k)))),
  )
  self.clients.claim()
})

self.addEventListener('fetch', (e) => {
  const url = new URL(e.request.url)
  if (e.request.method !== 'GET') return
  if (url.origin !== self.location.origin) return
  // API sempre pela rede.
  if (url.pathname.startsWith('/api')) return
  // Navegação e HTML: sempre rede, sem cache.
  if (e.request.mode === 'navigate') return
  if (url.pathname === '/' || url.pathname.endsWith('.html')) return
  // Só assets com hash são cacheáveis.
  if (!url.pathname.startsWith('/assets/') && !SHELL_IMUTAVEL.includes(url.pathname)) return

  e.respondWith(
    caches.match(e.request).then(
      (hit) =>
        hit ||
        fetch(e.request).then((res) => {
          if (res.ok) {
            const copy = res.clone()
            caches.open(CACHE).then((c) => c.put(e.request, copy)).catch(() => {})
          }
          return res
        }),
    ),
  )
})
