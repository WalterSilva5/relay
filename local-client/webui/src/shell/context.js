// Contexto ativo do shell: workspace -> projeto ativo e projeto -> sprint ativa.
// O mapa fica em localStorage e cada mudança emite um CustomEvent para as
// páginas/componentes reagirem sem recarregar a aplicação.

export const PROJECT_CHANGED_EVENT = 'relay:project-changed'
export const SPRINT_CHANGED_EVENT = 'relay:sprint-changed'
export const ACTIVE_PROJECT_KEY = 'relay.activeProjectByWs'
export const ACTIVE_SPRINT_KEY = 'relay.activeSprintByProject'

function readMap(key) {
  try {
    const raw = JSON.parse(localStorage.getItem(key) || '{}')
    return raw && typeof raw === 'object' && !Array.isArray(raw) ? raw : {}
  } catch {
    return {}
  }
}

function writeMap(key, map) {
  try {
    localStorage.setItem(key, JSON.stringify(map))
  } catch {
    /* modo privado ou storage indisponível */
  }
}

export function getActiveProjectId(wsId) {
  if (wsId == null || wsId === '') return null
  const map = readMap(ACTIVE_PROJECT_KEY)
  const value = map[String(wsId)]
  return value == null || value === '' ? null : String(value)
}

export function setActiveProjectId(wsId, projectId) {
  if (wsId == null || wsId === '') return
  const map = readMap(ACTIVE_PROJECT_KEY)
  const hasValue = projectId != null && String(projectId) !== ''
  if (hasValue) map[String(wsId)] = String(projectId)
  else delete map[String(wsId)]
  writeMap(ACTIVE_PROJECT_KEY, map)
  if (typeof window !== 'undefined') {
    window.dispatchEvent(new CustomEvent(PROJECT_CHANGED_EVENT, {
      detail: {
        workspaceId: String(wsId),
        projectId: hasValue ? String(projectId) : null,
      },
    }))
  }
}

export function getActiveSprintId(projectId) {
  if (projectId == null || projectId === '') return null
  const map = readMap(ACTIVE_SPRINT_KEY)
  const value = map[String(projectId)]
  return value == null || value === '' ? null : String(value)
}

export function setActiveSprintId(projectId, sprintId) {
  if (projectId == null || projectId === '') return
  const map = readMap(ACTIVE_SPRINT_KEY)
  const hasValue = sprintId != null && String(sprintId) !== ''
  if (hasValue) map[String(projectId)] = String(sprintId)
  else delete map[String(projectId)]
  writeMap(ACTIVE_SPRINT_KEY, map)
  if (typeof window !== 'undefined') {
    window.dispatchEvent(new CustomEvent(SPRINT_CHANGED_EVENT, {
      detail: {
        projectId: String(projectId),
        sprintId: hasValue ? String(sprintId) : null,
      },
    }))
  }
}
