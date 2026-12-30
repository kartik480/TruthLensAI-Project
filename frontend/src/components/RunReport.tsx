import { AlertTriangle, CheckCircle2, CircleHelp, LoaderCircle, MinusCircle, XCircle } from 'lucide-react'
import { Link } from 'react-router'
import { formatDate, type Finding, type InconclusiveReason, type InvestigationReport, type InvestigationRun, type Step } from '../api'
import { ClaimOutcome } from './ClaimReport'
import { NO_CLAIM, byClaim } from './evidence'
import { ClaimRelations, ConflictEvidence, Connections } from './Relations'
import { ErrorNote, Panel } from './ui'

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
/** The claims that these findings are saved with. */
function ClaimNames({ report, findings, outcome = false }: { report: InvestigationReport; findings: Finding[]; outcome?: boolean }) {
  return byClaim(report, findings).filter((g) => g.claim && g.rows.length).map(({ claim, name }) => (
    <span key={name} className="mt-1 block wrap-anywhere text-muted">
      <span className="font-medium text-ink">{name}:</span> “{claim!.text}”{outcome && <span className="block text-ink"><ClaimOutcome claim={claim!} /></span>}
    </span>
  ))
}

function WhyInconclusive({ reasons, runId }: { reasons: InconclusiveReason[]; runId: string }) {
  return (
    <div className="mt-3 text-sm">
      <h4 className="font-medium">Why this is inconclusive</h4>
      <ul className="mt-1 grid list-disc gap-1.5 pl-5">
        {reasons.map((r) => (
          <li key={r.title + r.text} className="wrap-anywhere">
            <span className="font-medium">{r.title}.</span> {r.text}
            {r.passages.length > 0 && (
              <span className="mt-0.5 flex flex-wrap gap-x-2 text-muted">Passages:
                {r.passages.map((p) => <Link key={p.id} to={{ search: `?${new URLSearchParams({ run: runId, view: 'compare' })}`, hash: `passage-${p.id}` }} className="text-accent hover:underline">{p.label}</Link>)}
              </span>
            )}
          </li>
        ))}
      </ul>
    </div>
  )
}

function Findings({ report, run }: { report: InvestigationReport; run: InvestigationRun }) {
  return (
    <Panel title="Claims and findings">
      <div className="grid gap-4">
        {byClaim(report, report.fusion.findings).filter((g) => g.claim || g.rows.length).map(({ claim, name, rows }) => (
          <section key={name} aria-label={name} className="min-w-0 rounded-md border border-line bg-base/40 p-4">
            <h3 className="text-sm font-semibold wrap-anywhere">{name}{claim && <>: <span className="font-normal">“{claim.text}”</span></>}</h3>
            <p className="mt-2 text-sm">
              {claim ? <ClaimOutcome claim={claim} /> : <span className="text-muted">The saved report links these findings to no claim. Most describe a file.</span>}
            </p>
            {claim && run.inconclusive_reasons?.[claim.id] && <WhyInconclusive reasons={run.inconclusive_reasons[claim.id]} runId={run.id} />}
            <ul className="mt-3 grid gap-3 border-t border-line pt-3">
              {rows.map((f) => (
                <li key={f.id} className="text-sm">
                  <p className="text-xs text-muted">{f.id}, {f.component}: <span className={f.signal === 'neutral' || f.signal === 'missing' ? '' : 'font-semibold text-ink'}>{claim ? signals[f.signal] : signals[f.signal].replace('this claim', 'an unknown claim')}</span></p>
                  <p className="wrap-anywhere">{f.finding}</p>
                </li>
              ))}
              {rows.length === 0 && <li className="text-sm text-muted">No findings for this claim.</li>}
            </ul>
            {claim && <ClaimRelations report={report} claimId={claim.id} />}
          </section>
        ))}
      </div>
    </Panel>
  )
}

export function Steps({ trace, durations = false }: { trace: Step[]; durations?: boolean }) {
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
              {durations && <span className="text-muted">, {label.toLowerCase()}{s.status !== 'skipped' && s.status !== 'running' && `, ${s.seconds.toFixed(1)} s`}</span>}
              {s.summary && <span className="block text-muted">{s.summary}</span>}
            </span>
          </li>
        )
      })}
    </ol>
  )
}

export default function RunReport({ run }: { run: InvestigationRun }) {
  const report = run.report
  if (!report) return run.status === 'running' ? null : run.status === 'cancelled' ? <p className="text-sm text-muted">This run was cancelled, so it has no report. Choose “Run again” to continue with the work that was finished.</p> : <ErrorNote>This run ended without a report. The steps on this page show what failed.</ErrorNote>
  const { assessment, findings, contradictions, missing_evidence } = report.fusion
  const having = (ids: string[]) => findings.filter((f) => ids.includes(f.id))
  const named = (rows: Finding[]) => rows.some((f) => report.claims.some((c) => c.id === f.claim_id))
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
        </div>
        {assessment.uncertainty.length > 0 && (
          <>
            <h3 className="mt-5 text-sm font-medium">Why this is uncertain</h3>
            <ul className="mt-2 grid list-disc gap-1 pl-5 text-sm text-muted">{assessment.uncertainty.map((u) => <li key={u}>{u}</li>)}</ul>
          </>
        )}
        <p className="mt-4 text-xs text-muted">Generated {formatDate(run.finished_at ?? run.created_at)} by fixed rules ({report.fusion.version}). A person should review it.</p>
      </Panel>
      <Findings report={report} run={run} />
      <Connections report={report} />
      <div className="grid items-start gap-4 lg:grid-cols-2">
        <Panel title="Conflicts between findings">
          {contradictions.length === 0 ? <p className="text-sm text-muted">None.</p> : (
            <ul className="grid gap-2 text-sm">{contradictions.map((c) => (
              <li key={c.from + c.to}>
                <p>{c.from} and {c.to}: {c.explanation}</p>
                {named(having([c.from, c.to])) ? <ClaimNames report={report} findings={having([c.from, c.to])} /> : <span className="text-muted">{NO_CLAIM}</span>}
                <ConflictEvidence report={report} findings={[c.from, c.to]} />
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
      </div>
      <Panel title="Limitations">
        <ul className="grid list-disc gap-1.5 pl-5 text-sm text-muted">{report.limitations.map((l) => <li key={l}>{l}</li>)}</ul>
      </Panel>
    </div>
  )
}
