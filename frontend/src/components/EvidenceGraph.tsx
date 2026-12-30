import { useState } from 'react'
import { type GraphEdge, type GraphNode, type InvestigationReport } from '../api'
import { usePassages, type Passage } from './evidence'
import { Quote, SourceLink, dated } from './EvidenceViews'
import { RelationList, listed, relationTypes, stances } from './Relations'
import { count, relations } from './ui'

type Node = Omit<GraphNode, 'type'> & { type: GraphNode['type'] | 'passage'; passage?: Passage }

const columns: { title: string; types: Node['type'][] }[] = [
  { title: 'Sources', types: ['source'] },
  { title: 'Passages', types: ['passage'] },
  { title: 'Claims', types: ['claim'] },
  { title: 'Media', types: ['image', 'video', 'audio'] },
  { title: 'File origin', types: ['provenance'] },
]
// Dash patterns repeat the color, so relations stay distinct without color vision.
const styles: Record<string, { line: string; dash?: string; label: string }> = {
  ...relations,
  quoted: { line: 'var(--color-source)', label: 'Quoted from' },
  related: { line: 'var(--color-accent)', label: 'Picture relates to claim' },
  'picture unrelated': { line: 'var(--color-pending)', dash: '8 4', label: 'Picture looks unrelated' },
  unclear: { line: 'var(--color-muted)', dash: '2 4', label: 'Picture match unclear' },
  'origin of': { line: 'var(--color-muted)', label: 'Origin of file' },
}
/** Edges from cross-modal relations are named "type: stance". */
function style(relation: string): { line: string; dash?: string; label: string } {
  const [type, stance] = relation.split(': ')
  const known = stances[stance as keyof typeof stances]
  return styles[relation] ?? (known ? { ...known, label: `${relationTypes[type] ?? type}: ${known.label.toLowerCase()}` } : { line: 'var(--color-muted)', label: relation })
}
const bar = (n: Node) => n.passage ? relations[n.passage.relation].line
  : n.type === 'source' ? 'var(--color-source)' : n.type === 'claim' ? 'var(--color-accent)' : n.type === 'provenance' ? 'var(--color-muted)' : 'var(--color-media)'
const typeName = (t: Node['type']) => (t === 'provenance' ? 'origin' : t)
const [W, H, GAP_X, GAP_Y] = [190, 58, 44, 14]
const cut = (s: string, n: number) => (s.length > n ? `${s.slice(0, n - 1)}…` : s)
const words = (s: string | null) => (s ?? '').replaceAll('_', ' ')

/** Every edge is a saved relation. Passages whose claim is unknown get no edge to a claim. */
export function build(report: InvestigationReport, rows: Passage[]) {
  const { nodes, edges } = report.graph
  const claims = new Set(report.claims.map((c) => c.id))
  const sources = new Map(rows.map((p) => [p.source.id, p.source]))
  return {
    nodes: [
      ...[...sources.values()].map((s): Node => ({ id: s.id, type: 'source', label: s.title || s.url, status: s.publisher || 'unknown publisher', url: s.url })),
      ...rows.map((p): Node => ({ id: `passage-${p.id}`, type: 'passage', label: p.excerpt, status: `${relations[p.relation].label}${p.position === undefined ? '' : `, E${p.position}`}`, passage: p })),
      ...nodes.filter((n) => n.type !== 'source'),
    ],
    edges: [
      // The saved graph joins sources directly to claims; the passages in between replace those edges.
      ...edges.filter((e) => !sources.has(e.from) && nodes.some((n) => n.id === e.from) && nodes.some((n) => n.id === e.to)).map((e) => (e.relation === 'unrelated' ? { ...e, relation: 'picture unrelated' } : e)),
      ...rows.map((p): GraphEdge => ({ from: p.source.id, to: `passage-${p.id}`, relation: 'quoted' })),
      ...rows.filter((p) => claims.has(p.claim_id)).map((p): GraphEdge => ({ from: `passage-${p.id}`, to: p.claim_id, relation: p.relation })),
    ],
  }
}

function Details({ node, report, edges, name, select }: { node: Node; report: InvestigationReport; edges: GraphEdge[]; name: (id: string) => string; select: (id: string) => void }) {
  const data = report.cross_modal
  const why = data?.relations.filter((r) => listed(r) && [r.from, r.to, r.claim_id, r.evidence_id].includes(node.id)) ?? []
  return (
    <>
      <p className="text-xs text-muted">{typeName(node.type)}{node.status && `, ${words(node.status)}`}</p>
      {node.passage ? (
        <>
          <Quote passage={node.passage} />
          <p className="mt-2"><SourceLink source={node.passage.source} /></p>
          <p className="text-xs text-muted">{node.passage.source.publisher || 'Unknown publisher'}, {dated(node.passage.source)}</p>
        </>
      ) : <p className="mt-1 font-medium wrap-anywhere">{node.label}</p>}
      {node.url && <p className="mt-1 text-xs"><SourceLink source={{ title: '', url: node.url } as Passage['source']} /></p>}
      <h3 className="mt-3 font-medium">Connections</h3>
      <ul className="mt-1 grid gap-1 text-muted">
        {edges.map((e, i) => {
          const other = e.from === node.id ? e.to : e.from
          return (
            <li key={i}>
              <button className="text-left wrap-anywhere hover:text-ink hover:underline" onClick={() => select(other)}>
                {style(e.relation).label}: {name(other)}{e.score !== undefined && ` (similarity ${e.score.toFixed(3)}, not a probability)`}
              </button>
            </li>
          )
        })}
        {node.passage && !edges.some((e) => e.relation !== 'quoted') && <li>Claim association unavailable</li>}
        {edges.length === 0 && <li>No saved connection{node.type === 'claim' && ' among the passages shown'}</li>}
      </ul>
      {data && why.length > 0 && <><p className="mt-4 mb-2 font-medium">Why, and what is missing</p><RelationList rows={why} data={data} /></>}
    </>
  )
}

export default function EvidenceGraph({ report }: { report: InvestigationReport }) {
  const { rows, note } = usePassages(report)
  const [kinds, setKinds] = useState<Passage['relation'][]>(['supports', 'contradicts'])
  const [claim, setClaim] = useState('')
  const [selected, setSelected] = useState<string>()
  const visible = rows.filter((p) => kinds.includes(p.relation) && (!claim || p.claim_id === claim))
  const full = build(report, visible)
  const linked = new Set([claim, ...full.edges.filter((e) => e.to === claim).map((e) => e.from)])
  const nodes = full.nodes.filter((n) => !claim || n.type === 'source' || n.type === 'passage' || linked.has(n.id) || full.edges.some((e) => e.from === n.id && linked.has(e.to) && e.relation === 'origin of'))
  const present = new Set(nodes.map((n) => n.id))
  const edges = full.edges.filter((e) => present.has(e.from) && present.has(e.to))
  // Passages in claim order keep most lines from crossing.
  const order = (n: Node) => (n.passage ? report.claims.findIndex((c) => c.id === n.passage!.claim_id) >>> 0 : 0)
  const shown = columns.map((c) => ({ ...c, nodes: nodes.filter((n) => c.types.includes(n.type)).sort((a, b) => order(a) - order(b)) })).filter((c) => c.nodes.length)
  const tallest = Math.max(1, ...shown.map((c) => c.nodes.length))
  const at = new Map<string, [number, number]>()
  shown.forEach((c, x) => c.nodes.forEach((n, y) => at.set(n.id, [x * (W + GAP_X), 32 + ((tallest - c.nodes.length) / 2 + y) * (H + GAP_Y)])))
  const node = nodes.find((n) => n.id === selected)
  const touching = (e: GraphEdge) => !!node && (e.from === node.id || e.to === node.id)
  const near = new Set([selected, ...edges.filter(touching).flatMap((e) => [e.from, e.to])])
  const name = (id: string) => cut(nodes.find((n) => n.id === id)?.label ?? id, 90)
  const unknown = rows.filter((p) => !report.claims.some((c) => c.id === p.claim_id)).length
  if (!report.graph.nodes.length && !rows.length) return <p className="text-sm text-muted">There is nothing to draw: this report has no claims and no files.</p>
  return (
    <div className="grid gap-4">
      <div className="flex flex-wrap items-end gap-x-6 gap-y-3 text-sm">
        {report.claims.length > 1 && (
          <label className="grid gap-1 font-medium">
            Claim
            <select value={claim} onChange={(e) => setClaim(e.target.value)} className="max-w-72 rounded-md border border-line bg-surface p-2 font-normal">
              <option value="">All claims</option>
              {report.claims.map((c, i) => <option key={c.id} value={c.id}>Claim {i + 1}: {cut(c.text, 60)}</option>)}
            </select>
          </label>
        )}
        <fieldset className="flex flex-wrap gap-x-4 gap-y-1">
          <legend className="mb-1 font-medium">Passages shown</legend>
          {(Object.keys(relations) as Passage['relation'][]).map((r) => (
            <label key={r} className="flex items-center gap-2">
              <input type="checkbox" checked={kinds.includes(r)} onChange={(e) => setKinds(e.target.checked ? [...kinds, r] : kinds.filter((k) => k !== r))} className="accent-accent" />
              {relations[r].label} ({rows.filter((p) => p.relation === r && (!claim || p.claim_id === claim)).length})
            </label>
          ))}
        </fieldset>
      </div>
      {note && <p role="note" className="text-sm text-pending">{note}</p>}
      {unknown > 0 && <p role="note" className="text-sm text-pending">{count(unknown, 'passage')} cannot be connected, because the claim is not in the saved report.</p>}
      <ul aria-label="Line types" className="flex flex-wrap gap-x-5 gap-y-1 text-xs text-muted">
        {[...new Set(edges.map((e) => e.relation))].map((r) => (
          <li key={r} className="flex items-center gap-2">
            <svg width="28" height="6" aria-hidden><line x1="0" y1="3" x2="28" y2="3" stroke={style(r).line} strokeWidth="2.5" strokeDasharray={style(r).dash} /></svg>
            {style(r).label}
          </li>
        ))}
      </ul>
      <div className="grid items-start gap-4 xl:grid-cols-[minmax(0,1fr)_20rem]">
        <div className="max-h-[75vh] overflow-auto rounded-md border border-line bg-base/40 p-3">
          <svg width={Math.max(1, shown.length) * (W + GAP_X) - GAP_X + 4} height={40 + tallest * (H + GAP_Y)} role="group" aria-label="Evidence graph" className="max-w-none">
            {shown.map((c, x) => <text key={c.title} x={x * (W + GAP_X) + 2} y={16} fontSize="12" fill="var(--color-muted)">{c.title} ({c.nodes.length})</text>)}
            {edges.map((e, i) => {
              const [a, b] = [at.get(e.from)!, at.get(e.to)!]
              const [left, right] = a[0] < b[0] ? [a, b] : [b, a]
              const same = left[0] === right[0] // two files stand in one column, so the line bows out at its right side
              const [x1, y1, x2, y2] = [left[0] + W, left[1] + H / 2, right[0] + (same ? W : 0), right[1] + H / 2]
              const middle = same ? x1 + GAP_X * 0.8 : (x1 + x2) / 2
              return (
                <path
                  key={i}
                  d={`M${x1} ${y1} C${middle} ${y1} ${middle} ${y2} ${x2} ${y2}`}
                  fill="none"
                  stroke={style(e.relation).line}
                  strokeDasharray={style(e.relation).dash}
                  strokeWidth={touching(e) ? 3.5 : 2}
                  opacity={!node || touching(e) ? 1 : 0.15}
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
                  aria-label={`${typeName(n.type)}: ${n.label}`}
                  onClick={toggle}
                  onKeyDown={(e) => {
                    if (e.key !== 'Enter' && e.key !== ' ') return
                    e.preventDefault()
                    toggle()
                  }}
                  opacity={!node || near.has(n.id) ? 1 : 0.35}
                  className="cursor-pointer"
                >
                  <rect width={W} height={H} rx="6" fill="var(--color-raised)" stroke={n.id === selected ? 'var(--color-accent)' : 'var(--color-line)'} strokeWidth={n.id === selected ? 2 : 1} />
                  <rect width="5" height={H} rx="2" fill={bar(n)} />
                  <text x="14" y="23" fontSize="12.5" fill="var(--color-ink)">{cut(n.label, 26)}</text>
                  <text x="14" y="43" fontSize="11" fill="var(--color-muted)">{cut(`${typeName(n.type)}${n.status ? `, ${words(n.status)}` : ''}`, 30)}</text>
                </g>
              )
            })}
          </svg>
        </div>
        <div aria-live="polite" className="max-h-[75vh] overflow-auto rounded-md bg-raised p-4 text-sm xl:sticky xl:top-4">
          {node ? <Details node={node} report={report} edges={edges.filter(touching)} name={name} select={setSelected} /> : <p className="text-muted">Select a box to see its details and connections.</p>}
        </div>
      </div>
    </div>
  )
}
