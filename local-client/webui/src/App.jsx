import { useEffect, useState } from 'react'
import { Route, Routes, Navigate, useNavigate } from 'react-router-dom'
import Hoje from './pages/Hoje.jsx'
import ConhecimentoHub from './pages/ConhecimentoHub.jsx'
import DashboardHub from './pages/DashboardHub.jsx'
import ReviewsHub from './pages/ReviewsHub.jsx'
import GestaoHub from './pages/GestaoHub.jsx'
import TechLinks from './pages/TechLinks.jsx'
import Projects from './pages/Projects.jsx'
import Board from './pages/Board.jsx'
import Assistente from './pages/Assistente.jsx'
import Goals from './pages/Goals.jsx'
import Reunioes from './pages/Reunioes.jsx'
import Todos from './pages/Todos.jsx'
import Labels from './pages/Labels.jsx'
import ApiTester from './pages/ApiTester.jsx'
import Ferramentas from './pages/Ferramentas.jsx'
import Configuracoes from './pages/Configuracoes.jsx'
import Calendario from './pages/Calendario.jsx'
import { getActiveProjectId } from './components/ProjectSelector.jsx'
import DayClosingDialog from './components/DayClosingDialog.jsx'
import { getProjects, getWorkspaces } from './api'
import { t } from './i18n'
import AppShell from './shell/AppShell.jsx'
import Icon from './components/Icon.jsx'
import { ToastProvider } from './ui/index.js'

// /board sem id: abre o projeto ativo do contexto apenas se ele existir.
// Sem projeto ativo, mostra um estado claro com atalho para Projetos em vez
// de escolher o primeiro projeto silenciosamente.
function BoardIndex() {
  const nav = useNavigate()
  const [estado, setEstado] = useState('loading')
  const [erro, setErro] = useState('')
  const [temProjetos, setTemProjetos] = useState(false)

  useEffect(() => {
    let vivo = true
    ;(async () => {
      try {
        const [ws, projetos] = await Promise.all([getWorkspaces(), getProjects()])
        if (!vivo) return
        const lista = Array.isArray(projetos) ? projetos : (projetos?.projects || [])
        const pid = getActiveProjectId(ws?.active)
        const alvo = pid ? lista.find((p) => String(p.id) === String(pid)) : null
        if (alvo) {
          nav(`/board/${alvo.id}`, { replace: true })
          return
        }
        setTemProjetos(lista.length > 0)
        setEstado('empty')
      } catch (e) {
        if (!vivo) return
        setErro(String(e.message || e))
        setEstado('error')
      }
    })()
    return () => {
      vivo = false
    }
  }, [nav])

  if (estado === 'loading') {
    return <div className="text-base text-fg-muted">{t('Abrindo board…')}</div>
  }
  if (estado === 'error') {
    return (
      <div role="alert" className="rounded-md border border-danger/30 bg-danger-soft px-3 py-2 text-sm text-danger">
        {erro}
      </div>
    )
  }

  return (
    <section className="mx-auto max-w-lg rounded-xl border border-border bg-surface p-6 text-center shadow-xs">
      <div className="mx-auto grid size-11 place-items-center rounded-lg bg-accent-soft text-accent">
        <Icon name="folder" size={20} />
      </div>
      <h1 className="mt-3 text-lg font-semibold tracking-tight text-fg">{t('Selecione um projeto')}</h1>
      <p className="mt-1 text-sm text-fg-muted">
        {temProjetos
          ? t('Selecione um projeto na barra superior ou em Projetos para abrir o board.')
          : t('Nenhum projeto neste workspace. Crie um projeto para começar.')}
      </p>
      <button
        type="button"
        onClick={() => nav('/projetos')}
        className="mt-4 inline-flex h-control items-center justify-center gap-2 rounded-md border border-transparent bg-accent px-3 text-sm font-medium text-accent-contrast shadow-xs transition hover:bg-accent-hover"
      >
        <Icon name="folder" size={15} />
        {t('Abrir Projetos')}
      </button>
    </section>
  )
}

export default function App() {
  return (
    <ToastProvider>
      <AppShell>
        <Routes>
          <Route path="/" element={<Navigate to="/hoje" replace />} />
          <Route path="/hoje" element={<Hoje />} />
          <Route path="/dashboard" element={<DashboardHub />} />
          <Route path="/trabalho" element={<Navigate to="/board" replace />} />
          <Route path="/board" element={<BoardIndex />} />
          <Route path="/board/:projectId" element={<Board />} />
          <Route path="/codigo" element={<Navigate to="/reviews" replace />} />
          <Route path="/reviews" element={<ReviewsHub />} />
          <Route path="/reviews-pr" element={<Navigate to="/reviews?tab=pr" replace />} />
          <Route path="/gestao" element={<GestaoHub />} />
          <Route path="/um-a-um" element={<Navigate to="/gestao?tab=1a1" replace />} />
          <Route path="/time" element={<Navigate to="/gestao?tab=time" replace />} />
          <Route path="/conhecimento" element={<ConhecimentoHub />} />
          <Route path="/base" element={<Navigate to="/conhecimento?tab=base" replace />} />
          <Route path="/memoria" element={<Navigate to="/conhecimento?tab=memoria" replace />} />
          <Route path="/biblioteca" element={<Navigate to="/conhecimento?tab=biblioteca" replace />} />
          <Route path="/estudos" element={<Navigate to="/conhecimento?tab=estudos" replace />} />
          <Route path="/skills" element={<Navigate to="/conhecimento?tab=skills" replace />} />
          <Route path="/guia" element={<Navigate to="/conhecimento?tab=guia" replace />} />
          <Route path="/ingles" element={<Navigate to="/conhecimento?tab=ingles" replace />} />
          <Route path="/traducao" element={<Navigate to="/conhecimento?tab=traducao" replace />} />
          <Route path="/reunioes" element={<Reunioes />} />
          <Route path="/todos" element={<Todos />} />
          <Route path="/calendario" element={<Calendario />} />
          <Route path="/assistente" element={<Assistente />} />
          <Route path="/projetos" element={<Projects />} />
          <Route path="/projects" element={<Navigate to="/projetos" replace />} />
          <Route path="/goals" element={<Goals />} />
          <Route path="/metricas" element={<Navigate to="/dashboard?tab=metricas" replace />} />
          <Route path="/para-hoje" element={<Navigate to="/todos?tab=hoje" replace />} />
          <Route path="/meu-dia" element={<Navigate to="/todos" replace />} />
          <Route path="/ferramentas" element={<Ferramentas />} />
          <Route path="/configuracoes" element={<Configuracoes />} />
          <Route path="/labels" element={<Labels />} />
          <Route path="/api-tester" element={<ApiTester />} />
          <Route path="/techlinks" element={<TechLinks />} />
          <Route path="*" element={<div className="text-base text-fg-muted">{t('Página não encontrada')}</div>} />
        </Routes>
        <DayClosingDialog />
      </AppShell>
    </ToastProvider>
  )
}
