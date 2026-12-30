import { useSearchParams } from 'react-router'
import { hasKind, isActive, isRunning, useApi, type Investigation, type Kind, type RunSummary } from '../api'
import { ErrorNote, InvestigationList, Loading, PageHeader, count } from '../components/ui'

const anyRunning = (items: Investigation[]) => items.some(isRunning)
const anyActive = (runs: RunSummary[]) => runs.some(isActive)
const statuses: Record<Investigation['status'], string> = { pending: 'Pending', processing: 'Processing', completed: 'Completed', partial: 'Partial', failed: 'Failed', cancelled: 'Cancelled' }
const kinds: Record<Kind | 'none', string> = { image: 'With images', video: 'With videos', audio: 'With audio', none: 'Claim only' }
const field = 'w-full rounded-md border border-line bg-surface p-2 font-normal placeholder:text-muted'

export default function History() {
  const { data, error } = useApi<Investigation[]>('/investigations', anyRunning)
  const runs = useApi<RunSummary[]>('/runs', anyActive)
  // Kept in the address, so going back from an investigation keeps the search.
  const [params, setParams] = useSearchParams()
  const [q, status, kind] = ['q', 'status', 'kind'].map((k) => params.get(k) ?? '')
  const set = (key: string, value: string) => setParams((old) => {
    if (value) old.set(key, value)
    else old.delete(key)
    return old
  }, { replace: true })
  const wanted = q.trim().toLowerCase()
  const shown = data?.filter((i) =>
    (!status || i.status === status) && (!kind || (kind === 'none' ? !i.evidence.length : hasKind(i, kind as Kind))) &&
    [i.id, i.claim, ...i.evidence.map((e) => e.filename), runs.data?.find((r) => r.investigation_id === i.id)?.assessment].some((t) => t?.toLowerCase().includes(wanted)))
  return (
    <>
      <PageHeader title="Investigations">The 200 most recent investigations, newest first.</PageHeader>
      {error ? <ErrorNote>{error}</ErrorNote> : !data || !shown ? <Loading /> : data.length === 0 ? <p className="text-sm text-muted">No investigations yet.</p> : (
        <>
          <div role="search" className="mb-4 grid gap-3 text-sm font-medium sm:grid-cols-[minmax(0,1fr)_12rem_12rem]">
            <label className="grid gap-1.5">Search<input type="search" value={q} onChange={(e) => set('q', e.target.value)} placeholder="Claim, file name, result or ID" className={field} /></label>
            <label className="grid gap-1.5">Status
              <select value={status} onChange={(e) => set('status', e.target.value)} className={field}>
                <option value="">Any status</option>{Object.entries(statuses).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              </select>
            </label>
            <label className="grid gap-1.5">Content
              <select value={kind} onChange={(e) => set('kind', e.target.value)} className={field}>
                <option value="">Any content</option>{Object.entries(kinds).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              </select>
            </label>
          </div>
          <p role="status" className="mb-2 flex gap-3 text-sm text-muted">
            {shown.length === data.length ? count(data.length, 'investigation') : `${shown.length} of ${count(data.length, 'investigation')}`}
            {shown.length < data.length && <button className="text-accent hover:underline" onClick={() => setParams({}, { replace: true })}>Clear filters</button>}
          </p>
          {runs.error && <ErrorNote>Results and counts could not be loaded. {runs.error}</ErrorNote>}
          {shown.length ? <div className="rounded-lg border border-line bg-surface p-3"><InvestigationList items={shown} runs={runs.data} /></div>
            : <p className="text-sm text-muted">No investigation matches these filters.</p>}
        </>
      )}
    </>
  )
}
