// Cores visuais dos TODOs: prioridade numérica e proximidade da entrega.
// Regras:
// - prioridade: 1 = vermelho; 2–3 = amarelo; 4+ = azul claro
// - entrega: até 1 dia = vermelho; até 4 dias = amarelo; mais de 4 dias = azul claro
//   (vencido cai em "até 1 dia" = vermelho; concluído não recebe cor de urgência)

export function priorityTone(numero) {
  const n = Number(numero)
  if (!Number.isFinite(n)) return 'info'
  if (n <= 1) return 'danger'
  if (n <= 3) return 'warning'
  return 'info'
}

export const PRIORITY_CARD = {
  danger: {
    row: 'bg-danger-soft/40 hover:bg-danger-soft/60',
    border: 'border-l-danger',
    field: 'danger',
  },
  warning: {
    row: 'bg-warning-soft/40 hover:bg-warning-soft/60',
    border: 'border-l-warning',
    field: 'warning',
  },
  info: {
    row: 'bg-info-soft/35 hover:bg-info-soft/55',
    border: 'border-l-info',
    field: 'info',
  },
}

export function priorityCardClass(numero, done = false) {
  const t = PRIORITY_CARD[priorityTone(numero)] || PRIORITY_CARD.info
  return `${t.row}${done ? ' opacity-60' : ''}`
}

export function priorityBorderClass(numero) {
  const t = PRIORITY_CARD[priorityTone(numero)] || PRIORITY_CARD.info
  return `border-l-4 ${t.border}`
}

export function dueTone(dueAt, done = false) {
  if (!dueAt || done) return null
  const ms = new Date(dueAt).getTime() - Date.now()
  if (!Number.isFinite(ms)) return null
  const dias = ms / 86400000
  if (dias <= 1) return 'danger'
  if (dias <= 4) return 'warning'
  return 'info'
}
