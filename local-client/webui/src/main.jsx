import React from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'
import App from './App.jsx'
import ErrorBoundary from './components/ErrorBoundary.jsx'
import { applyTheme, getTheme, startAutoThemeSync } from './theme'
import { getSettings } from './api'
import { setLang } from './i18n'
import './styles/theme.css'

applyTheme(getTheme())
// Alterna claro/escuro nos horários configurados (modo automático).
startAutoThemeSync()

// PWA: registra o service worker (só no build de produção e só no navegador).
//
// No desktop (Electron e Tauri) a UI já vem do próprio servidor local: um
// service worker só cria risco de servir bundle velho depois de uma
// atualização. Se um registro antigo sobreviver, a janela fica presa na
// versão anterior mesmo reiniciando o app — foi assim que um POST para uma
// rota removida passou a cair no catch-all do SPA e virou "Method Not Allowed".
const IS_DESKTOP =
  /Electron/i.test(navigator.userAgent) ||
  /Tauri/i.test(navigator.userAgent) ||
  typeof window.__TAURI_INTERNALS__ !== 'undefined' ||
  typeof window.__TAURI__ !== 'undefined'

if (IS_DESKTOP && 'serviceWorker' in navigator) {
  const tinhaController = !!navigator.serviceWorker.controller
  navigator.serviceWorker.getRegistrations()
    .then((regs) => Promise.all(regs.map((r) => r.unregister())))
    .then(() => (window.caches ? caches.keys() : []))
    .then((keys) => Promise.all((keys || []).map((k) => caches.delete(k))))
    .then(() => {
      // Recarrega uma única vez para sair do bundle antigo já em memória.
      if (tinhaController && !sessionStorage.getItem('relay.sw.cleared')) {
        sessionStorage.setItem('relay.sw.cleared', '1')
        location.reload()
      }
    })
    .catch(() => {})
} else if (import.meta.env.PROD && 'serviceWorker' in navigator) {
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('/sw.js').catch(() => {})
  })
}

function render() {
  createRoot(document.getElementById('root')).render(
    <React.StrictMode>
      <ErrorBoundary>
        <BrowserRouter>
          <App />
        </BrowserRouter>
      </ErrorBoundary>
    </React.StrictMode>,
  )
}

// Carrega o idioma da config antes de renderizar (t() usa o idioma vigente).
getSettings()
  .then((s) => setLang(s.language || 'pt'))
  .catch(() => {})
  .finally(render)
