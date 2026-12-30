import { AlertTriangle, CheckCircle2, CircleHelp, Download, LoaderCircle, MinusCircle, XCircle } from 'lucide-react'
import { Link } from 'react-router'
import { formatDate, webUrl, type Finding, type InvestigationReport, type InvestigationRun, type Step } from '../api'
import { outcomes } from './ClaimReport'
import EvidenceGraph from './EvidenceGraph'
import { ErrorNote, Panel, primaryButton } from './ui'

const steps = {
  running: [LoaderCircle, 'text-accent animate-spin', 'Working'],
  completed: [CheckCircle2, 'text-ok', 'Completed'],
  partial: [AlertTriangle, 'text-pending', 'Partial'],
  failed: [XCircle, 'text-danger', 'Failed'],
  skipped: [MinusCircle, 'text-muted', 'Skipped'],
} as const

const signals: Record<Finding['signal'], string> = {
  supports: 'Supports this claim',
  against: 'Contradicts this claim',
  conflict: 'Sources disagree about this claim',
  authenticity_concern: 'Authenticity concern',
  context_concern: 'File may not belong with this claim',
  neutral: 'Neutral',
  missing: 'No usable finding',
}
type Claim = InvestigationReport['claims'][number]
const NO_CLAIM = 'Claim association unavailable'

/** Rows under the claim they are saved with. Rows whose claim is missing come last and are never given to another claim. */
function byClaim<T extends { claim_id: string | null }>(report: InvestigationReport, rows: T[]) {
  const known = new Set(report.claims.map((c) => c.id))
  return [
    ...report.claims.map((claim, i) => ({ claim, name: `Claim ${i + 1}`, rows: rows.filter((r) => r.claim_id === claim.id) })),
    { claim: undefined, name: NO_CLAIM, rows: rows.filter((r) => !r.claim_id || !known.has(r.claim_id)) },
  ]
}

function ClaimOutcome({ claim }: { claim: Claim }) {
  const shown = claim.outcome && outcomes[claim.outcome]
  if (!shown) return <span className="text-muted">No outcome saved</span>
  const { Icon, color, label } = shown
  return (
    <span className="inline-flex items-start gap-1.5 font-semibold">
      <Icon className={`mt-0.5 size-4 shrink-0 ${color}`} aria-hidden />
      {claim.outcome === 'inconclusive' && !claim.complete ? 'Research incomplete: no conclusion yet' : label}
    </span>
  )
}

/** The claims that these findings are saved with. */
function ClaimNames({ report, findings, outcome = false }: { report: InvestigationReport; findings: Finding[]; outcome?: boolean }) {
  return byClaim(report, findings).filter((g) => g.claim && g.rows.length).map(({ claim, name }) => (
    <span key={name} className="mt-1 block wrap-anywhere text-muted">
      <span className="font-medium text-ink">{name}:</span> “{claim!.text}”{outcome && <span className="block text-ink"><ClaimOutcome claim={claim!} /></span>}
    </span>
  ))
}

function Findings({ report }: { report: InvestigationReport }) {
  return (
    <Panel title="Claims and findings">
      <div className="grid gap-4">
        {byClaim(report, report.fusion.findings).filter((g) => g.claim || g.rows.length).map(({ claim, name, rows }) => (
          <section key={name} aria-label={name} className="min-w-0 rounded-md border border-line bg-base/40 p-4">
            <h3 className="text-sm font-semibold wrap-anywhere">{name}{claim && <>: <span className="font-normal">“{claim.text}”</span></>}</h3>
            <p className="mt-2 text-sm">
              {claim ? <ClaimOutcome claim={claim} /> : <span className="text-muted">The saved report links these findings to no claim. Most describe a file.</span>}
            </p>
            <ul className="mt-3 grid gap-3 border-t border-line pt-3">
              {rows.map((f) => (
                <li key={f.id} className="text-sm">
                  <p className="text-xs text-muted">{f.id}, {f.component}: <span className={f.signal === 'neutral' || f.signal === 'missing' ? '' : 'font-semibold text-ink'}>{claim ? signals[f.signal] : signals[f.signal].replace('this claim', 'an unknown claim')}</span></p>
                  <p className="wrap-anywhere">{f.finding}</p>
                </li>
              ))}
              {rows.length === 0 && <li className="text-sm text-muted">No findings for this claim.</li>}
            </ul>
          </section>
        ))}
      </div>
    </Panel>
  )
}

const match = { related: 'Related', unrelated: 'Unrelated', unclear: 'Unclear' }

export function Steps({ trace }: { trace: Step[] }) {
  return (
    <ol className="grid gap-3">
      {trace.map((s) => {
        const [Icon, color, label] = steps[s.status]
        return (
          <li key={s.key + s.status} className="flex items-start gap-3 text-sm">
            <Icon className={`mt-0.5 size-4 shrink-0 ${color}`} aria-label={label} />
            <span className="min-w-0 break-words">
              <span className="font-medium">{s.agent}</span>
              {s.attempt > 1 && <span className="text-muted"> (attempt {s.attempt})</span>}
              {s.summary && <span className="block text-muted">{s.summary}</span>}
            </span>
          </li>
        )
      })}
    </ol>
  )
}

function Sources({ report, relation, title }: { report: InvestigationReport; relation: 'supports' | 'contradicts'; title: string }) {
  const rows = report.sources.flatMap((s) => s.relations.filter((r) => r.relation === relation).map((r) => ({ ...s, ...r })))
  return (
    <Panel title={`${title} (${new Set(rows.map((r) => r.id)).size})`}>
      {rows.length === 0 && <p className="text-sm text-muted">None found.</p>}
      <div className="grid gap-4">
        {byClaim(report, rows).filter((g) => g.rows.length).map(({ claim, name, rows }, i) => (
          <details key={name} open={i === 0} className="text-sm">
            <summary className="cursor-pointer font-medium wrap-anywhere">{name}{claim && `: “${claim.text}”`} <span className="text-muted">({rows.length})</span></summary>
            <ul className="mt-3 grid max-h-96 gap-4 overflow-y-auto pr-2">
              {rows.map((s) => (
                <li key={s.id + s.excerpt}>
                  <a href={webUrl(s.url)} target="_blank" rel="noreferrer" className="break-words text-accent hover:underline">{s.title || s.url}</a>
                  <p className="text-xs text-muted">{s.publisher}{s.published_at && `, ${s.published_at.slice(0, 10)}`}</p>
                  <p className="mt-1 line-clamp-3 text-muted">{s.excerpt}</p>
                </li>
              ))}
            </ul>
          </details>
        ))}
      </div>
      {rows.length > 0 && <p className="mt-4 text-xs text-muted">Passages were sorted by a model and some are sorted wrongly. Only recognised, independent sources count toward the outcome.</p>}
    </Panel>
  )
}

function Matches({ report }: { report: InvestigationReport }) {
  const checks = report.provenance.flatMap((p) => p.claim_checks.map((c) => ({ ...c, evidence_id: p.evidence_id })))
  return (
    <Panel title="Image and claim">
      <ul className="grid gap-4">
        {report.links.map((l) => {
          const check = checks.find((c) => c.evidence_id === l.evidence_id && c.claim_id === l.claim_id)
          return (
            <li key={l.evidence_id + l.claim_id} className="text-sm">
              <p className="font-medium">{match[l.relation]} <span className="font-normal text-muted">(similarity {l.similarity.toFixed(3)}, not a probability)</span></p>
              <p className="wrap-anywhere text-muted">
                {report.media.find((m) => m.evidence_id === l.evidence_id)?.filename}, {byClaim(report, [l]).filter((g) => g.rows.length).map(({ claim, name }) => claim ? `${name}: “${claim.text}”` : name)}
              </p>
              {check && check.date.status !== 'not_applicable' && <p className="mt-1 text-muted">Date: {check.date.reason}</p>}
              {check && check.place.status !== 'not_applicable' && <p className="text-muted">Place: {check.place.reason}</p>}
            </li>
          )
        })}
      </ul>
      <p className="mt-4 text-xs text-muted">Related only means the same topic. Cut-offs come from development samples and are provisional.</p>
    </Panel>
  )
}

export default function RunReport({ run }: { run: InvestigationRun }) {
  const report = run.report
  if (!report) return run.status === 'running' ? null : run.status === 'cancelled' ? <p className="text-sm text-muted">This run was cancelled, so it has no report. Choose “Run again” to continue with the work that was finished.</p> : <ErrorNote>This run ended without a report. The steps above show what failed.</ErrorNote>
  const { assessment, findings, contradictions, missing_evidence } = report.fusion
  const having = (ids: string[]) => findings.filter((f) => ids.includes(f.id))
  const named = (rows: Finding[]) => rows.some((f) => report.claims.some((c) => c.id === f.claim_id))
  const seen = report.provenance.filter((p) => p.seen_in.length)
  return (
    <div className="grid gap-4">
      <Panel title="Assessment">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="min-w-0 max-w-2xl">
            <p className="flex items-center gap-2 text-xl font-semibold"><CircleHelp className="size-6 shrink-0 text-accent" aria-hidden /> {assessment.title}</p>
            <p className="mt-3 text-sm">{assessment.explanation}</p>
            {named(having(assessment.basis)) && (
              <div className="mt-3 text-sm">
                <h3 className="font-medium">Claims behind this assessment</h3>
                <ClaimNames report={report} findings={having(assessment.basis)} outcome />
              </div>
            )}
            <p className="mt-3 text-sm">Support for this assessment: <strong>{assessment.support_level}</strong>. <span className="text-muted">A rule-based level, not a probability.</span></p>
          </div>
          <a href={`/api/runs/${run.id}/report.html`} download className={primaryButton}><Download className="size-4" aria-hidden /> Download report</a>
        </div>
        {assessment.uncertainty.length > 0 && (
          <>
            <h3 className="mt-5 text-sm font-medium">Why this is uncertain</h3>
            <ul className="mt-2 grid list-disc gap-1 pl-5 text-sm text-muted">{assessment.uncertainty.map((u) => <li key={u}>{u}</li>)}</ul>
          </>
        )}
        <p className="mt-4 text-xs text-muted">Generated {formatDate(run.finished_at ?? run.created_at)} by fixed rules ({report.fusion.version}). A person should review it.</p>
      </Panel>
      <Findings report={report} />
      <div className="grid items-start gap-4 lg:grid-cols-2">
        {report.links.length > 0 && <Matches report={report} />}
        <Panel title="Conflicts between findings">
          {contradictions.length === 0 ? <p className="text-sm text-muted">None.</p> : (
            <ul className="grid gap-2 text-sm">{contradictions.map((c) => (
              <li key={c.from + c.to}>
                <p>{c.from} and {c.to}: {c.explanation}</p>
                {named(having([c.from, c.to])) ? <ClaimNames report={report} findings={having([c.from, c.to])} /> : <span className="text-muted">{NO_CLAIM}</span>}
              </li>
            ))}</ul>
          )}
        </Panel>
        <Panel title="Missing evidence">
          {missing_evidence.length === 0 ? <p className="text-sm text-muted">None.</p> : (
            <ul className="grid list-disc gap-1.5 pl-5 text-sm">{missing_evidence.map((m) => (
              <li key={m}><p>{m}</p><ClaimNames report={report} findings={findings.filter((f) => f.signal === 'missing' && f.finding === m)} /></li>
            ))}</ul>
          )}
        </Panel>
        {seen.length > 0 && (
          <Panel title="Files seen before">
            <ul className="grid gap-2 text-sm">
              {seen.map((p) => (
                <li key={p.evidence_id}>
                  {p.filename} was also uploaded to {p.seen_in.map((s, i) => (
                    <span key={s.investigation_id}>{i > 0 && ', '}<Link to={`/investigations/${s.investigation_id}`} className="text-accent hover:underline">{formatDate(s.created_at)}</Link></span>
                  ))}
                </li>
              ))}
            </ul>
          </Panel>
        )}
      </div>
      {report.claims.length > 0 && (
        <div className="grid items-start gap-4 lg:grid-cols-2">
          <Sources report={report} relation="supports" title="Supporting sources" />
          <Sources report={report} relation="contradicts" title="Contradicting sources" />
        </div>
      )}
      <Panel title="Evidence graph"><EvidenceGraph graph={report.graph} /></Panel>
      <Panel title="Limitations">
        <ul className="grid list-disc gap-1.5 pl-5 text-sm text-muted">{report.limitations.map((l) => <li key={l}>{l}</li>)}</ul>
      </Panel>
    </div>
  )
}
