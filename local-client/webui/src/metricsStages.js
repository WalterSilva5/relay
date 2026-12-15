// Estágios de coluna — espelho JS de `relay/dimensions.py::stage_kind_for_column`.
// Fonte de verdade é o backend (o summary/dimensions devolve `columnKinds`);
// estes conjuntos existem para o cálculo local imediato do board (antes do
// fetch) e precisam acompanhar o Python ao mudar qualquer nome de estágio.
//
// Glossário (vale para UI, PDF, roadmap e agentes):
// - em teste (`done`): conclusão formal + In Test/Verified/Accepted;
// - testado (`tested`): Verified em diante (já passou pelo In Test);
// - dev concluído: Dev Box ou depois; conclusão formal (`done_at`,
//   sprint `progress`): só a coluna de conclusão.
export function normalizeStageName(name) {
  return String(name || '')
    .toLowerCase()
    .normalize('NFD')
    .replace(/[̀-ͯ]/g, '')
    .replace(/[^a-z0-9]/g, '')
}

// Em teste = conclusão formal + estágios de teste/aceite. Dev Box NÃO entra.
export const DELIVERED_STAGES = new Set([
  'intest', 'emteste', 'intestes', 'emtestes',
  'verified', 'verificado', 'verificada',
  'accepted', 'aceito', 'aceita',
])

// Testado = Verified em diante (já passou pelo In Test). Subconjunto do entregue.
export const TESTED_STAGES = new Set([
  'verified', 'verificado', 'verificada',
  'accepted', 'aceito', 'aceita',
])

// Classificação explícita da coluna (igual ao backend): done > tested >
// delivered > development > flow. Prefira `columnKinds` do summary quando
// disponível; use isto só para o cálculo local imediato.
export function stageKindForColumn(col) {
  if (col?.isDone) return 'done'
  const slug = normalizeStageName(col?.name)
  if (TESTED_STAGES.has(slug)) return 'tested'
  if (DELIVERED_STAGES.has(slug)) return 'delivered'
  if (slug === 'devbox') return 'development'
  return 'flow'
}
