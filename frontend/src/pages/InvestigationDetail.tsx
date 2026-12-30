import { Download } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router'
import {
  cancelRun, errorMessage, formatDate, isActive, isRunning, latest, startRun, useApi, type ImageModel, type InvestigationDetail as Detail,
  type InvestigationRun, type RunSummary,
} from '../api'
import EvidenceGraph from '../components/EvidenceGraph'
import { Compare, Sources } from '../components/EvidenceViews'
import FileContext from '../components/FileContext'
import { Limitations } from '../components/ImageReport'
import MediaReport from '../components/MediaReport'
import RunReport, { Steps } from '../components/RunReport'
import Timeline from '../components/Timeline'
import { ErrorNote, Loading, PageHeader, Panel, StatusLabel, primaryButton } from '../components/ui'

type OnStatus = (status: Detail['status']) => void
const views = { overview: 'Overview', compare: 'Compare evidence', graph: 'Evidence graph', sources: 'Sources', files: 'Files', timeline: 'Timeline' }
type View = keyof typeof views

function Files({ data, run }: { data: Detail; run?: InvestigationRun }) {
  const model = useApi<ImageModel>('/models/image')
  if (!data.evidence.length) return <p className="text-sm text-muted">No file was uploaded to this investigation.</p>
  return (
    <div className="grid gap-10">
      {data.evidence.map((e) => (
        <div key={e.id} className="grid gap-4">
          <MediaReport evidence={e} model={model.data} />
          <FileContext evidence={e} report={run?.report} />
        </div>
      ))}
      {model.data && data.evidence.some((e) => e.kind === 'image') && <Limitations model={model.data} />}
    </div>
  )
}

function Overview({ data, run }: { data: Detail; run: InvestigationRun }) {
  const r = run.report
  const unfinished = run.trace.filter((s) => s.status === 'partial' || s.status === 'failed')
  const facts: [string, string | number][] = [
    ['Opened', formatDate(data.created_at)],
    ['Last activity', formatDate(latest([data.created_at, run.created_at, run.finished_at, ...data.evidence.map((e) => e.analysis?.created_at)]))],
    ['Files', data.evidence.length],
    ['Claims', r ? r.claims.length : 'No report'],
    ['Passages', r ? r.sources.reduce((n, s) => n + s.relations.length, 0) : 'No report'],
    ['Sources', r ? r.sources.length : 'No report'],
  ]
  const list = run.trace.length ? <Steps trace={run.trace} /> : <p className="text-sm text-muted">{isActive(run) ? 'Waiting to start. Investigations run one at a time.' : 'No steps are recorded for this run.'}</p>
  return (
    <div className="grid gap-4">
      <dl className="grid grid-cols-2 gap-px overflow-hidden rounded-lg border border-line bg-line sm:grid-cols-3 xl:grid-cols-6">
        {facts.map(([k, v]) => <div key={k} className="bg-surface p-4"><dt className="text-xs text-muted">{k}</dt><dd className="mt-1 text-sm font-semibold">{v}</dd></div>)}
      </dl>
      {isActive(run) ? <Panel title="Investigation in progress"><div aria-live="polite">{list}</div></Panel>
        : unfinished.length || !r ? <Panel title={unfinished.length ? `Investigation steps: ${unfinished.length} did not finish` : 'Investigation steps'}>{list}</Panel>
          : <details className="rounded-lg border border-line bg-surface p-5"><summary className="cursor-pointer text-sm font-semibold">Investigation steps</summary><div className="mt-4">{list}</div></details>}
      <RunReport run={run} />
    </div>
  )
}

function Run({ id, data, runs, again, onStatus }: { id: string; data: Detail; runs: RunSummary[]; again: () => void; onStatus: OnStatus }) {
  const [params, setParams] = useSearchParams()
  const { data: run, error } = useApi<InvestigationRun>(`/runs/${encodeURIComponent(id)}`, isActive)
  const status = run?.status
  const [cancelling, setCancelling] = useState(false)
  const [failure, setFailure] = useState<string>()
  const view = (Object.keys(views).includes(params.get('view') ?? '') ? params.get('view') : 'overview') as View
  async function cancel() {
    setCancelling(true)
    setFailure(undefined)
    try {
      await cancelRun(id)
    } catch (e) {
      setCancelling(false)
      setFailure(errorMessage(e))
    }
  }
  useEffect(() => {
    if (status) onStatus(status === 'running' ? 'processing' : status)
  }, [status, onStatus])
  if (error) return <ErrorNote>{error}</ErrorNote>
  if (!run) return <Loading />
  // An address can name a run of another investigation. Its evidence must not appear under this one.
  if (run.investigation_id !== data.id) return <ErrorNote>This run belongs to another investigation. <Link to={`/investigations/${run.investigation_id}?run=${run.id}`} className="underline">Open that investigation</Link></ErrorNote>
  const { report } = run
  const needsReport = (content: (r: NonNullable<typeof report>) => React.ReactNode) =>
    report ? content(report) : <p className="text-sm text-muted">{isActive(run) ? 'This appears when the investigation has finished.' : 'This run ended without a report, so there is nothing to show here. The overview shows what happened.'}</p>
  return (
    <>
      <div className="mb-4 flex flex-wrap items-center gap-4 text-sm">
        {report && <a href={`/api/runs/${run.id}/report.html`} download className={primaryButton}><Download className="size-4" aria-hidden /> Download report</a>}
        {isActive(run) ? <button className="text-accent hover:underline disabled:opacity-60" disabled={cancelling} onClick={cancel}>{cancelling ? 'Cancelling after the current piece of work…' : 'Cancel'}</button>
          : <button className="text-accent hover:underline" onClick={again}>Run again</button>}
        {report?.claim_run_id && <Link to={`/claims?run=${report.claim_run_id}`} className="text-accent hover:underline">Open the full claim report</Link>}
        {runs.length > 1 && (
          <label className="flex items-center gap-2 md:ml-auto">
            Run
            <select value={id} onChange={(e) => setParams({ run: e.target.value, view })} className="max-w-60 rounded-md border border-line bg-surface p-1.5">
              {!runs.some((r) => r.id === id) && <option value={id}>{formatDate(run.created_at)}, {run.status}</option>}
              {runs.map((r) => <option key={r.id} value={r.id}>{formatDate(r.created_at)}, {r.id === id ? run.status : r.status}</option>)}
            </select>
          </label>
        )}
      </div>
      {failure && <ErrorNote>{failure}</ErrorNote>}
      <nav aria-label="Workspace" className="mb-6 flex flex-wrap gap-x-1 border-b border-line">
        {(Object.keys(views) as View[]).map((v) => (
          <Link
            key={v}
            to={{ search: `?${new URLSearchParams({ run: id, view: v })}` }}
            aria-current={v === view ? 'page' : undefined}
            className={`border-b-2 px-3 py-2 text-sm whitespace-nowrap ${v === view ? 'border-accent font-semibold' : 'border-transparent text-muted hover:text-ink'}`}
          >
            {views[v]}
          </Link>
        ))}
      </nav>
      {view === 'overview' && <Overview data={data} run={run} />}
      {view === 'compare' && needsReport((r) => <Compare report={r} />)}
      {view === 'graph' && needsReport((r) => <EvidenceGraph report={r} />)}
      {view === 'sources' && needsReport((r) => <Sources report={r} />)}
      {view === 'files' && <Files data={data} run={run} />}
      {view === 'timeline' && <Timeline investigation={data} runs={runs} run={run} />}
    </>
  )
}

function Runs({ data, onStatus }: { data: Detail; onStatus: OnStatus }) {
  const [params, setParams] = useSearchParams()
  const [started, setStarted] = useState(0)
  const { data: runs, error } = useApi<RunSummary[]>(`/runs?investigation_id=${encodeURIComponent(data.id)}${started ? `&started=${started}` : ''}`)
  const [failure, setFailure] = useState<string>()
  async function start() {
    setFailure(undefined)
    try {
      setParams({ run: (await startRun(data.id)).id }, { replace: true })
      setStarted(started + 1) // reads the list again
    } catch (e) {
      setFailure(errorMessage(e))
    }
  }
  const id = params.get('run') ?? runs?.[0]?.id
  return (
    <>
      {failure && <ErrorNote>{failure}</ErrorNote>}
      {error ? <ErrorNote>{error}</ErrorNote> : !runs ? <Loading /> : id ? <Run key={id} id={id} data={data} runs={runs} again={start} onStatus={onStatus} /> : (
        <div className="grid gap-4">
          <Panel title="Investigation">
            <p className="mb-3 text-sm text-muted">Not investigated yet. This checks the files, researches the claim and combines the findings.</p>
            <button className={primaryButton} onClick={start}>Start investigation</button>
          </Panel>
          <Files data={data} />
        </div>
      )}
    </>
  )
}

export default function InvestigationDetail() {
  const { id } = useParams()
  const { data, error } = useApi<Detail>(`/investigations/${encodeURIComponent(id!)}`, isRunning)
  // The run on screen decides the label: it can be older than the newest one, or just restarted.
  const [shown, setShown] = useState<Detail['status']>()
  useEffect(() => setShown(undefined), [id])
  if (error) return <ErrorNote>{error}</ErrorNote>
  if (!data) return <Loading />
  return (
    <>
      <PageHeader title="Investigation" action={<StatusLabel status={shown ?? data.status} />}>
        <span className="font-mono text-xs break-all">{data.id}</span>
        {data.claim && <p className="mt-2 max-h-40 overflow-y-auto text-base break-words whitespace-pre-wrap text-ink">{data.claim}</p>}
      </PageHeader>
      <Runs data={data} onStatus={setShown} />
    </>
  )
}
