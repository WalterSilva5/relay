import { useMemo, useState } from 'react'
import { t, tf } from '../i18n'
import { Button } from '../ui'

// Mapa mental / fluxograma do roadmap: o projeto no topo ramifica em
// Módulos (trilhas + entregas), Fases (sprints), Marcos (metas/prazo) e
// Próximos. Tudo em SVG direto, com layout determinístico e zoom local.

const W = 1280
const PAD = 24
const TOP = 170
const HUB_H = 54
const NODE_TOP = 240
const SPINE = 20
const INDENT = 34
const COL_GAP = 20
const MODULE_W = 440
const SIDE_W = 244
const EMPTY_H = 54

const STATUS = {
  done: { label: 'Entregue', color: 'var(--color-success)', bar: 'fill-success', dot: 'bg-success' },
  testing: { label: 'Em teste', color: 'var(--color-accent)', bar: 'fill-accent', dot: 'bg-accent' },
  development: { label: 'Em desenvolvimento', color: 'var(--color-warning)', bar: 'fill-warning', dot: 'bg-warning' },
  planned: { label: 'A fazer', color: 'var(--color-fg-subtle)', bar: 'fill-fg-subtle', dot: 'bg-fg-subtle' },
}

const BRANCH = {
  modules: { color: 'var(--color-accent)', bar: 'fill-accent', stroke: 'stroke-accent' },
  sprints: { color: 'var(--color-info)', bar: 'fill-info', stroke: 'stroke-info' },
  milestones: { color: 'var(--color-warning)', bar: 'fill-warning', stroke: 'stroke-warning' },
  next: { color: 'var(--color-violet)', bar: 'fill-violet', stroke: 'stroke-violet' },
}

const COLS = [
  { key: 'modules', x: PAD, w: MODULE_W, title: 'Módulos', sub: 'Trilhas e entregas' },
  { key: 'sprints', x: PAD + MODULE_W + COL_GAP, w: SIDE_W, title: 'Fases', sub: 'Sprints do projeto' },
  { key: 'milestones', x: PAD + MODULE_W + COL_GAP + SIDE_W + COL_GAP, w: SIDE_W, title: 'Marcos', sub: 'Metas e prazo' },
  { key: 'next', x: PAD + MODULE_W + COL_GAP + (SIDE_W + COL_GAP) * 2, w: SIDE_W, title: 'Próximos', sub: 'Mais trabalho pendente' },
]

function corta(texto, max) {
  const s = String(texto || '')
  return s.length > max ? `${s.slice(0, max - 1)}…` : s
}

function fmtDia(iso) {
  if (!iso) return ''
  const [a, m, d] = iso.slice(0, 10).split('-')
  return d && m && a ? `${d}/${m}/${a}` : iso
}

function Bar({ x, y, w, pct, className }) {
  const largura = Math.max(0, Math.min(1, (Number(pct) || 0) / 100)) * w
  return (
    <g>
      <rect x={x} y={y} width={w} height={5} rx={2.5} className="fill-border" fillOpacity={0.55} />
      {largura > 0 && <rect x={x} y={y} width={largura} height={5} rx={2.5} className={className} />}
    </g>
  )
}

export default function RoadmapMindmap({ roadmap }) {
  const [zoom, setZoom] = useState(1)

  const layout = useMemo(() => {
    // Módulos (trilhas + entregas): uma caixa por módulo, entregas em pills.
    const moduleX = COLS[0].x + INDENT
    const moduleW = MODULE_W - INDENT
    let y = NODE_TOP
    const modules = (roadmap.modules || []).map((m) => {
      const rows = Math.ceil((m.deliveries?.length || 0) / 2)
      const h = 60 + rows * 22
      const node = { ...m, y, h, rows }
      y += h + 10
      return node
    })

    // Fases (sprints).
    const sprintX = COLS[1].x + INDENT
    const sprintW = SIDE_W - INDENT
    y = NODE_TOP
    const sprints = (roadmap.sprints || []).map((f) => {
      const h = f.attention ? 80 : 64
      const node = { ...f, y, h }
      y += h + 10
      return node
    })

    // Marcos (metas e prazo).
    const milestoneX = COLS[2].x + INDENT
    const milestoneW = SIDE_W - INDENT
    y = NODE_TOP
    const milestones = (roadmap.milestones || []).map((m) => {
      const h = 70
      const node = { ...m, y, h }
      y += h + 10
      return node
    })

    // Próximos módulos.
    const nextX = COLS[3].x + INDENT
    const nextW = SIDE_W - INDENT
    y = NODE_TOP
    const next = (roadmap.next || []).map((n) => {
      const h = 56
      const node = { ...n, y, h }
      y += h + 10
      return node
    })

    const groups = { modules, sprints, milestones, next }
    const bottoms = [
      ...modules.map((n) => n.y + n.h),
      ...sprints.map((n) => n.y + n.h),
      ...milestones.map((n) => n.y + n.h),
      ...next.map((n) => n.y + n.h),
    ]
    const altura = Math.max(NODE_TOP + EMPTY_H, ...bottoms) + 28
    return { modules, sprints, milestones, next, groups, moduleX, moduleW, sprintX, sprintW, milestoneX, milestoneW, nextX, nextW, altura }
  }, [roadmap])

  const o = roadmap.overall || {}
  const H = layout.altura
  const rootCx = W / 2
  const rootX = rootCx - 210
  const rootBottom = 112

  const hub = (col) => {
    const b = BRANCH[col.key]
    const itens = layout.groups[col.key] || []
    const cx = col.x + col.w / 2
    return (
      <g key={`hub-${col.key}`}>
        <path
          d={`M ${rootCx} ${rootBottom} C ${rootCx} ${rootBottom + 28}, ${cx} ${TOP - 30}, ${cx} ${TOP}`}
          fill="none"
          stroke={b.color}
          strokeOpacity="0.65"
          strokeWidth="2"
        />
        <rect x={col.x} y={TOP} width={col.w} height={HUB_H} rx={10} className="fill-surface stroke-border" />
        <rect x={col.x} y={TOP} width={col.w} height={HUB_H} rx={10} fill="none" stroke={b.color} strokeOpacity="0.5" />
        <rect x={col.x} y={TOP + 12} width={4} height={HUB_H - 24} rx={2} fill={b.color} />
        <text x={col.x + 16} y={TOP + 23} fontSize="13" fontWeight="700" fill={b.color}>{t(col.title)}</text>
        <text x={col.x + col.w - 14} y={TOP + 23} textAnchor="end" fontSize="11" className="fill-fg-muted">
          {itens.length}
        </text>
        <text x={col.x + 16} y={TOP + 41} fontSize="10.5" className="fill-fg-muted">{t(col.sub)}</text>
        {/* espinha vertical e ramos até cada nó */}
        {itens.length > 0 && (() => {
          const last = itens[itens.length - 1]
          const spineX = col.x + SPINE
          const inicio = TOP + HUB_H
          const fim = last.y + last.h / 2
          return (
            <g stroke={b.color} strokeOpacity="0.35" strokeWidth="1.5" fill="none">
              <line x1={spineX} y1={inicio} x2={spineX} y2={fim} />
              {itens.map((n, i) => (
                <line key={i} x1={spineX} y1={n.y + n.h / 2} x2={col.x + INDENT} y2={n.y + n.h / 2} />
              ))}
              <circle cx={spineX} cy={inicio} r="3" fill={b.color} stroke="none" />
              <circle cx={spineX} cy={fim} r="2.5" fill={b.color} stroke="none" />
            </g>
          )
        })()}
      </g>
    )
  }

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <div className="flex items-center gap-1">
          <Button
            variant="secondary"
            size="sm"
            aria-label={t('Diminuir zoom')}
            title={t('Diminuir zoom')}
            onClick={() => setZoom((z) => Math.max(0.6, Math.round((z - 0.1) * 10) / 10))}
            disabled={zoom <= 0.6}
          >
            −
          </Button>
          <span className="w-12 text-center text-xs tabular-nums text-fg-muted" aria-live="polite">
            {Math.round(zoom * 100)}%
          </span>
          <Button
            variant="secondary"
            size="sm"
            aria-label={t('Aumentar zoom')}
            title={t('Aumentar zoom')}
            onClick={() => setZoom((z) => Math.min(1.6, Math.round((z + 0.1) * 10) / 10))}
            disabled={zoom >= 1.6}
          >
            +
          </Button>
          <Button variant="ghost" size="sm" onClick={() => setZoom(1)}>{t('100%')}</Button>
        </div>
        <div className="ml-auto flex flex-wrap items-center gap-3 text-xs text-fg-muted">
          {Object.entries(STATUS).map(([key, st]) => (
            <span key={key} className="inline-flex items-center gap-1.5">
              <span className={`inline-block size-2 rounded-full ${st.dot}`} aria-hidden="true" />
              {t(st.label)}
            </span>
          ))}
        </div>
      </div>

      <div className="overflow-auto rounded-xl border border-border bg-surface-2/50 p-2">
        <svg
          width={W * zoom}
          height={H * zoom}
          viewBox={`0 0 ${W} ${H}`}
          role="img"
          aria-label={t('Mapa do roadmap do projeto')}
          className="block max-w-none select-none font-sans"
        >
          {/* raiz: projeto e progresso geral */}
          <g>
            <title>{`${roadmap.projectName}: ${tf('{done} de {total} entregues', { done: o.done ?? 0, total: o.total ?? 0 })} (${o.pct ?? 0}%)`}</title>
            <rect x={rootX} y="20" width="420" height="92" rx="16" className="fill-accent" />
            <text x={rootCx} y="45" textAnchor="middle" fontSize="10" fontWeight="700" letterSpacing="1.6" className="fill-accent-contrast" fillOpacity="0.8">
              {t('Roadmap do projeto').toUpperCase()}
            </text>
            <text x={rootCx} y="69" textAnchor="middle" fontSize="18" fontWeight="700" className="fill-accent-contrast">
              {corta(roadmap.projectName, 30)}
            </text>
            <text x={rootCx} y="92" textAnchor="middle" fontSize="12" className="fill-accent-contrast" fillOpacity="0.92">
              {`${o.pct ?? 0}% · ${tf('{done} de {total} entregues', { done: o.done ?? 0, total: o.total ?? 0 })} · ${tf('{n}/{m} módulos', { n: o.modulesDone ?? 0, m: o.modules ?? 0 })}`}
            </text>
          </g>

          {COLS.map(hub)}

          {/* Módulos */}
          {layout.modules.map((m, i) => {
            const st = STATUS[m.status] || STATUS.planned
            const x = layout.moduleX
            const w = layout.moduleW
            const pillW = (w - 32) / 2
            return (
              <g key={`mod-${m.key || i}`}>
                <title>{`${m.label} — ${st.label}: ${m.done}/${m.total} (${m.pct}%)`}</title>
                <rect x={x} y={m.y} width={w} height={m.h} rx={10} className="fill-surface stroke-border" />
                <rect x={x} y={m.y + 10} width={3} height={m.h - 20} rx={1.5} fill={st.color} />
                <text x={x + 14} y={m.y + 21} fontSize="13" fontWeight="600" className="fill-fg">
                  {corta(m.label, 28)}
                </text>
                <text x={x + w - 12} y={m.y + 21} textAnchor="end" fontSize="11" className="fill-fg-muted">
                  {`${m.done}/${m.total} · ${m.pct}%`}
                </text>
                <Bar x={x + 14} y={m.y + 30} w={w - 28} pct={m.pct} className={st.bar} />
                <text x={x + 14} y={m.y + 52} fontSize="11" fontWeight="600" fill={st.color}>
                  {`${st.label} · ${tf('{done} de {total} entregues', { done: m.done, total: m.total })}`}
                </text>
                {(m.deliveries || []).map((d, j) => {
                  const col = j % 2
                  const row = Math.floor(j / 2)
                  const px = x + 12 + col * (pillW + 8)
                  const py = m.y + 58 + row * 22
                  const completo = `${d.label} · ${d.done}/${d.total} (${d.pct}%)`
                  return (
                    <g key={`${m.key || i}-del-${j}`}>
                      <title>{completo}</title>
                      <rect x={px} y={py} width={pillW} height={17} rx={5} className="fill-surface-2 stroke-border" />
                      <text x={px + 8} y={py + 12} fontSize="10" className="fill-fg-muted">
                        {corta(`${d.label} · ${d.pct}%`, 27)}
                      </text>
                    </g>
                  )
                })}
              </g>
            )
          })}

          {/* Fases */}
          {layout.sprints.map((f, i) => {
            const x = layout.sprintX
            const w = layout.sprintW
            const status = f.status === 'CONCLUIDA' ? 'Concluída' : f.status === 'ATIVA' ? 'Ativa' : 'Planejada'
            const datas = f.startDate || f.endDate
              ? `${f.startDate ? fmtDia(f.startDate) : '—'} – ${f.endDate ? fmtDia(f.endDate) : '—'}`
              : ''
            const atencao = f.attention === 'ready_to_close'
              ? t('pronta p/ concluir')
              : f.attention === 'closed_incomplete' ? t('fechada incompleta') : ''
            return (
              <g key={`sprint-${f.id || i}`}>
                <title>{`${f.name} · ${status}${datas ? ` · ${datas}` : ''} · ${f.done}/${f.total} (${f.pct}%)`}</title>
                <rect x={x} y={f.y} width={w} height={f.h} rx={10} className="fill-surface stroke-border" />
                <text x={x + 11} y={f.y + 20} fontSize="12" fontWeight="600" className="fill-fg">
                  {corta(f.name, 22)}
                </text>
                <text x={x + w - 11} y={f.y + 20} textAnchor="end" fontSize="11" fontWeight="700" className="fill-fg">
                  {`${f.pct}%`}
                </text>
                <text x={x + 11} y={f.y + 36} fontSize="10" className="fill-fg-muted">
                  {corta(`${status}${datas ? ` · ${datas}` : ''} · ${f.done}/${f.total}`, 31)}
                </text>
                <Bar x={x + 11} y={f.y + 44} w={w - 22} pct={f.pct} className={f.status === 'CONCLUIDA' ? 'fill-success' : f.status === 'ATIVA' ? 'fill-info' : 'fill-fg-subtle'} />
                {atencao && (
                  <text x={x + 11} y={f.y + 72} fontSize="10" fontWeight="600" className={f.attention === 'ready_to_close' ? 'fill-warning' : 'fill-danger'}>
                    {`⚠ ${atencao}`}
                  </text>
                )}
              </g>
            )
          })}

          {/* Marcos */}
          {layout.milestones.map((m, i) => {
            const x = layout.milestoneX
            const w = layout.milestoneW
            const ehPrazo = m.kind === 'target'
            const cor = ehPrazo ? 'var(--color-danger)' : 'var(--color-warning)'
            return (
              <g key={`marco-${m.kind}-${i}`}>
                <title>{`${ehPrazo ? t('Prazo') : t('Meta')}: ${m.name}${m.date ? ` · ${fmtDia(m.date)}` : ''} · ${m.pct}%`}</title>
                <rect x={x} y={m.y} width={w} height={m.h} rx={10} className="fill-surface stroke-border" />
                <text x={x + 11} y={m.y + 18} fontSize="10" fontWeight="700" fill={cor}>
                  {(ehPrazo ? t('Prazo') : t('Meta')).toUpperCase()}
                </text>
                <text x={x + w - 11} y={m.y + 18} textAnchor="end" fontSize="11" fontWeight="700" className="fill-fg">
                  {`${m.pct}%`}
                </text>
                <text x={x + 11} y={m.y + 37} fontSize="12" fontWeight="600" className="fill-fg">
                  {corta(m.name, 26)}
                </text>
                <text x={x + 11} y={m.y + 51} fontSize="10" className="fill-fg-muted">
                  {m.date ? fmtDia(m.date) : t('Sem data')}
                </text>
                <Bar x={x + 11} y={m.y + 58} w={w - 22} pct={m.pct} className={ehPrazo ? 'fill-danger' : 'fill-warning'} />
              </g>
            )
          })}

          {/* Próximos */}
          {layout.next.map((n, i) => {
            const x = layout.nextX
            const w = layout.nextW
            return (
              <g key={`next-${i}`}>
                <title>{`${n.label} · ${tf('{n} pendentes', { n: n.pending })} · ${n.pct}%`}</title>
                <rect x={x} y={n.y} width={w} height={n.h} rx={10} className="fill-surface stroke-border" />
                <text x={x + 11} y={n.y + 19} fontSize="12" fontWeight="600" className="fill-fg">
                  {corta(n.label, 25)}
                </text>
                <text x={x + 11} y={n.y + 35} fontSize="10" className="fill-fg-muted">
                  {tf('{n} pendentes', { n: n.pending })} · {n.pct}%
                </text>
                <Bar x={x + 11} y={n.y + 42} w={w - 22} pct={n.pct} className="fill-violet" />
              </g>
            )
          })}

          {/* colunas vazias */}
          {[
            ['modules', layout.moduleX, layout.moduleW, 'Sem módulos no roadmap.'],
            ['sprints', layout.sprintX, layout.sprintW, 'Nenhuma sprint cadastrada.'],
            ['milestones', layout.milestoneX, layout.milestoneW, 'Sem metas com data.'],
            ['next', layout.nextX, layout.nextW, 'Nada pendente.'],
          ].map(([key, x, w, msg]) => {
            if ((layout.groups[key] || []).length > 0) return null
            return (
              <g key={`empty-${key}`}>
                <rect x={x} y={NODE_TOP} width={w} height={EMPTY_H} rx={10} className="fill-surface stroke-border" strokeDasharray="4 4" />
                <text x={x + w / 2} y={NODE_TOP + EMPTY_H / 2} textAnchor="middle" dominantBaseline="middle" fontSize="11" className="fill-fg-muted">
                  {t(msg)}
                </text>
              </g>
            )
          })}
        </svg>
      </div>
      <p className="text-xs text-fg-muted">
        {t('Clique em Atualizar para recalcular a partir do board. Use o zoom para navegar pelo mapa.')}
      </p>
    </div>
  )
}
