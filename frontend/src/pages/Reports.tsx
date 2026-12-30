import { Link, useSearchParams } from 'react-router'
import { formatDate, isActive, useApi, type InvestigationRun, type RunSummary } from '../api'
import EvidenceGraph from '../components/EvidenceGraph'
import { ErrorNote, Loading, PageHeader, Panel, count, primaryButton } from '../components/ui'

const anyActive = (runs: RunSummary[]) => runs.some(isActive)
const state = { running: 'Running', completed: 'Completed', partial: 'Partial, some steps did not finish', failed: 'Failed', cancelled: 'Cancelled' }

export function Reports() {
  const { data, error } = useApi<RunSummary[]>('/runs', anyActive)
  return (
    <>
      <PageHeader title="Reports">One report per finished investigation run, newest first.</PageHeader>
      {error ? <ErrorNote>{error}</ErrorNote> : !data ? <Loading /> : data.length === 0 ? (
        <p className="text-sm text-muted">No reports yet. Open an investigation and start it.</p>
      ) : (
        <ul className="divide-y divide-line rounded-lg border border-line bg-surface px-5">
          {data.map((r) => (
            <li key={r.id} className="flex flex-wrap items-center justify-between gap-3 py-4 text-sm">
              <span className="min-w-0 flex-1">
                <Link to={`/investigations/${r.investigation_id}?run=${r.id}`} className="block truncate font-medium text-accent hover:underline">{r.title}</Link>
                <span className="text-xs text-muted">{formatDate(r.created_at)}, {state[r.status]}{r.assessment && `. ${r.assessment}`}</span>
                {r.claims !== null && <span className="block text-xs text-muted">{count(r.claims, 'claim')}, {count(r.passages!, 'passage')}, {count(r.sources!, 'source')}</span>}
              </span>
              {r.assessment && <a href={`/api/runs/${r.id}/report.html`} download className="text-accent hover:underline">Download</a>}
            </li>
          ))}
        </ul>
      )}
    </>
  )
}

function Drawn({ id }: { id: string }) {
  const { data, error } = useApi<InvestigationRun>(`/runs/${encodeURIComponent(id)}`)
  if (error) return <ErrorNote>{error}</ErrorNote>
  if (!data) return <Loading />
  return data.report ? <Panel title="Evidence graph"><EvidenceGraph report={data.report} /></Panel> : <p className="text-sm text-muted">This run has no graph.</p>
}

export function Graph() {
  const [params, setParams] = useSearchParams()
  const { data, error } = useApi<RunSummary[]>('/runs')
  const items = data?.filter((r) => r.assessment)
  const selected = params.get('run') ?? items?.[0]?.id
  return (
    <>
      <PageHeader title="Evidence graph" action={<Link to="/new" className={primaryButton}>New investigation</Link>}>
        How sources, quoted passages, claims and files connect in one investigation.
      </PageHeader>
      {error ? <ErrorNote>{error}</ErrorNote> : !items ? <Loading /> : !selected ? (
        <p className="text-sm text-muted">No finished investigations yet.</p>
      ) : (
        <>
          <label className="mb-6 grid max-w-xl gap-2 text-sm font-medium">
            Investigation
            <select value={selected} onChange={(e) => setParams({ run: e.target.value })} className="w-full rounded-md border border-line bg-surface p-2 font-normal">
              {items.map((r) => <option key={r.id} value={r.id}>{r.title.slice(0, 80)} ({formatDate(r.created_at)})</option>)}
            </select>
          </label>
          <Drawn key={selected} id={selected} />
        </>
      )}
    </>
  )
}
