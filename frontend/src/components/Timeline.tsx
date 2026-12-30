import { formatDate, useApi, type ClaimRunSummary, type InvestigationDetail, type InvestigationRun, type RunSummary } from '../api'
import { Steps } from './RunReport'
import { ErrorNote, Panel, count } from './ui'

const ended = { running: '', completed: 'Run completed', partial: 'Run ended, some steps did not finish', failed: 'Run failed', cancelled: 'Run cancelled' }

/** Only saved times. An event that has no saved time keeps `at` empty and is listed apart. */
export function events(investigation: InvestigationDetail, runs: RunSummary[], run: InvestigationRun, claimRuns: ClaimRunSummary[] = []) {
  const retrieved = (run.report?.sources ?? []).flatMap((s) => s.retrieved_at ?? []).sort((a, b) => Date.parse(a) - Date.parse(b))
  const mark = (id: string) => (runs.length > 1 && id === run.id ? 'This is the run shown on this page.' : '')
  const all: { at: string | null; title: string; detail: string }[] = [
    { at: investigation.created_at, title: 'Investigation opened', detail: count(investigation.evidence.length, 'file') },
    ...investigation.evidence.map((e) => ({ at: e.analysis?.created_at ?? null, title: !e.analysis ? 'File not analysed' : e.analysis.error ? 'File analysis failed' : 'File analysed', detail: e.filename })),
    ...claimRuns.flatMap((c) => [
      { at: c.created_at, title: 'Claim text read', detail: count(c.claims, 'statement') },
      ...(c.status === 'completed' || c.status === 'failed' ? [{ at: c.finished_at, title: c.status === 'completed' ? 'Claim research finished' : 'Claim research ended incomplete', detail: '' }] : []),
    ]),
    ...(retrieved.length ? [{ at: retrieved[0], title: 'First source saved', detail: '' }] : []),
    ...(retrieved.length > 1 ? [{ at: retrieved.at(-1)!, title: 'Last source saved', detail: count(retrieved.length, 'source') }] : []),
    ...runs.flatMap((r) => [
      { at: r.created_at, title: 'Run requested', detail: mark(r.id) },
      ...(r.status === 'running' ? [] : [{ at: r.finished_at, title: ended[r.status], detail: mark(r.id) }]),
    ]),
    ...(run.report ? [{ at: run.report.generated_at, title: 'Report written', detail: '' }] : []),
  ]
  const valid = (at: string | null) => !!at && !Number.isNaN(Date.parse(at))
  return { recorded: all.filter((e) => valid(e.at)).sort((a, b) => Date.parse(a.at!) - Date.parse(b.at!)), untimed: all.filter((e) => !valid(e.at)) }
}

export default function Timeline({ investigation, runs, run }: { investigation: InvestigationDetail; runs: RunSummary[]; run: InvestigationRun }) {
  const research = useApi<ClaimRunSummary[]>(`/claim-runs?investigation_id=${encodeURIComponent(investigation.id)}`)
  // The run on screen is polled, the list is not.
  const current = [...runs.filter((r) => r.id !== run.id), { ...runs.find((r) => r.id === run.id)!, ...run, claims: null, sources: null }]
  const { recorded, untimed } = events(investigation, current, run, research.data)
  return (
    <div className="grid items-start gap-4 lg:grid-cols-2">
      <Panel title="Recorded events">
        <p className="mb-4 text-sm text-muted">Each time below was saved when the event happened. When files or claims are processed again, only the newest time is kept.</p>
        {research.error && <ErrorNote>The claim research times could not be loaded. {research.error}</ErrorNote>}
        <ol className="ml-1.5 border-l border-line">
          {recorded.map((e, i) => (
            <li key={i} className="relative pb-4 pl-5 text-sm last:pb-0">
              <span className="absolute top-1.5 -left-[5px] size-2.5 rounded-full bg-accent" aria-hidden />
              <time dateTime={e.at!} className="text-xs text-muted">{formatDate(e.at, 'medium')}</time>
              <p className="font-medium">{e.title}</p>
              {e.detail && <p className="wrap-anywhere text-muted">{e.detail}</p>}
            </li>
          ))}
        </ol>
        {untimed.length > 0 && (
          <>
            <h3 className="mt-5 text-sm font-medium">No time recorded</h3>
            <ul className="mt-2 grid gap-1 text-sm text-muted">{untimed.map((e, i) => <li key={i} className="wrap-anywhere">{e.title}{e.detail && `: ${e.detail}`}</li>)}</ul>
          </>
        )}
      </Panel>
      <Panel title="Steps of this run">
        <p className="mb-4 text-sm text-muted">The order, result and duration of each step are recorded. The time of day is not, so steps are not placed among the events.</p>
        {run.trace.length ? <Steps trace={run.trace} durations /> : <p className="text-sm text-muted">No steps are recorded for this run.</p>}
      </Panel>
    </div>
  )
}
