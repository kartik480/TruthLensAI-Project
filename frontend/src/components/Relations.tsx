import { CheckCircle2, CircleHelp, CircleOff, Info, MinusCircle, TriangleAlert, XCircle } from 'lucide-react'
import { webUrl, type CrossModal, type EvidenceRecord, type InvestigationReport, type Relation } from '../api'
import { NO_CLAIM } from './evidence'
import { Panel } from './ui'

/** Icon, words and border differ, so uncertain and unavailable relations stand out without color. */
export const stances = {
  supporting: { Icon: CheckCircle2, color: 'text-ok', border: 'border-solid border-l-ok', line: 'var(--color-ok)', dash: undefined, label: 'Supporting' },
  contradicting: { Icon: XCircle, color: 'text-danger', border: 'border-solid border-l-danger', line: 'var(--color-danger)', dash: '8 4', label: 'Contradicting' },
  disagreement: { Icon: TriangleAlert, color: 'text-pending', border: 'border-solid border-l-pending', line: 'var(--color-pending)', dash: '10 3', label: 'Disagreement' },
  contextual: { Icon: Info, color: 'text-muted', border: 'border-solid border-l-muted', line: 'var(--color-muted)', dash: undefined, label: 'Background' },
  unrelated: { Icon: MinusCircle, color: 'text-muted', border: 'border-solid border-l-line', line: 'var(--color-line)', dash: '1 5', label: 'Unrelated' },
  insufficient: { Icon: CircleHelp, color: 'text-muted', border: 'border-dashed border-l-muted', line: 'var(--color-muted)', dash: '3 5', label: 'Uncertain' },
  missing_modality: { Icon: CircleOff, color: 'text-muted', border: 'border-dotted border-l-muted', line: 'var(--color-muted)', dash: '1 6', label: 'Nothing to compare' },
  unavailable: { Icon: CircleOff, color: 'text-muted', border: 'border-dotted border-l-muted', line: 'var(--color-muted)', dash: '1 6', label: 'Not available' },
} as const
const natures = { quote: 'Quoted text', file_data: 'Read from the file', measurement: 'Measured', model: 'Result of an AI model' }
export const relationTypes: Record<string, string> = {
  passage: 'Passage and claim', research: 'Source research', connection: 'File and claim', transcript: 'Content and claim', picture: 'Picture and claim', date: 'Camera date and claim', place: 'GPS position and claim',
  analysis: 'File analysis', sound_and_picture: 'Sound and picture timing', lip_sync: 'Lip sync', credentials: 'Content Credentials', origin: 'Origin data', picture_and_video: 'Picture and video', findings: 'Two findings',
}

function Records({ ids, data }: { ids: string[]; data: CrossModal }) {
  const rows = ids.map((id) => data.records.find((r) => r.id === id)).filter((r): r is EvidenceRecord => !!r)
  if (!rows.length) return <p className="mt-1 text-xs text-muted">No evidence is saved for this.</p>
  return (
    <details className="mt-1 text-xs">
      <summary className="cursor-pointer text-muted">Evidence behind this ({rows.length})</summary>
      <ul className="mt-2 grid gap-2">
        {rows.map((r) => {
          const url = webUrl(r.provenance.url ?? '')
          const scores = Object.entries(r.raw_scores).map(([k, v]) => `${k.replaceAll('_', ' ')} ${v}`)
          return (
            <li key={r.id} className="wrap-anywhere">
              <span className="font-medium">{natures[r.nature]}</span>{r.provenance.filename && `, ${r.provenance.filename}`}: {r.nature === 'quote' ? `“${r.summary}”` : r.summary}
              {url && <a href={url} target="_blank" rel="noopener noreferrer" className="block text-accent hover:underline">{r.provenance.title || r.provenance.url}</a>}
              <span className="block text-muted">
                {[r.provider && `${r.provider}${r.version ? ` ${r.version}` : ''}`, r.time_range && `from ${r.time_range[0]} to ${r.time_range[1]} s`, scores.length && `raw scores: ${scores.join(', ')}`].filter(Boolean).join('. ')}
              </span>
              {r.limitations.map((l) => <span key={l} className="block text-muted">{l}</span>)}
            </li>
          )
        })}
      </ul>
    </details>
  )
}

export function RelationList({ rows, data }: { rows: Relation[]; data: CrossModal }) {
  return (
    <ul className="grid gap-3">
      {rows.map((r) => {
        const { Icon, color, border, label } = stances[r.stance]
        const file = data.records.find((x) => x.evidence_id === r.evidence_id && x.provenance.filename)?.provenance.filename
        return (
          <li key={r.id} className={`min-w-0 border-l-4 pl-3 text-sm ${border}`}>
            <p className="flex flex-wrap items-center gap-x-1.5"><Icon className={`size-4 ${color}`} aria-hidden /><span className="font-medium">{label}</span><span className="text-xs wrap-anywhere text-muted">{relationTypes[r.type] ?? r.type}{r.evidence_id && file && `, ${file}`}</span></p>
            <p className="wrap-anywhere">{r.explanation}</p>
            <Records ids={r.evidence} data={data} />
          </li>
        )
      })}
    </ul>
  )
}

/** Passages have their own view, and conflicts between findings their own panel. */
export const listed = (r: Relation) => r.type !== 'passage'

export function ClaimRelations({ report, claimId }: { report: InvestigationReport; claimId: string }) {
  const rows = report.cross_modal?.relations.filter((r) => listed(r) && r.claim_id === claimId) ?? []
  if (!rows.length) return null
  return (
    <div className="mt-3 border-t border-line pt-3">
      <h4 className="mb-2 text-xs font-medium text-muted">Connections with files and other evidence</h4>
      <RelationList rows={rows} data={report.cross_modal!} />
    </div>
  )
}

/** Shown on the overview: what is connected with no claim, and what must not be counted twice. */
export function Connections({ report }: { report: InvestigationReport }) {
  const data = report.cross_modal
  if (!data) return <Panel title="How the evidence connects"><p className="text-sm text-muted">Not saved in this report. Reports made before this feature do not have it. Choose “Run again” for a new report.</p></Panel>
  const known = new Set(report.claims.map((c) => c.id))
  const rows = data.relations.filter((r) => listed(r) && !(r.claim_id && known.has(r.claim_id)))
  return (
    <Panel title="How the evidence connects">
      <p className="mb-4 text-sm text-muted">This explains the stored results and does not change the assessment. Connections with a claim are listed under that claim above.</p>
      {rows.length ? <RelationList rows={rows} data={data} /> : <p className="text-sm text-muted">Nothing besides the claims.</p>}
      <h3 className="mt-5 mb-2 text-sm font-medium">Not independent of each other</h3>
      {data.shared_origin.length === 0 ? <p className="text-sm text-muted">No shared publisher, model or file was found.</p> : (
        <ul className="grid gap-3 text-sm">
          {data.shared_origin.map((g) => (
            <li key={g.kind + g.evidence.join()}>
              <p>{g.explanation}{g.claim_id && <span className="text-muted"> ({known.has(g.claim_id) ? `Claim ${report.claims.findIndex((c) => c.id === g.claim_id) + 1}` : NO_CLAIM})</span>}</p>
              <Records ids={g.evidence} data={data} />
            </li>
          ))}
        </ul>
      )}
      <ul className="mt-5 grid list-disc gap-1 pl-5 text-xs text-muted">{data.limitations.map((l) => <li key={l}>{l}</li>)}</ul>
    </Panel>
  )
}

/** The evidence behind a saved conflict between two findings. */
export function ConflictEvidence({ report, findings }: { report: InvestigationReport; findings: string[] }) {
  const row = report.cross_modal?.relations.find((r) => r.findings.length === 2 && findings.every((f) => r.findings.includes(f)))
  if (!row) return null
  return <>{row.stance !== 'disagreement' && <p className="text-pending">{row.explanation}</p>}<Records ids={row.evidence} data={report.cross_modal!} /></>
}

export function FileRelations({ report, evidenceId }: { report: InvestigationReport; evidenceId: string }) {
  const data = report.cross_modal
  const rows = data?.relations.filter((r) => r.from === evidenceId || r.to === evidenceId || r.evidence_id === evidenceId) ?? []
  if (!data) return null
  return <Panel title="Connections of this file"><RelationList rows={rows} data={data} /></Panel>
}

/** Other passages that count as one source with these. */
export function SharedSource({ report, sourceId }: { report: InvestigationReport; sourceId: string }) {
  const data = report.cross_modal
  const own = new Set(data?.records.filter((r) => r.source_id === sourceId).map((r) => r.id))
  const groups = data?.shared_origin.filter((g) => g.kind === 'publisher' && g.evidence.some((e) => own.has(e))) ?? []
  const others = [...new Set(groups.flatMap((g) => g.evidence).map((e) => data!.records.find((r) => r.id === e)).filter((r) => r && r.source_id !== sourceId).map((r) => r!.provenance.title || r!.provenance.url))]
  return others.length ? <p className="mb-3 text-sm wrap-anywhere text-pending">Counts as one source together with: {others.join('; ')}</p> : null
}
