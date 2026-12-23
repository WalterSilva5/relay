import axios from 'axios'

// Em dev o proxy do vite manda /api -> 9777; em prod a FastAPI serve tudo na mesma origem.
export const api = axios.create({ baseURL: '/api' })

// Workspaces
export const getWorkspaces = () => api.get('/workspaces').then((r) => r.data)
export const setActiveWorkspace = (id) => api.post('/workspaces/active', { id }).then((r) => r.data)
export const createWorkspace = (body) => api.post('/workspaces', body).then((r) => r.data)

// Projetos / board
export const getProjects = () => api.get('/projects').then((r) => r.data)
export const createProject = (body) => api.post('/projects', body).then((r) => r.data)
export const updateProject = (id, body) => api.patch(`/projects/${id}`, body).then((r) => r.data)
export const deleteProject = (id) => api.delete(`/projects/${id}`).then((r) => r.data)
export const moveProject = (id, targetWorkspaceId) => api.post(`/projects/${id}/move`, { targetWorkspaceId }).then((r) => r.data)
export const getBoard = (projectId, sprintId) =>
  api
    .get(`/projects/${projectId}/board`, { params: sprintId != null ? { sprintId } : {} })
    .then((r) => r.data)

// Normaliza erro da API para string exibível.
// O 422 do portão de evidência/paridade vem como objeto {missing, message} —
// renderizar o objeto direto quebra o React (tela branca).
export const apiError = (e) => {
  const d = e?.response?.data?.detail
  if (d && typeof d === 'object') {
    if (d.message) {
      const falta = (d.missing || []).filter((m) => !d.message.includes(m))
      return falta.length ? `${d.message} (falta: ${falta.join(', ')})` : d.message
    }
    if (d.missing?.length) return `Falta: ${d.missing.join(', ')}`
    try { return JSON.stringify(d) } catch { return String(d) }
  }
  return (typeof d === 'string' && d) || String(e?.message || e)
}

// Tarefas
export const getTask = (code) => api.get(`/tasks/${code}`).then((r) => r.data)
export const createTask = (body) => api.post('/tasks', body).then((r) => r.data)
export const updateTask = (code, body) => api.patch(`/tasks/${code}`, body).then((r) => r.data)
// Toda mudança de coluna exige a motivação (vira comentário MOVE no card);
// sem ela a API responde 422 — não existe movimento em massa sem justificativa.
export const moveTask = (code, columnId, note) =>
  api.post(`/tasks/${code}/move`, { columnId, note }).then((r) => r.data)
export const archiveTask = (code) => api.post(`/tasks/${code}/archive`).then((r) => r.data)
export const unarchiveTask = (code) => api.post(`/tasks/${code}/unarchive`).then((r) => r.data)
export const getArchived = (projectId) => api.get(`/projects/${projectId}/archived`).then((r) => r.data)

// Sprints
export const getSprints = (projectId) => api.get(`/projects/${projectId}/sprints`).then((r) => r.data)
export const createSprint = (projectId, body) =>
  api.post(`/projects/${projectId}/sprints`, body).then((r) => r.data)
export const updateSprint = (id, body) => api.patch(`/sprints/${id}`, body).then((r) => r.data)
export const completeSprint = (id, body) =>
  api.post(`/sprints/${id}/complete`, body || {}).then((r) => r.data)
export const deleteSprint = (id) => api.delete(`/sprints/${id}`).then((r) => r.data)
export const getSprintRetro = (id) => api.get(`/sprints/${id}/retrospective`).then((r) => r.data)
export const generateSprintRetro = (id) => api.post(`/sprints/${id}/retrospective`).then((r) => r.data)
export const createRetroActions = (id, titles) =>
  api.post(`/sprints/${id}/retrospective/actions`, { titles }).then((r) => r.data)

// Checklist
export const addChecklist = (code, title) => api.post(`/tasks/${code}/checklist`, { title }).then((r) => r.data)
export const toggleChecklist = (id) => api.patch(`/tasks/checklist/${id}/toggle`).then((r) => r.data)
export const deleteChecklist = (id) => api.delete(`/tasks/checklist/${id}`).then((r) => r.data)

// Comentários
export const getComments = (taskId) => api.get('/comments', { params: { taskId } }).then((r) => r.data)
export const addComment = (taskId, body, type = 'COMMENT') =>
  api.post('/comments', { taskId, body, type }).then((r) => r.data)

// Labels
export const getLabels = () => api.get('/labels').then((r) => r.data)
export const createLabel = (name, color) => api.post('/labels', { name, color }).then((r) => r.data)
export const deleteLabel = (id) => api.delete(`/labels/${id}`).then((r) => r.data)

// TODOs
export const TODOS_CHANGED_EVENT = 'relay:todos-changed'
export const TODOS_REFRESH_EVENT = 'relay:todos-refresh'
const emitTodosChanged = () => {
  if (typeof window !== 'undefined') window.dispatchEvent(new Event(TODOS_CHANGED_EVENT))
}
export const requestTodosRefresh = () => {
  if (typeof window !== 'undefined') window.dispatchEvent(new Event(TODOS_REFRESH_EVENT))
}
export const getTodos = () => api.get('/todos').then((r) => r.data)
export const addTodo = (body) =>
  api.post('/todos', typeof body === 'string' ? { text: body } : body)
    .then((r) => { emitTodosChanged(); return r.data })
export const updateTodo = (id, body) =>
  api.patch(`/todos/${id}`, body).then((r) => { emitTodosChanged(); return r.data })
export const deleteTodo = (id) =>
  api.delete(`/todos/${id}`).then((r) => { emitTodosChanged(); return r.data })
export const getPendingTodos = () => api.get('/todos/pending').then((r) => r.data)
export const getTodosSummary = () => api.get('/todos/summary').then((r) => r.data)

// 1:1 — pessoas, encontros, documentos e IA (fora de projeto)
export const getPeople = () => api.get('/people').then((r) => r.data)
export const createPerson = (body) => api.post('/people', body).then((r) => r.data)
export const updatePerson = (id, body) => api.patch(`/people/${id}`, body).then((r) => r.data)
export const archivePerson = (id) => api.delete(`/people/${id}`).then((r) => r.data)
export const getPersonDocs = (id) => api.get(`/people/${id}/docs`).then((r) => r.data)
export const getPersonDoc = (id, nome) => api.get(`/people/${id}/docs/${encodeURIComponent(nome)}`).then((r) => r.data)
export const getOneOnOnes = (personId) => api.get(`/people/${personId}/one-on-ones`).then((r) => r.data)
export const createOneOnOne = (personId, body = {}) =>
  api.post(`/people/${personId}/one-on-ones`, body).then((r) => r.data)
export const getOneOnOne = (id) => api.get(`/one-on-ones/${id}`).then((r) => r.data)
export const updateOneOnOne = (id, body) => api.patch(`/one-on-ones/${id}`, body).then((r) => r.data)
export const deleteOneOnOne = (id) => api.delete(`/one-on-ones/${id}`).then((r) => r.data)
export const generateOneOnOnePlan = (id) => api.post(`/one-on-ones/${id}/plan`).then((r) => r.data)
export const analyzeOneOnOne = (id, body = {}) => api.post(`/one-on-ones/${id}/analyze`, body).then((r) => r.data)
export const snoozeTodo = (id, minutes = 10) =>
  api.post(`/todos/${id}/snooze`, { minutes }).then((r) => { emitTodosChanged(); return r.data })

// Estudos
export const getStudyPlans = () => api.get('/study/plans').then((r) => r.data)
export const createStudyPlan = (body) => api.post('/study/plans', body).then((r) => r.data)
export const getStudyPlan = (id) => api.get(`/study/plans/${id}`).then((r) => r.data)
export const updateStudyPlan = (id, body) => api.patch(`/study/plans/${id}`, body).then((r) => r.data)
export const getTopics = (planId) => api.get(`/study/plans/${planId}/topics`).then((r) => r.data)
export const addTopic = (planId, body) => api.post(`/study/plans/${planId}/topics`, body).then((r) => r.data)
export const updateTopic = (id, body) => api.patch(`/study/topics/${id}`, body).then((r) => r.data)
export const studyAssistant = (body) => api.post('/study/assistant', body).then((r) => r.data)
export const getStudyDocs = (planId) => api.get(`/study/plans/${planId}/docs`).then((r) => r.data)
export const saveStudyDoc = (planId, body) => api.post(`/study/plans/${planId}/save-doc`, body).then((r) => r.data)
export const createStudyPlanWithFiles = ({ title, category, description = '', files = [] }) => {
  const fd = new FormData()
  fd.append('title', title)
  fd.append('category', category)
  if (description) fd.append('description', description)
  for (const f of files) fd.append('files', f)
  return api.post('/study/plans/with-files', fd).then((r) => r.data)
}

// Nota do dia (aba TODOs)
export const getDaily = (date) => api.get(`/daily/${date}`).then((r) => r.data)
export const saveDaily = (date, body) => api.put(`/daily/${date}`, { body }).then((r) => r.data)
export const genDailyReport = (date) => api.post(`/daily/${date}/report`).then((r) => r.data)
export const getDailyActivity = (date) => api.get(`/daily/${date}/activity`).then((r) => r.data)

// Dashboard / métricas / atividade
export const getMetrics = () => api.get('/projects/metrics').then((r) => r.data)
// Relatório de métricas do projeto em PDF
export const metricsPdfUrl = (projectId, exclude) =>
  `/api/projects/${projectId}/metrics/export.pdf${exclude?.length ? `?exclude=${exclude.join(',')}` : ''}`
export const saveMetricsPdf = (projectId, body) =>
  api.post(`/projects/${projectId}/metrics/export-save`, body || {}).then((r) => r.data)
export const getMetricsDimensions = (projectId, exclude, excludeDeprioritized = false) => {
  const params = {}
  if (exclude?.length) params.exclude = exclude.join(',')
  if (excludeDeprioritized) params.excludeDeprioritized = true
  return api.get(`/projects/${projectId}/metrics/dimensions`, { params }).then((r) => r.data)
}
// Contrato único de métricas (overall + modules/sprints/milestones/next + flags).
// Mesmos filtros dos endpoints legados; a UI usa excludeDeprioritized=true
// por padrão (igual à rotina automática de PDF).
export const getMetricsSummary = (projectId, exclude, excludeDeprioritized = false) => {
  const params = {}
  if (exclude?.length) params.exclude = exclude.join(',')
  if (excludeDeprioritized) params.excludeDeprioritized = true
  return api.get(`/projects/${projectId}/metrics/summary`, { params }).then((r) => r.data)
}
// Roadmap visual automático (trilhas por módulo, fases e marcos)
export const getProjectRoadmap = (projectId, exclude, excludeDeprioritized = true) => {
  const params = {}
  if (exclude?.length) params.exclude = exclude.join(',')
  if (excludeDeprioritized) params.excludeDeprioritized = true
  else if (excludeDeprioritized === false) params.excludeDeprioritized = false
  return api.get(`/projects/${projectId}/roadmap`, { params }).then((r) => r.data)
}
export const getMetricsStages = (projectId, exclude, excludeDeprioritized = false) => {
  const params = {}
  if (exclude?.length) params.exclude = exclude.join(',')
  if (excludeDeprioritized) params.excludeDeprioritized = true
  return api.get(`/projects/${projectId}/metrics/stages`, { params }).then((r) => r.data)
}
export const getDailyAdvance = (projectId, refresh) =>
  api.get(`/projects/${projectId}/metrics/daily-advance`, { params: refresh ? { refresh: 1 } : {} }).then((r) => r.data)
export const getFollowup = (projectId, refresh) =>
  api.get(`/projects/${projectId}/followup`, { params: refresh ? { refresh: 1 } : {} }).then((r) => r.data)
export const getFollowupNote = (projectId, date) =>
  api.get(`/projects/${projectId}/followup/note`, { params: date ? { date } : {} }).then((r) => r.data)
export const saveFollowupNote = (projectId, body) =>
  api.put(`/projects/${projectId}/followup/note`, body).then((r) => r.data)
export const getDailySummary = (projectId, date, refresh) => {
  const params = refresh ? { date, refresh: 1 } : { date }
  return api.get(`/projects/${projectId}/metrics/daily-summary`, { params }).then((r) => r.data)
}
export const saveDailySummary = (projectId, date) =>
  api.post(`/projects/${projectId}/metrics/daily-summary`, { date }).then((r) => r.data)
export const getActivity = (limit = 15) => api.get('/activity', { params: { limit } }).then((r) => r.data)

// Assistente
export const assistantChat = (messages, profile) =>
  api.post('/assistant/chat', { messages, ...(profile ? { profile } : {}) }).then((r) => r.data)
export const getAiProfiles = () => api.get('/ai/profiles').then((r) => r.data)

// Configurações
export const getSettings = () => api.get('/settings').then((r) => r.data)
export const updateSettings = (body) => api.put('/settings', body).then((r) => r.data)

// Provedores de IA (mesma checagem do desktop)
export const testAiConnection = (body) => api.post('/ai/test-connection', body).then((r) => r.data)
export const listAiModels = (body) => api.post('/ai/models', body).then((r) => r.data)
export const verifyAiModel = (body) => api.post('/ai/verify-model', body).then((r) => r.data)

// Biblioteca — snippets & prompts
export const getSnippets = (params = {}) => api.get('/snippets', { params }).then((r) => r.data)
export const createSnippet = (body) => api.post('/snippets', body).then((r) => r.data)
export const updateSnippet = (id, body) => api.put(`/snippets/${id}`, body).then((r) => r.data)
export const useSnippet = (id) => api.post(`/snippets/${id}/use`).then((r) => r.data)
export const deleteSnippet = (id) => api.delete(`/snippets/${id}`).then((r) => r.data)

// Biblioteca — runbooks / comandos
export const getRunbooks = (params = {}) => api.get('/runbooks', { params }).then((r) => r.data)
export const createRunbook = (body) => api.post('/runbooks', body).then((r) => r.data)
export const updateRunbook = (id, body) => api.put(`/runbooks/${id}`, body).then((r) => r.data)
export const useRunbook = (id) => api.post(`/runbooks/${id}/use`).then((r) => r.data)
export const deleteRunbook = (id) => api.delete(`/runbooks/${id}`).then((r) => r.data)

// Importar TODO/FIXME do código
export const scanTodos = (body) => api.post('/code/scan-todos', body).then((r) => r.data)
export const importTodos = (body) => api.post('/code/import-todos', body).then((r) => r.data)

// Triagem de bugs
export const triageBug = (body) => api.post('/bugs/triage', body).then((r) => r.data)

// Code review assistant
export const codeReview = (body) => api.post('/code/review', body).then((r) => r.data)

// Cockpit de Git/PR
export const gitStatus = (path, prs = true) =>
  api.get('/git/status', { params: { path, prs } }).then((r) => r.data)

// Time tracking
export const getTimeLogs = (limit = 50) => api.get('/timelogs', { params: { limit } }).then((r) => r.data)
export const logTime = (body) => api.post('/timelogs', body).then((r) => r.data)
export const deleteTimeLog = (id) => api.delete(`/timelogs/${id}`).then((r) => r.data)
export const patchTimeLog = (id, body) => api.patch(`/timelogs/${id}`, body).then((r) => r.data)
export const getCalendar = (month) => api.get('/calendar', { params: { month } }).then((r) => r.data)
export const saveCalendarSettings = (body) => api.put('/calendar/settings', body).then((r) => r.data)
export const addHoliday = (body) => api.post('/calendar/holidays', body).then((r) => r.data)
export const deleteHoliday = (id) => api.delete(`/calendar/holidays/${id}`).then((r) => r.data)
export const listHolidays = () => api.get('/calendar/holidays').then((r) => r.data)

// Testador de API (mini-Postman)
export const getApiRequests = (params = {}) => api.get('/http-requests', { params }).then((r) => r.data)
export const createApiRequest = (body) => api.post('/http-requests', body).then((r) => r.data)
export const updateApiRequest = (id, body) => api.put(`/http-requests/${id}`, body).then((r) => r.data)
export const deleteApiRequest = (id) => api.delete(`/http-requests/${id}`).then((r) => r.data)
export const runApiRequest = (body) => api.post('/http-requests/run', body).then((r) => r.data)
export const getApiHistory = (params = {}) => api.get('/http-requests/history', { params }).then((r) => r.data)

// Digest proativo (standup)
export const getDigest = (days = 1) => api.get('/digest', { params: { days } }).then((r) => r.data)
export const postBulletList = (body) => api.post('/bullet-list', body).then((r) => r.data)

// Coach proativo (dicas do agente ao longo do dia)
export const getCoachTip = () => api.get('/coach/tip').then((r) => r.data)
export const getCoachConfig = () => api.get('/coach/config').then((r) => r.data)
export const putCoachConfig = (body) => api.put('/coach/config', body).then((r) => r.data)

// Tradutor
export const translateText = (body) => api.post('/translate', body).then((r) => r.data)

// Base de conhecimento (2º cérebro)
export const getKbNotes = (params = {}) => api.get('/kb/notes', { params }).then((r) => r.data)
export const createKbNote = (body) => api.post('/documents', { ...body, type: 'KB' }).then((r) => r.data)
export const updateKbNote = (id, body) => api.put(`/documents/${id}`, body).then((r) => r.data)
export const deleteKbNote = (id) => api.delete(`/documents/${id}`).then((r) => r.data)
export const kbAsk = (body) => api.post('/kb/ask', body).then((r) => r.data)

// Épicos (agrupadores temáticos de cards)
export const getEpics = (projectId) => api.get(`/projects/${projectId}/epics`).then((r) => r.data)
export const createEpic = (projectId, body) => api.post(`/projects/${projectId}/epics`, body).then((r) => r.data)
export const updateEpic = (id, body) => api.patch(`/epics/${id}`, body).then((r) => r.data)
export const deleteEpic = (id) => api.delete(`/epics/${id}`).then((r) => r.data)
export const attachEpic = (epicId, taskId) => api.post(`/epics/${epicId}/tasks/${taskId}`).then((r) => r.data)
export const detachEpic = (epicId, taskId) => api.delete(`/epics/${epicId}/tasks/${taskId}`).then((r) => r.data)

// Goals (objetivos com progresso e contagem regressiva)
export const getGoals = (projectId) => api.get(`/projects/${projectId}/goals`).then((r) => r.data)
export const createGoal = (projectId, body) => api.post(`/projects/${projectId}/goals`, body).then((r) => r.data)
export const getGoal = (id) => api.get(`/goals/${id}`).then((r) => r.data)
export const updateGoal = (id, body) => api.patch(`/goals/${id}`, body).then((r) => r.data)
export const deleteGoal = (id) => api.delete(`/goals/${id}`).then((r) => r.data)

// Responsáveis (membros do projeto + métricas por pessoa)
export const getMembers = (projectId) => api.get(`/projects/${projectId}/members`).then((r) => r.data)
export const createMember = (projectId, body) => api.post(`/projects/${projectId}/members`, body).then((r) => r.data)
export const deleteMember = (id) => api.delete(`/members/${id}`).then((r) => r.data)

// Atalhos / links do projeto
export const getLinks = (projectId) => api.get(`/projects/${projectId}/links`).then((r) => r.data)
export const createLink = (projectId, body) => api.post(`/projects/${projectId}/links`, body).then((r) => r.data)
export const updateLink = (id, body) => api.patch(`/links/${id}`, body).then((r) => r.data)
export const deleteLink = (id) => api.delete(`/links/${id}`).then((r) => r.data)
export const reorderLinks = (projectId, orderedIds) => api.post(`/projects/${projectId}/links/reorder`, { orderedIds }).then((r) => r.data)

// Daily do projeto (registro de trabalho por dia)
export const getProject = (id) => api.get(`/projects/${id}`).then((r) => r.data)
export const getProjectDailyDocs = (projectId) =>
  api.get(`/projects/${projectId}/daily-docs`).then((r) => r.data)
export const getProjectDailyDoc = (projectId, path) =>
  api.get(`/projects/${projectId}/daily-docs/content`, { params: { path } }).then((r) => r.data)
export const getProjectDaily = (projectId, params = {}) =>
  api.get(`/projects/${projectId}/daily`, { params }).then((r) => r.data)
export const createProjectDaily = (projectId, body) =>
  api.post(`/projects/${projectId}/daily`, body).then((r) => r.data)
export const getProjectDailyEntry = (id) => api.get(`/project-daily/${id}`).then((r) => r.data)
export const updateProjectDaily = (id, body) => api.patch(`/project-daily/${id}`, body).then((r) => r.data)
export const deleteProjectDaily = (id) => api.delete(`/project-daily/${id}`).then((r) => r.data)
export const getProjectDailySummary = (projectId, params = {}) =>
  api.get(`/projects/${projectId}/daily/summary`, { params }).then((r) => r.data)
export const exportProjectDaily = (projectId, date) =>
  api.get(`/projects/${projectId}/daily/export`, { params: { date } }).then((r) => r.data)
export const importProjectDaily = (projectId, body) =>
  api.post(`/projects/${projectId}/daily/import`, body).then((r) => r.data)

export const getHealth = () => api.get('/health').then((r) => r.data)

// Build desta interface. Deve acompanhar relay/api/app.py::BUILD_ID:
// se o servidor responder outro valor, a janela está desatualizada e
// precisa de reload (o app desktop não recarrega sozinho ao reabrir).
export const BUILD_ID = '20261207-08'
export const checkVersion = () =>
  getHealth()
    .then((h) => ({ ok: !h?.build || h.build === BUILD_ID, server: h?.build || null }))
    .catch(() => ({ ok: true, server: null }))

// Reuniões (gravações do app desktop)
export const listRecordings = (params) => api.get('/recordings', { params }).then((r) => r.data)
export const getRecording = (id) => api.get(`/recordings/${id}`).then((r) => r.data)
export const updateRecording = (id, body) => api.patch(`/recordings/${id}`, body).then((r) => r.data)
export const deleteRecording = (id) => api.delete(`/recordings/${id}`).then((r) => r.data)
export const archiveRecording = (id, archived) => api.post(`/recordings/${id}/archive`, { archived }).then((r) => r.data)
export const recordingExportUrl = (id, format = 'md') => `/api/recordings/${id}/export?format=${format}`
export const recordingAudioUrl = (id) => `/api/recordings/${id}/audio`

// Backup do banco
export const createBackup = (all = false) =>
  api.post('/backup', null, { params: all ? { all: 1 } : {} }).then((r) => r.data)
export const listBackups = () => api.get('/backup').then((r) => r.data)
export const backupDownloadUrl = (file) => `/api/backup/${encodeURIComponent(file)}`

// Time — report semanal por membro
export const getTeamWeekly = (projectId, week) =>
  api.get(`/projects/${projectId}/team/weekly`, { params: week ? { week } : {} }).then((r) => r.data)
export const saveTeamNote = (projectId, body) =>
  api.put(`/projects/${projectId}/team/notes`, body).then((r) => r.data)
export const teamReportUrl = (projectId, week, anonymized = false) => {
  const p = new URLSearchParams()
  if (week) p.set('week', week)
  if (anonymized) p.set('anonymized', '1')
  return `/api/projects/${projectId}/team/weekly/export?${p.toString()}`
}

// Reviews semanais manuais (avaliação por pessoa)
export const getReviews = (projectId, params = {}) =>
  api.get(`/projects/${projectId}/reviews`, { params }).then((r) => r.data)

// Reviews de PR (vinculados ao board/projeto)
export const getPrReviews = (projectId, params = {}) =>
  api.get(`/projects/${projectId}/pr-reviews`, { params }).then((r) => r.data)
export const createPrReview = (projectId, body) =>
  api.post(`/projects/${projectId}/pr-reviews`, body).then((r) => r.data)
export const getPrReview = (projectId, id) =>
  api.get(`/projects/${projectId}/pr-reviews/${id}`).then((r) => r.data)
export const updatePrReview = (projectId, id, body) =>
  api.patch(`/projects/${projectId}/pr-reviews/${id}`, body).then((r) => r.data)
export const duplicatePrReview = (projectId, id) =>
  api.post(`/projects/${projectId}/pr-reviews/${id}/duplicate`).then((r) => r.data)
export const sendPrReview = (projectId, id) =>
  api.post(`/projects/${projectId}/pr-reviews/${id}/send`).then((r) => r.data)
export const reopenPrReview = (projectId, id) =>
  api.post(`/projects/${projectId}/pr-reviews/${id}/reopen`).then((r) => r.data)
export const prReviewExportUrl = (projectId, id) =>
  `/api/projects/${projectId}/pr-reviews/${id}/export.md`
export const getPrDiff = (projectId, params) =>
  api.get(`/projects/${projectId}/pr-reviews/diff`, { params }).then((r) => r.data)
export const createReview = (projectId, body) =>
  api.post(`/projects/${projectId}/reviews`, body).then((r) => r.data)
export const getReview = (projectId, id) =>
  api.get(`/projects/${projectId}/reviews/${id}`).then((r) => r.data)
export const updateReview = (projectId, id, body) =>
  api.patch(`/projects/${projectId}/reviews/${id}`, body).then((r) => r.data)
export const duplicateReview = (projectId, id) =>
  api.post(`/projects/${projectId}/reviews/${id}/duplicate`).then((r) => r.data)
export const sendReview = (projectId, id) =>
  api.post(`/projects/${projectId}/reviews/${id}/send`).then((r) => r.data)
export const reopenReview = (projectId, id) =>
  api.post(`/projects/${projectId}/reviews/${id}/reopen`).then((r) => r.data)
export const reviewExportUrl = (projectId, id) =>
  `/api/projects/${projectId}/reviews/${id}/export.md`

// Code review assistido (comparação de branches/working tree)
export const getCodeReviewBranches = (projectId, repoPath) =>
  api.get(`/projects/${projectId}/code-review/branches`, { params: { repo_path: repoPath } }).then((r) => r.data)
export const listCodeReviewSessions = (projectId) =>
  api.get(`/projects/${projectId}/code-review/sessions`).then((r) => r.data)
export const createCodeReviewSession = (projectId, body) =>
  api.post(`/projects/${projectId}/code-review/sessions`, body).then((r) => r.data)
export const getCodeReviewSession = (projectId, sessionId) =>
  api.get(`/projects/${projectId}/code-review/sessions/${sessionId}`).then((r) => r.data)
export const deleteCodeReviewSession = (projectId, sessionId) =>
  api.delete(`/projects/${projectId}/code-review/sessions/${sessionId}`).then((r) => r.data)
export const createCodeReviewRevision = (projectId, sessionId) =>
  api.post(`/projects/${projectId}/code-review/sessions/${sessionId}/revision`).then((r) => r.data)
export const getCodeReviewDiff = (projectId, sessionId, fileId) =>
  api.get(`/projects/${projectId}/code-review/sessions/${sessionId}/files/${fileId}/diff`).then((r) => r.data)
export const reviewCodeReviewFile = (projectId, sessionId, fileId, body) =>
  api.post(`/projects/${projectId}/code-review/sessions/${sessionId}/files/${fileId}/review`, body).then((r) => r.data)
export const updateCodeReviewFile = (projectId, sessionId, fileId, body) =>
  api.patch(`/projects/${projectId}/code-review/sessions/${sessionId}/files/${fileId}`, body).then((r) => r.data)
export const listCodeReviewComments = (projectId, sessionId) =>
  api.get(`/projects/${projectId}/code-review/sessions/${sessionId}/comments`).then((r) => r.data)
export const createCodeReviewComment = (projectId, sessionId, fileId, body) =>
  api.post(`/projects/${projectId}/code-review/sessions/${sessionId}/files/${fileId}/comments`, body).then((r) => r.data)
export const updateCodeReviewComment = (projectId, sessionId, commentId, body) =>
  api.patch(`/projects/${projectId}/code-review/sessions/${sessionId}/comments/${commentId}`, body).then((r) => r.data)
export const deleteCodeReviewComment = (projectId, sessionId, commentId) =>
  api.delete(`/projects/${projectId}/code-review/sessions/${sessionId}/comments/${commentId}`).then((r) => r.data)
export const listCodeReviewQuestions = (projectId, sessionId) =>
  api.get(`/projects/${projectId}/code-review/sessions/${sessionId}/questions`).then((r) => r.data)
export const askCodeReviewQuestion = (projectId, sessionId, body) =>
  api.post(`/projects/${projectId}/code-review/sessions/${sessionId}/questions`, body).then((r) => r.data)
export const updateCodeReviewQuestion = (projectId, sessionId, questionId, body) =>
  api.patch(`/projects/${projectId}/code-review/sessions/${sessionId}/questions/${questionId}`, body).then((r) => r.data)
export const deleteCodeReviewQuestion = (projectId, sessionId, questionId) =>
  api.delete(`/projects/${projectId}/code-review/sessions/${sessionId}/questions/${questionId}`).then((r) => r.data)
export const generateCodeReviewReport = (projectId, sessionId) =>
  api.post(`/projects/${projectId}/code-review/sessions/${sessionId}/report`, {}).then((r) => r.data)
export const updateCodeReviewSession = (projectId, sessionId, body) =>
  api.patch(`/projects/${projectId}/code-review/sessions/${sessionId}`, body).then((r) => r.data)
export const codeReviewExportUrl = (projectId, sessionId, save = false) =>
  `/api/projects/${projectId}/code-review/sessions/${sessionId}/export.md${save ? '?save=1' : ''}`
export const attachCodeReview = (projectId, sessionId, body) =>
  api.post(`/projects/${projectId}/code-review/sessions/${sessionId}/attach`, body).then((r) => r.data)

// Análise de reunião com o contexto do projeto
// Gravação ao vivo (hotkey/tray ou botão) — com escolha de contexto
export const getLiveStatus = () => api.get('/recordings/live/status').then((r) => r.data)
// Relatórios automáticos do início do dia (resumo de ontem por projeto)
export const getDailyBriefings = (params = {}) =>
  api.get('/daily-briefings', { params }).then((r) => r.data)
export const getDailyStartupStatus = () => api.get('/daily-startup/status').then((r) => r.data)
export const runDailyStartup = (force = false) =>
  api.post('/daily-startup/run', { force }).then((r) => r.data)
// Uso de IA (telemetria local) e rotina agendada
export const getAiUsage = (days = 7) =>
  api.get('/ai/usage', { params: { days } }).then((r) => r.data)
export const getDailyRoutine = () => api.get('/settings/daily-routine').then((r) => r.data)
export const saveDailyRoutine = (body) =>
  api.put('/settings/daily-routine', body).then((r) => r.data)
export const runDailyRoutine = (action) =>
  api.post('/daily-routine/run', { action }).then((r) => r.data)
// Encerramento do dia (lembretes após as 18h)
// Sincronização na rede (maestro / workspace ativo)
export const getSyncStatus = () => api.get('/sync/status').then((r) => r.data)
export const getSyncPeers = () => api.get('/sync/peers').then((r) => r.data)
export const setSyncPassword = (password) => api.put('/sync/password', { password }).then((r) => r.data)
export const clearSyncPassword = () => api.delete('/sync/password').then((r) => r.data)
export const pullSync = (body) => api.post('/sync/pull', body).then((r) => r.data)
export const pushSync = (body) => api.post('/sync/push', body).then((r) => r.data)

// Lembretes por horário (focados nos TODOs)
export const getRemindersSettings = () => api.get('/settings/reminders').then((r) => r.data)
export const saveRemindersSettings = (body) => api.put('/settings/reminders', body).then((r) => r.data)
export const getDueReminders = () => api.get('/reminders/due').then((r) => r.data)
export const dismissReminder = (id) => api.post(`/reminders/${encodeURIComponent(id)}/dismiss`).then((r) => r.data)

// Para Hoje: briefing de abertura do dia, itens e lembretes
export const getTodayBriefing = (projectId, force = false) =>
  api.get('/today/briefing', { params: { projectId, ...(force ? { force: 'true' } : {}) } }).then((r) => r.data)
export const markTodayBriefingSeen = (projectId) =>
  api.post('/today/briefing/seen', { projectId }).then((r) => r.data)
export const saveTodayPlan = (body) =>
  api.post('/today/plan', body).then((r) => { emitTodosChanged(); return r.data })
export const getTodayGoal = (refresh = false) =>
  api.get('/today/goal', { params: refresh ? { refresh: 'true' } : {} }).then((r) => r.data)
export const getTodayItems = (date) =>
  api.get('/today/items', { params: date ? { date } : {} }).then((r) => r.data)
export const addTodayItem = (body) =>
  api.post('/today/items', body).then((r) => { emitTodosChanged(); return r.data })
export const updateTodayItem = (id, body) =>
  api.patch(`/today/items/${id}`, body).then((r) => { emitTodosChanged(); return r.data })
export const deleteTodayItem = (id) =>
  api.delete(`/today/items/${id}`).then((r) => { emitTodosChanged(); return r.data })
export const snoozeTodayItem = (id, minutes = 10) =>
  api.post(`/today/items/${id}/snooze`, { minutes }).then((r) => { emitTodosChanged(); return r.data })
export const getTodayDue = () => api.get('/today/due').then((r) => r.data)
export const getDayClosing = () => api.get('/day-closing').then((r) => r.data)
export const closeDay = (body = '') => {
  const payload = typeof body === 'string' ? { note: body } : body || {}
  return api.post('/day-closing', payload).then((r) => r.data)
}
export const askDayClosingQuestions = (dailyDoc) =>
  api.post('/day-closing/questions', { daily_doc: dailyDoc }).then((r) => r.data)
export const summarizeDayClosing = (dailyDoc, answers) =>
  api.post('/day-closing/review', { daily_doc: dailyDoc, answers }).then((r) => r.data)
export const startLiveRecording = (body = {}) =>
  api.post('/recordings/live/start', body).then((r) => r.data)
export const stopLiveRecording = () => api.post('/recordings/live/stop', {}).then((r) => r.data)
export const toOneOnOne = (id) => api.post(`/recordings/${id}/to-one-on-one`, {}).then((r) => r.data)

export const transcribeRecording = (id, body = {}) =>
  api.post(`/recordings/${id}/transcribe`, body).then((r) => r.data)

export const analyzeRecording = (id, body = {}) =>
  api.post(`/recordings/${id}/analyze`, body).then((r) => r.data)

// Memória agentic
export const getMemoryEntries = (params = {}) => api.get('/memory', { params }).then((r) => r.data)
export const getMemoryEntry = (id) => api.get(`/memory/${id}`).then((r) => r.data)
export const createMemoryEntry = (body) => api.post('/memory', body).then((r) => r.data)
export const updateMemoryEntry = (id, body) => api.patch(`/memory/${id}`, body).then((r) => r.data)
export const deleteMemoryEntry = (id) => api.delete(`/memory/${id}`).then((r) => r.data)
export const searchMemory = (body) => api.post('/memory/search', body).then((r) => r.data)
export const askMemory = (body) => api.post('/memory/ask', body).then((r) => r.data)
export const getMemoryStats = () => api.get('/memory/stats').then((r) => r.data)
export const getMemoryKinds = () => api.get('/memory/kinds').then((r) => r.data)

// Praticar inglês (conversação com IA)
export const englishStart = (body) => api.post('/english/start', body).then((r) => r.data)
export const englishMessage = (body) => api.post('/english/message', body).then((r) => r.data)

// Skills para agentes (catálogo somente leitura; instalação é no app desktop)
export const getSkills = () => api.get('/skills').then((r) => r.data)
export const getSkill = (id) => api.get(`/skills/${id}`).then((r) => r.data)
