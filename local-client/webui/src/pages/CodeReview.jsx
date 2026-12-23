import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  attachCodeReview,
  codeReviewExportUrl,
  createCodeReviewComment,
  createCodeReviewRevision,
  createCodeReviewSession,
  deleteCodeReviewComment,
  deleteCodeReviewSession,
  generateCodeReviewReport,
  getBoard,
  getCodeReviewBranches,
  getCodeReviewDiff,
  getCodeReviewSession,
  getProjects,
  getTodos,
  getWorkspaces,
  listCodeReviewComments,
  listCodeReviewSessions,
  reviewCodeReviewFile,
  updateCodeReviewComment,
  updateCodeReviewFile,
  updateCodeReviewSession,
  updateProject,
} from '../api'
import { getActiveProjectId } from '../components/ProjectSelector.jsx'
import { t, tf } from '../i18n'
import Icon from '../components/Icon'
import {
  Badge,
  Button,
  Card,
  CardHeader,
  ConfirmDialog,
  Dialog,
  EmptyState,
  Input,
  PageHeader,
  Skeleton,
  useToast,
} from '../ui'
import CodeReviewSetup from '../components/code-review/CodeReviewSetup.jsx'
import SessionHeader from '../components/code-review/SessionHeader.jsx'
import FileList from '../components/code-review/FileList.jsx'
import DiffViewer from '../components/code-review/DiffViewer.jsx'
import FileOpinionPanel from '../components/code-review/FileOpinionPanel.jsx'
import ReportPanel from '../components/code-review/ReportPanel.jsx'
import {
  asId,
  errorMessage,
  formatDateTime,
  loadRecentRepos,
  rememberRecentRepo,
} from '../components/code-review/utils.js'

const ERRO_CLASSE = 'rounded-md border border-danger/30 bg-danger-soft px-3 py-2 text-sm text-danger'

export default function CodeReview({ embedded = false } = {}) {
  const [projeto, setProjeto] = useState(null)
  const [carregandoProjeto, setCarregandoProjeto] = useState(true)
  const [erro, setErro] = useState('')
  const [destino, setDestino] = useState('')
  const [salvandoDestino, setSalvandoDestino] = useState(false)
  const [board, setBoard] = useState(null)
  const [todos, setTodos] = useState([])
  const [sessions, setSessions] = useState([])
  const [carregandoHistorico, setCarregandoHistorico] = useState(false)
  const [excluindoId, setExcluindoId] = useState(null)
  const [confirmDelete, setConfirmDelete] = useState(null)

  // Setup / comparação
  const [repoPath, setRepoPath] = useState('')
  const [recentRepos, setRecentRepos] = useState(() => loadRecentRepos())
  const [loadingBranches, setLoadingBranches] = useState(false)
  const [erroBranches, setErroBranches] = useState('')
  const [branchesInfo, setBranchesInfo] = useState(null)
  const [baseBranch, setBaseBranch] = useState('')
  const [baseRefOverride, setBaseRefOverride] = useState('')
  const [targetKind, setTargetKind] = useState('branch')
  const [headBranch, setHeadBranch] = useState('')
  const [headRefOverride, setHeadRefOverride] = useState('')
  const [compareMode, setCompareMode] = useState('three')
  const [lens, setLens] = useState('default')
  const [linkedTaskId, setLinkedTaskId] = useState('none')
  const [linkedTodoId, setLinkedTodoId] = useState('none')
  const [creating, setCreating] = useState(false)

  // Sessão ativa
  const [session, setSession] = useState(null)
  const [sessionTick, setSessionTick] = useState(0)
  const [sessionLoadingId, setSessionLoadingId] = useState(null)
  const [revising, setRevising] = useState(false)
  const [generatingReport, setGeneratingReport] = useState(false)
  const [savingFolder, setSavingFolder] = useState(false)
  const [attaching, setAttaching] = useState(false)
  const [attachOpen, setAttachOpen] = useState(false)
  const [attachChoice, setAttachChoice] = useState(null)
  const [selectedFileId, setSelectedFileId] = useState(null)
  const [diffs, setDiffs] = useState({})
  const [diffTick, setDiffTick] = useState(0)
  const requestedDiffsRef = useRef(new Set())
  const [comments, setComments] = useState([])
  const [commentsLoading, setCommentsLoading] = useState(false)
  const [fileAiBusy, setFileAiBusy] = useState({})
  const [fileErrors, setFileErrors] = useState({})
  const [savingField, setSavingField] = useState(null)
  const toast = useToast()

  useEffect(() => {
    let cancelled = false
    ;(async () => {
      try {
        const ws = await getWorkspaces()
        const pid = getActiveProjectId(ws?.active)
        const projetos = await getProjects()
        const achado = projetos.find((p) => String(p.id) === String(pid)) || projetos[0] || null
        if (!cancelled) {
          setProjeto(achado)
          if (achado) setDestino(achado.codeReviewPath || '')
        }
      } catch (e) {
        if (!cancelled) setErro(errorMessage(e))
      } finally {
        if (!cancelled) setCarregandoProjeto(false)
      }
    })()
    return () => { cancelled = true }
  }, [])

  useEffect(() => {
    if (!projeto?.id) return undefined
    const pid = projeto.id
    let cancelled = false
    setCarregandoHistorico(true)
    Promise.allSettled([getBoard(pid), getTodos(), listCodeReviewSessions(pid)])
      .then(([boardRes, todosRes, sessionsRes]) => {
        if (cancelled) return
        if (boardRes.status === 'fulfilled') setBoard(boardRes.value || null)
        if (todosRes.status === 'fulfilled') {
          const value = todosRes.value
          setTodos(Array.isArray(value) ? value : (value?.todos || value?.items || []))
        }
        if (sessionsRes.status === 'fulfilled') {
          const value = sessionsRes.value
          setSessions(Array.isArray(value) ? value : (value?.sessions || value?.items || []))
        } else {
          setErro(errorMessage(sessionsRes.reason))
        }
      })
      .finally(() => {
        if (!cancelled) setCarregandoHistorico(false)
      })
    return () => { cancelled = true }
  }, [projeto?.id])

  const taskOptions = useMemo(() => {
    const columns = board?.columns || []
    return columns.flatMap((column) => (column.tasks || [])
      .filter((task) => task && task.id != null)
      .map((task) => ({
        value: String(task.id),
        label: `${task.code || task.id} · ${task.title || ''}`,
      })))
  }, [board])

  const todoOptions = useMemo(() => (Array.isArray(todos) ? todos : [])
    .filter((todo) => todo && todo.id != null)
    .map((todo) => ({
      value: String(todo.id),
      label: `${todo.code || `#${todo.id}`} · ${todo.text || ''}`,
    })), [todos])

  const recarregarHistorico = useCallback(async () => {
    if (!projeto?.id) return
    setCarregandoHistorico(true)
    try {
      const value = await listCodeReviewSessions(projeto.id)
      setSessions(Array.isArray(value) ? value : (value?.sessions || value?.items || []))
    } catch (e) {
      toast({ title: errorMessage(e), tone: 'danger' })
    } finally {
      setCarregandoHistorico(false)
    }
  }, [projeto?.id, toast])

  const abrirSessao = useCallback(async (sessionId) => {
    if (!projeto?.id || sessionId == null) return
    setSessionLoadingId(sessionId)
    setErro('')
    try {
      const detail = await getCodeReviewSession(projeto.id, sessionId)
      requestedDiffsRef.current = new Set()
      setSession(detail)
      setDiffs({})
      setComments([])
      setFileErrors({})
      setFileAiBusy({})
      setSavingField(null)
      setAttachOpen(false)
      const files = detail?.files || []
      const first = files.find((f) => !f.ignored) || files[0] || null
      setSelectedFileId(first ? first.id : null)
      setSessionTick((value) => value + 1)
    } catch (e) {
      toast({ title: errorMessage(e), tone: 'danger' })
    } finally {
      setSessionLoadingId(null)
    }
  }, [projeto?.id, toast])

  const fecharSessao = () => {
    requestedDiffsRef.current = new Set()
    setSession(null)
    setSelectedFileId(null)
    setDiffs({})
    setComments([])
    setFileErrors({})
    setFileAiBusy({})
    setSavingField(null)
    setAttachOpen(false)
  }

  const handleRepoPathChange = (value) => {
    setRepoPath(value)
    if (branchesInfo && value.trim() !== String(branchesInfo.repoPath || '').trim()) {
      setBranchesInfo(null)
    }
  }

  const carregarBranches = async () => {
    const repo = repoPath.trim()
    if (!repo || !projeto?.id) return
    setLoadingBranches(true)
    setErroBranches('')
    try {
      const info = await getCodeReviewBranches(projeto.id, repo)
      setBranchesInfo(info || null)
      if (info?.repoPath) setRepoPath(info.repoPath)
      const names = (info?.branches || []).map((b) => b.name).filter(Boolean)
      const base = info?.suggestedBase || info?.currentBranch || names[0] || ''
      const head = info?.currentBranch || names[0] || base
      setBaseBranch(base)
      setHeadBranch(head)
      setBaseRefOverride('')
      setHeadRefOverride('')
      setTargetKind('branch')
      setRecentRepos(rememberRecentRepo(repo))
    } catch (e) {
      setBranchesInfo(null)
      setErroBranches(errorMessage(e))
    } finally {
      setLoadingBranches(false)
    }
  }

  const salvarDestino = async () => {
    if (!projeto?.id) return
    setSalvandoDestino(true)
    try {
      const atualizado = await updateProject(projeto.id, { codeReviewPath: destino.trim() || null })
      setProjeto(atualizado)
      setDestino(atualizado?.codeReviewPath || '')
      toast({ title: t('Pasta salva.'), tone: 'success' })
    } catch (e) {
      toast({ title: errorMessage(e), tone: 'danger' })
    } finally {
      setSalvandoDestino(false)
    }
  }

  const criarSessao = async () => {
    if (!projeto?.id) return
    const repo = repoPath.trim()
    const baseRef = baseRefOverride.trim() || baseBranch
    const headRef = targetKind === 'branch' ? (headRefOverride.trim() || headBranch) : null
    if (!repo || !baseRef || (targetKind === 'branch' && !headRef)) return
    setCreating(true)
    setErro('')
    try {
      const body = {
        repoPath: repo,
        baseRef,
        headRef,
        targetKind,
        compareMode: targetKind === 'branch' ? compareMode : undefined,
        linkedTaskId: asId(linkedTaskId),
        linkedTodoId: asId(linkedTodoId),
      }
      const created = await createCodeReviewSession(projeto.id, body)
      toast({ title: t('Revisão criada.'), tone: 'success' })
      await recarregarHistorico()
      const newId = created?.id ?? created?.session?.id
      if (newId != null) await abrirSessao(newId)
    } catch (e) {
      const msg = errorMessage(e)
      setErro(msg)
      toast({ title: msg, tone: 'danger' })
    } finally {
      setCreating(false)
    }
  }

  const excluirSessao = async (sessionId) => {
    if (!projeto?.id || sessionId == null) return
    setExcluindoId(sessionId)
    try {
      await deleteCodeReviewSession(projeto.id, sessionId)
      setSessions((prev) => prev.filter((item) => item.id !== sessionId))
      if (session?.id === sessionId) fecharSessao()
      setConfirmDelete(null)
      toast({ title: t('Revisão excluída.'), tone: 'success' })
    } catch (e) {
      toast({ title: errorMessage(e), tone: 'danger' })
    } finally {
      setExcluindoId(null)
    }
  }

  const atualizarRevisao = async () => {
    if (!projeto?.id || !session?.id) return
    setRevising(true)
    try {
      const created = await createCodeReviewRevision(projeto.id, session.id)
      await recarregarHistorico()
      const newId = created?.id ?? created?.session?.id ?? session.id
      await abrirSessao(newId)
      toast({ title: t('Nova rodada criada.'), tone: 'success' })
    } catch (e) {
      toast({ title: errorMessage(e), tone: 'danger' })
    } finally {
      setRevising(false)
    }
  }

  const selectedFile = useMemo(() => {
    if (!session) return null
    return (session.files || []).find((file) => file.id === selectedFileId) || null
  }, [session, selectedFileId])

  useEffect(() => {
    if (!session) return
    const files = session.files || []
    if (files.length === 0) {
      if (selectedFileId !== null) setSelectedFileId(null)
      return
    }
    if (!files.some((file) => file.id === selectedFileId)) {
      const first = files.find((file) => !file.ignored) || files[0]
      setSelectedFileId(first.id)
    }
  }, [session, selectedFileId])

  useEffect(() => {
    if (!projeto?.id || !session?.id || selectedFileId == null) return undefined
    if (requestedDiffsRef.current.has(selectedFileId)) return undefined
    requestedDiffsRef.current.add(selectedFileId)
    let cancelled = false
    setDiffs((prev) => ({
      ...prev,
      [selectedFileId]: { loading: true, data: null, error: '' },
    }))
    getCodeReviewDiff(projeto.id, session.id, selectedFileId)
      .then((data) => {
        if (cancelled) return
        setDiffs((prev) => ({
          ...prev,
          [selectedFileId]: { loading: false, data, error: '' },
        }))
      })
      .catch((e) => {
        if (cancelled) return
        setDiffs((prev) => ({
          ...prev,
          [selectedFileId]: { loading: false, data: null, error: errorMessage(e) },
        }))
      })
      .finally(() => {
        if (cancelled) requestedDiffsRef.current.delete(selectedFileId)
      })
    return () => { cancelled = true }
  }, [projeto?.id, session?.id, sessionTick, selectedFileId, diffTick])

  const retryDiff = (fileId) => {
    requestedDiffsRef.current.delete(fileId)
    setDiffs((prev) => {
      const next = { ...prev }
      delete next[fileId]
      return next
    })
    setDiffTick((value) => value + 1)
  }

  useEffect(() => {
    if (!projeto?.id || !session?.id) {
      setComments([])
      return undefined
    }
    let cancelled = false
    setCommentsLoading(true)
    listCodeReviewComments(projeto.id, session.id)
      .then((list) => {
        if (!cancelled) setComments(Array.isArray(list) ? list : (list?.comments || list?.items || []))
      })
      .catch((e) => {
        if (cancelled) return
        setComments([])
        toast({ title: errorMessage(e), tone: 'danger' })
      })
      .finally(() => {
        if (!cancelled) setCommentsLoading(false)
      })
    return () => { cancelled = true }
  }, [projeto?.id, session?.id, sessionTick, toast])

  const patchFile = useCallback(async (fileId, body) => {
    if (!projeto?.id || !session?.id) return null
    try {
      const response = await updateCodeReviewFile(projeto.id, session.id, fileId, body)
      const raw = response && typeof response === 'object' && response.file && typeof response.file === 'object'
        ? response.file
        : response
      const updatedFile = raw
        && typeof raw === 'object'
        && !Array.isArray(raw)
        && (raw.id === fileId || raw.aiStatus != null || raw.path != null)
        ? raw
        : {}
      setSession((current) => {
        if (!current) return current
        const files = (current.files || []).map((file) => {
          if (file.id !== fileId) return file
          const merged = { ...file, ...body, ...updatedFile }
          if (body.dismissedFindingIds) {
            const dismissed = new Set(body.dismissedFindingIds)
            const baseFindings = updatedFile.aiFindings || file.aiFindings || []
            merged.aiFindings = baseFindings.map((item) => ({
              ...item,
              dismissed: dismissed.has(item.id),
            }))
          }
          return merged
        })
        return {
          ...current,
          files,
          fileCount: files.length,
          reviewedCount: files.filter((f) => f.reviewedByUser).length,
          ignoredCount: files.filter((f) => f.ignored).length,
        }
      })
      return updatedFile
    } catch (e) {
      toast({ title: errorMessage(e), tone: 'danger' })
      return null
    }
  }, [projeto?.id, session?.id, toast])

  const reviewFileWithAI = useCallback(async (fileId, body) => {
    if (!projeto?.id || !session?.id) return null
    setFileAiBusy((prev) => ({ ...prev, [fileId]: true }))
    setFileErrors((prev) => ({ ...prev, [fileId]: '' }))
    try {
      const response = await reviewCodeReviewFile(projeto.id, session.id, fileId, body)
      const raw = response && typeof response === 'object' && response.file && typeof response.file === 'object'
        ? response.file
        : response
      if (raw && typeof raw === 'object' && !Array.isArray(raw) && Array.isArray(raw.files)) {
        setSession(raw)
        return raw
      }
      if (raw && typeof raw === 'object' && !Array.isArray(raw) && raw.session && Array.isArray(raw.session.files)) {
        setSession(raw.session)
        return raw.session
      }
      const updatedFile = raw
        && typeof raw === 'object'
        && !Array.isArray(raw)
        && (raw.id === fileId || raw.aiStatus != null || raw.path != null)
        ? raw
        : null
      if (updatedFile) {
        setSession((current) => {
          if (!current) return current
          return {
            ...current,
            files: (current.files || []).map((file) => (
              file.id === fileId ? { ...file, ...updatedFile } : file
            )),
          }
        })
      } else {
        try {
          const detail = await getCodeReviewSession(projeto.id, session.id)
          setSession(detail)
        } catch {
          // mantém o estado atual se a recarga falhar
        }
      }
      return updatedFile
    } catch (e) {
      const msg = errorMessage(e)
      setFileErrors((prev) => ({ ...prev, [fileId]: msg }))
      setSession((current) => {
        if (!current) return current
        return {
          ...current,
          files: (current.files || []).map((file) => (
            file.id === fileId ? { ...file, aiStatus: 'error', aiError: msg } : file
          )),
        }
      })
      toast({ title: msg, tone: 'danger' })
      return null
    } finally {
      setFileAiBusy((prev) => {
        const next = { ...prev }
        delete next[fileId]
        return next
      })
    }
  }, [projeto?.id, session?.id, toast])

  const addComment = useCallback(async (fileId, body) => {
    if (!projeto?.id || !session?.id) return null
    try {
      const created = await createCodeReviewComment(projeto.id, session.id, fileId, body)
      setComments((prev) => [...prev, created])
      toast({ title: t('Comentário adicionado.'), tone: 'success' })
      return created
    } catch (e) {
      toast({ title: errorMessage(e), tone: 'danger' })
      return null
    }
  }, [projeto?.id, session?.id, toast])

  const updateComment = useCallback(async (commentId, body) => {
    if (!projeto?.id || !session?.id) return null
    try {
      const response = await updateCodeReviewComment(projeto.id, session.id, commentId, body)
      const raw = response && typeof response === 'object' && response.comment ? response.comment : response
      const patch = raw && typeof raw === 'object' && !Array.isArray(raw) && raw.id === commentId ? raw : {}
      setComments((prev) => prev.map((comment) => (
        comment.id === commentId ? { ...comment, ...body, ...patch } : comment
      )))
      return { ...body, ...patch }
    } catch (e) {
      toast({ title: errorMessage(e), tone: 'danger' })
      return null
    }
  }, [projeto?.id, session?.id, toast])

  const removeComment = useCallback(async (commentId) => {
    if (!projeto?.id || !session?.id) return false
    try {
      await deleteCodeReviewComment(projeto.id, session.id, commentId)
      setComments((prev) => prev.filter((comment) => comment.id !== commentId))
      toast({ title: t('Comentário excluído.'), tone: 'success' })
      return true
    } catch (e) {
      toast({ title: errorMessage(e), tone: 'danger' })
      return false
    }
  }, [projeto?.id, session?.id, toast])

  const gerarRelatorio = useCallback(async () => {
    if (!projeto?.id || !session?.id) return
    setGeneratingReport(true)
    try {
      const result = await generateCodeReviewReport(projeto.id, session.id)
      let detail = null
      try {
        detail = await getCodeReviewSession(projeto.id, session.id)
      } catch {
        detail = null
      }
      if (detail) {
        setSession(detail)
      } else if (result && typeof result === 'object') {
        const source = result.session && typeof result.session === 'object' ? result.session : result
        setSession((current) => {
          if (!current) return current
          return {
            ...current,
            reportMd: source.reportMd ?? current.reportMd,
            shortSummaryMd: source.shortSummaryMd ?? current.shortSummaryMd,
            reportGeneratedAt: source.reportGeneratedAt ?? current.reportGeneratedAt,
            reportModel: source.reportModel ?? current.reportModel,
          }
        })
      }
      toast({ title: t('Relatório gerado.'), tone: 'success' })
    } catch (e) {
      toast({ title: errorMessage(e), tone: 'danger' })
    } finally {
      setGeneratingReport(false)
    }
  }, [projeto?.id, session?.id, toast])

  const salvarCampoRelatorio = useCallback(async (field, value) => {
    if (!projeto?.id || !session?.id) return false
    setSavingField(field)
    try {
      const updated = await updateCodeReviewSession(projeto.id, session.id, { [field]: value })
      const patch = updated && typeof updated === 'object' && !Array.isArray(updated) ? updated : {}
      setSession((current) => {
        if (!current) return current
        const next = { ...current, [field]: value }
        if (patch.id === current.id) Object.assign(next, patch)
        else if (patch.session && patch.session.id === current.id) Object.assign(next, patch.session)
        if (next[field] == null) next[field] = value
        return next
      })
      toast({ title: t('Relatório salvo.'), tone: 'success' })
      return true
    } catch (e) {
      toast({ title: errorMessage(e), tone: 'danger' })
      return false
    } finally {
      setSavingField(null)
    }
  }, [projeto?.id, session?.id, toast])

  const salvarNaPasta = useCallback(async () => {
    if (!projeto?.id || !session?.id) return
    setSavingFolder(true)
    try {
      const response = await fetch(codeReviewExportUrl(projeto.id, session.id, true))
      if (!response.ok) {
        let detail = `${response.status} ${response.statusText || ''}`.trim()
        try {
          const data = await response.json()
          detail = data?.detail || data?.message || JSON.stringify(data)
        } catch {
          try {
            const text = await response.text()
            if (text) detail = text
          } catch {
            // mantém status/statusText
          }
        }
        throw new Error(detail)
      }
      const savedFile = response.headers.get('X-Saved-File')
      toast({
        title: savedFile ? `${t('Relatório salvo em:')} ${savedFile}` : t('Relatório salvo.'),
        tone: 'success',
      })
    } catch (e) {
      toast({ title: errorMessage(e), tone: 'danger' })
    } finally {
      setSavingFolder(false)
    }
  }, [projeto?.id, session?.id, toast])

  const anexarRevisao = useCallback(async (includeInTodoDetails) => {
    if (!projeto?.id || !session?.id) return
    setAttaching(true)
    setAttachChoice(includeInTodoDetails ? 'todo' : 'card')
    try {
      const result = await attachCodeReview(projeto.id, session.id, { includeInTodoDetails })
      setAttachOpen(false)
      if (result?.message) {
        toast({ title: String(result.message), tone: 'success' })
      } else if (result?.taskCommentId != null && result?.todoUpdated) {
        toast({ title: t('Revisão anexada ao card e ao TODO.'), tone: 'success' })
      } else if (result?.taskCommentId != null) {
        toast({ title: t('Revisão anexada ao card.'), tone: 'success' })
      } else if (result?.todoUpdated) {
        toast({ title: t('Revisão anexada ao TODO.'), tone: 'success' })
      } else {
        toast({ title: t('Revisão anexada.'), tone: 'success' })
      }
    } catch (e) {
      toast({ title: errorMessage(e), tone: 'danger' })
    } finally {
      setAttaching(false)
      setAttachChoice(null)
    }
  }, [projeto?.id, session?.id, toast])

  const iniciarAnexo = useCallback(() => {
    if (!session) return
    if (session.linkedTodoId != null && session.linkedTaskId != null) setAttachOpen(true)
    else anexarRevisao(session.linkedTodoId != null)
  }, [session, anexarRevisao])

  const linkedTaskLabel = useMemo(() => {
    if (!session || session.linkedTaskId == null) return ''
    return taskOptions.find((item) => item.value === String(session.linkedTaskId))?.label || ''
  }, [session, taskOptions])

  const linkedTodoLabel = useMemo(() => {
    if (!session || session.linkedTodoId == null) return ''
    return todoOptions.find((item) => item.value === String(session.linkedTodoId))?.label || ''
  }, [session, todoOptions])

  if (carregandoProjeto && !projeto) {
    return (
      <div className="space-y-6">
        {!embedded && (
          <PageHeader
            title={t('Code review assistido')}
            description={t('Revisão de código guiada com diff, parecer de IA, comentários, perguntas e relatório.')}
          />
        )}
        <div className="space-y-3" aria-busy="true">
          <Skeleton h="h-10" />
          <Skeleton h="h-64" />
        </div>
      </div>
    )
  }

  if (!projeto) {
    return (
      <div className="space-y-6">
        {!embedded && (
          <PageHeader
            title={t('Code review assistido')}
            description={t('Revisão de código guiada com diff, parecer de IA, comentários, perguntas e relatório.')}
          />
        )}
        {erro ? (
          <div role="alert" className={ERRO_CLASSE}>{erro}</div>
        ) : (
          <EmptyState
            icon={<Icon name="search" size={18} />}
            title={t('Nenhum projeto disponível.')}
            description={t('Crie ou selecione um projeto para usar o code review assistido.')}
          />
        )}
      </div>
    )
  }

  return (
    <div className="space-y-6">
      {!embedded && (
        <PageHeader
          title={t('Code review assistido')}
          description={`${projeto.key} · ${projeto.name} — ${t('Revisão de código guiada com diff, parecer de IA, comentários, perguntas e relatório.')}`}
        />
      )}

      {erro && <div role="alert" className={ERRO_CLASSE}>{erro}</div>}

      <CodeReviewSetup
        repoPath={repoPath}
        onRepoPathChange={handleRepoPathChange}
        recentRepos={recentRepos}
        onLoadBranches={carregarBranches}
        loadingBranches={loadingBranches}
        erroBranches={erroBranches}
        branchesInfo={branchesInfo}
        baseBranch={baseBranch}
        onBaseBranchChange={setBaseBranch}
        baseRefOverride={baseRefOverride}
        onBaseRefOverrideChange={setBaseRefOverride}
        targetKind={targetKind}
        onTargetKindChange={setTargetKind}
        headBranch={headBranch}
        onHeadBranchChange={setHeadBranch}
        headRefOverride={headRefOverride}
        onHeadRefOverrideChange={setHeadRefOverride}
        compareMode={compareMode}
        onCompareModeChange={setCompareMode}
        lens={lens}
        onLensChange={setLens}
        taskOptions={taskOptions}
        linkedTaskId={linkedTaskId}
        onLinkedTaskIdChange={setLinkedTaskId}
        todoOptions={todoOptions}
        linkedTodoId={linkedTodoId}
        onLinkedTodoIdChange={setLinkedTodoId}
        onCreate={criarSessao}
        creating={creating}
      />

      <div className="grid gap-4 md:grid-cols-2">
        <Card padding="md">
          <CardHeader
            title={t('Pasta de destino dos relatórios')}
            description={t('Os relatórios exportados em .md são gravados nesta pasta.')}
          />
          <div className="mt-3 flex flex-col gap-2 sm:flex-row">
            <div className="min-w-0 flex-1">
              <Input
                value={destino}
                onChange={(e) => setDestino(e.target.value)}
                placeholder="/home/.../reviews"
                aria-label={t('Pasta de destino dos relatórios')}
              />
            </div>
            <Button variant="secondary" onClick={salvarDestino} loading={salvandoDestino} disabled={salvandoDestino}>
              {t('Salvar pasta')}
            </Button>
          </div>
        </Card>

        <Card padding="md">
          <CardHeader
            title={t('Histórico de revisões')}
            action={
              <Button variant="ghost" size="sm" onClick={recarregarHistorico} disabled={carregandoHistorico}>
                {t('Atualizar')}
              </Button>
            }
          />
          {carregandoHistorico && sessions.length === 0 ? (
            <div className="mt-3 space-y-2" aria-busy="true">
              <Skeleton h="h-10" />
              <Skeleton h="h-10" />
            </div>
          ) : sessions.length === 0 ? (
            <p className="mt-3 text-sm text-fg-muted">{t('Nenhuma revisão ainda.')}</p>
          ) : (
            <ul className="mt-3 max-h-72 space-y-1.5 overflow-auto pr-1">
              {sessions.map((item) => {
                const active = session?.id === item.id
                const targetLabel = item.targetKind === 'worktree' || !item.headRef
                  ? t('working tree')
                  : item.headRef
                const title = `${item.baseRef || '?'} → ${targetLabel}`
                const count = item.fileCount != null ? tf('{n} arquivos', { n: item.fileCount }) : ''
                return (
                  <li key={item.id}>
                    <div className={`flex items-center gap-1 rounded-md border ${active ? 'border-accent bg-accent-soft/50' : 'border-border bg-surface'}`}>
                      <button
                        type="button"
                        onClick={() => abrirSessao(item.id)}
                        disabled={sessionLoadingId === item.id}
                        className="min-w-0 flex-1 rounded-md px-2.5 py-2 text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent/30"
                      >
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span className="font-mono text-xs font-semibold text-fg">#{item.id}</span>
                          <span className="truncate text-sm font-medium text-fg" title={title}>{title}</span>
                          {item.round != null && (
                            <Badge variant="accent">{tf('Rodada {n}', { n: item.round })}</Badge>
                          )}
                        </div>
                        <div className="mt-0.5 flex flex-wrap items-center gap-1.5 text-xs text-fg-muted">
                          {item.createdAt && <span>{formatDateTime(item.createdAt)}</span>}
                          {count && <span>· {count}</span>}
                          {item.reviewedCount != null && (
                            <span>· {tf('{n} revisados', { n: item.reviewedCount })}</span>
                          )}
                          {sessionLoadingId === item.id && <span>· {t('Abrindo…')}</span>}
                        </div>
                      </button>
                      <Button
                        variant="ghost"
                        iconOnly
                        size="sm"
                        aria-label={t('Excluir revisão')}
                        title={t('Excluir revisão')}
                        disabled={excluindoId === item.id}
                        onClick={() => setConfirmDelete(item.id)}
                      >
                        <Icon name="close" size={14} />
                      </Button>
                    </div>
                  </li>
                )
              })}
            </ul>
          )}
        </Card>
      </div>

      {sessionLoadingId != null && !session && (
        <div className="space-y-2" aria-busy="true">
          <Skeleton h="h-8" />
          <Skeleton h="h-40" />
        </div>
      )}

      {session && (
        <>
          <SessionHeader
            session={session}
            revising={revising}
            generatingReport={generatingReport}
            savingFolder={savingFolder}
            attaching={attaching}
            exportUrl={codeReviewExportUrl(projeto.id, session.id, false)}
            onRevision={atualizarRevisao}
            onGenerateReport={gerarRelatorio}
            onSaveFolder={salvarNaPasta}
            onAttach={iniciarAnexo}
            onClose={fecharSessao}
            linkedTaskLabel={linkedTaskLabel}
            linkedTodoLabel={linkedTodoLabel}
          />

          <div className="grid gap-4 lg:grid-cols-[20rem_minmax(0,1fr)] lg:items-start">
            <FileList
              files={session.files || []}
              selectedFileId={selectedFileId}
              onSelect={setSelectedFileId}
              delta={session.delta}
            />

            <div className="min-w-0 space-y-4">
              {selectedFile ? (
                <>
                  <Card padding="md">
                    <DiffViewer
                      file={selectedFile}
                      diffState={diffs[selectedFile.id] || { loading: true, data: null, error: '' }}
                      comments={comments}
                      commentsLoading={commentsLoading}
                      onCreateComment={addComment}
                      onUpdateComment={updateComment}
                      onDeleteComment={removeComment}
                      onRetry={() => retryDiff(selectedFile.id)}
                    />
                  </Card>
                  <FileOpinionPanel
                    key={selectedFile.id}
                    projectId={projeto.id}
                    sessionId={session.id}
                    session={session}
                    file={selectedFile}
                    defaultLens={lens}
                    aiBusy={!!fileAiBusy[selectedFile.id]}
                    fileError={fileErrors[selectedFile.id] || ''}
                    onPatchFile={patchFile}
                    onReviewFile={reviewFileWithAI}
                  />
                </>
              ) : (
                <Card padding="md">
                  <EmptyState
                    icon={<Icon name="layers" size={18} />}
                    title={t('Nenhum arquivo para revisar.')}
                    description={t('Esta revisão não tem arquivos no diff ou todos foram removidos.')}
                  />
                </Card>
              )}
            </div>
          </div>

          <ReportPanel
            session={session}
            generating={generatingReport}
            savingField={savingField}
            savingFolder={savingFolder}
            exportUrl={codeReviewExportUrl(projeto.id, session.id, false)}
            onGenerate={gerarRelatorio}
            onSaveField={salvarCampoRelatorio}
            onSaveFolder={salvarNaPasta}
          />
        </>
      )}

      <Dialog
        open={attachOpen}
        onOpenChange={(open) => {
          if (!open && !attaching) setAttachOpen(false)
        }}
        title={t('Anexar revisão')}
        description={t('A revisão será anexada ao card vinculado. Deseja incluir também as observações no TODO vinculado?')}
        size="sm"
        footer={
          <>
            <Button
              variant="secondary"
              disabled={attaching}
              onClick={() => setAttachOpen(false)}
            >
              {t('Cancelar')}
            </Button>
            <Button
              variant="secondary"
              loading={attaching && attachChoice === 'card'}
              disabled={attaching}
              onClick={() => anexarRevisao(false)}
            >
              {t('Anexar só ao card')}
            </Button>
            <Button
              loading={attaching && attachChoice === 'todo'}
              disabled={attaching}
              onClick={() => anexarRevisao(true)}
            >
              {t('Sim, incluir no TODO')}
            </Button>
          </>
        }
      />

      <ConfirmDialog
        open={confirmDelete != null}
        onOpenChange={(open) => { if (!open) setConfirmDelete(null) }}
        title={t('Excluir esta revisão?')}
        description={t('A sessão de revisão e seus dados serão removidos.')}
        confirmLabel={t('Excluir')}
        cancelLabel={t('Cancelar')}
        tone="danger"
        onConfirm={() => excluirSessao(confirmDelete)}
        loading={excluindoId != null}
      />
    </div>
  )
}
