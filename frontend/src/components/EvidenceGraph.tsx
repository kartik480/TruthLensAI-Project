import { useState } from 'react'
import { webUrl, type GraphEdge, type GraphNode, type InvestigationReport } from '../api'

const columns: { title: string; types: GraphNode['type'][] }[] = [
  { title: 'Sources', types: ['source'] },
  { title: 'Claims', types: ['claim'] },
  { title: 'Media', types: ['image', 'video', 'audio'] },
  { title: 'File origin', types: ['provenance'] },
]
// Dash patterns repeat the color, so relations stay distinct without color vision.
const styles: Record<string, { color: string; dash?: string; label: string }> = {
  supports: { color: 'var(--color-ok)', label: 'Supports' },
  contradicts: { color: 'var(--color-danger)', dash: '8 4', label: 'Contradicts' },
  context: { color: 'var(--color-muted)', dash: '2 4', label: 'Background' },
  related: { color: 'var(--color-accent)', label: 'Picture relates to claim' },
  unrelated: { color: 'var(--color-pending)', dash: '8 4', label: 'Picture looks unrelated' },
  unclear: { color: 'var(--color-muted)', dash: '2 4', label: 'Picture match unclear' },
  'origin of': { color: 'var(--color-muted)', label: 'Origin of file' },
}
const [W, H, GAP_X, GAP_Y] = [210, 58, 70, 16]
const cut = (s: string, n: number) => (s.length > n ? `${s.slice(0, n - 1)}…` : s)
const words = (s: string | null) => (s ?? '').replaceAll('_', ' ')

export default function EvidenceGraph({ graph: full }: { graph: InvestigationReport['graph'] }) {
  const [background, setBackground] = useState(false)
  const stance = new Set(full.edges.filter((e) => e.relation !== 'context').map((e) => e.from))
  const hidden = full.nodes.filter((n) => n.type === 'source' && !stance.has(n.id)).length
  const graph = background ? full : {
    nodes: full.nodes.filter((n) => n.type !== 'source' || stance.has(n.id)),
    edges: full.edges.filter((e) => e.relation !== 'context'),
  }
  const [selected, setSelected] = useState<string>()
  const shown = columns.map((c) => ({ ...c, nodes: graph.nodes.filter((n) => c.types.includes(n.type)) })).filter((c) => c.nodes.length)
  const tallest = Math.max(1, ...shown.map((c) => c.nodes.length))
  const height = 40 + tallest * (H + GAP_Y)
  const at = new Map<string, [number, number]>()
  shown.forEach((c, x) => c.nodes.forEach((n, y) =>
    at.set(n.id, [x * (W + GAP_X), 32 + ((tallest - c.nodes.length) / 2 + y) * (H + GAP_Y)])))
  const touching = (e: GraphEdge) => e.from === selected || e.to === selected
  const near = new Set([selected, ...graph.edges.filter(touching).flatMap((e) => [e.from, e.to])])
  const node = graph.nodes.find((n) => n.id === selected)
  const name = (id: string) => cut(graph.nodes.find((n) => n.id === id)?.label ?? id, 90)
  if (!graph.nodes.length) return <p className="text-sm text-muted">There is nothing to draw yet.</p>
  return (
    <div className="grid gap-4">
      {hidden > 0 && (
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={background} onChange={(e) => setBackground(e.target.checked)} className="accent-accent" />
          Show {hidden} background {hidden === 1 ? 'source' : 'sources'}
        </label>
      )}
      <ul className="flex flex-wrap gap-x-5 gap-y-1 text-xs text-muted">
        {[...new Set(graph.edges.map((e) => e.relation))].map((r) => (
          <li key={r} className="flex items-center gap-2">
            <svg width="28" height="6" aria-hidden><line x1="0" y1="3" x2="28" y2="3" stroke={styles[r]?.color} strokeWidth="2.5" strokeDasharray={styles[r]?.dash} /></svg>
            {styles[r]?.label ?? r}
          </li>
        ))}
      </ul>
      <div className="overflow-x-auto">
        <svg width={shown.length * (W + GAP_X) - GAP_X + 4} height={height} role="group" aria-label="Evidence graph" className="max-w-none">
          {shown.map((c, x) => <text key={c.title} x={x * (W + GAP_X) + 2} y={16} fontSize="12" fill="var(--color-muted)">{c.title}</text>)}
          {graph.edges.map((e, i) => {
            const [a, b] = [at.get(e.from), at.get(e.to)]
            if (!a || !b) return null
            const [left, right] = a[0] < b[0] ? [a, b] : [b, a]
            const [x1, y1, x2, y2] = [left[0] + W, left[1] + H / 2, right[0], right[1] + H / 2]
            const middle = (x1 + x2) / 2
            return (
              <path
                key={i}
                d={`M${x1} ${y1} C${middle} ${y1} ${middle} ${y2} ${x2} ${y2}`}
                fill="none"
                stroke={styles[e.relation]?.color}
                strokeDasharray={styles[e.relation]?.dash}
                strokeWidth={selected && touching(e) ? 3.5 : 2}
                opacity={!selected || touching(e) ? 1 : 0.15}
              />
            )
          })}
          {shown.flatMap((c) => c.nodes).map((n) => {
            const [x, y] = at.get(n.id)!
            const toggle = () => setSelected(n.id === selected ? undefined : n.id)
            return (
              <g
                key={n.id}
                transform={`translate(${x + 1} ${y})`}
                role="button"
                tabIndex={0}
                aria-pressed={n.id === selected}
                aria-label={`${n.type}: ${n.label}`}
                onClick={toggle}
                onKeyDown={(e) => {
                  if (e.key !== 'Enter' && e.key !== ' ') return
                  e.preventDefault()
                  toggle()
                }}
                opacity={!selected || near.has(n.id) ? 1 : 0.35}
                className="cursor-pointer"
              >
                <rect width={W} height={H} rx="6" fill="var(--color-raised)" stroke={n.id === selected ? 'var(--color-accent)' : 'var(--color-line)'} strokeWidth={n.id === selected ? 2 : 1} />
                <text x="10" y="23" fontSize="12.5" fill="var(--color-ink)">{cut(n.label, 31)}</text>
                <text x="10" y="43" fontSize="11" fill="var(--color-muted)">{cut(`${n.type === 'provenance' ? 'origin' : n.type}${n.status ? `, ${words(n.status)}` : ''}`, 36)}</text>
              </g>
            )
          })}
        </svg>
      </div>
      <div aria-live="polite" className="rounded-md bg-raised p-4 text-sm">
        {!node ? <p className="text-muted">Select a box to see what it connects to.</p> : (
          <>
            <p className="font-medium break-words">{node.label}</p>
            {node.status && <p className="mt-1 text-xs text-muted">{words(node.status)}</p>}
            {node.url && webUrl(node.url) && <a href={webUrl(node.url)} target="_blank" rel="noreferrer" className="mt-1 block break-all text-accent hover:underline">{node.url}</a>}
            <ul className="mt-3 grid gap-1 text-muted">
              {graph.edges.filter(touching).map((e, i) => (
                <li key={i}>
                  {styles[e.relation]?.label ?? e.relation}: {name(e.from === node.id ? e.to : e.from)}
                  {e.score !== undefined && ` (similarity ${e.score.toFixed(3)})`}
                </li>
              ))}
            </ul>
          </>
        )}
      </div>
    </div>
  )
}
