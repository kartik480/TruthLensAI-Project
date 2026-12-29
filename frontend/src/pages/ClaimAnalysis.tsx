import { Search } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { Link, useSearchParams } from 'react-router'
import {
  errorMessage, formatDate, investigate, isResearching, retryResearch, submitClaim, useApi, type ClaimRun, type ClaimRunSummary, type Health,
  type RunAssessment, type RunStatus,
} from '../api'
import ClaimReport from '../components/ClaimReport'
import { ErrorNote, Loading, PageHeader, Panel, StatusLabel, primaryButton } from '../components/ui'

const asInvestigationStatus = (s: RunStatus) =>
  ({ extracted: 'pending', researching: 'processing', completed: 'completed', failed: 'partial' } as const)[s]
const runLabel: Record<RunStatus, string> = {
  extracted: 'Extracted, not researched',
  researching: 'Researching',
  completed: 'Research complete',
  failed: 'Research incomplete',
}
const anyResearching = (runs: ClaimRunSummary[]) => runs.some(isResearching)
const envFor: Record<string, string> = { web: 'TRUTHLENS_TAVILY_API_KEY', fact_check: 'TRUTHLENS_GOOGLE_FACTCHECK_API_KEY' }
const providerName: Record<string, string> = { wikipedia: 'Wikipedia', web: 'Web search (Tavily)', fact_check: 'Fact-check search (Google)' }

function ProviderNotice({ health }: { health?: Health }) {
  if (!health) return null
  const missing = Object.entries(health.research_providers).filter(([, s]) => s !== 'enabled')
  if (!missing.length) return null
  return (
    <p role="note" className="mb-6 rounded-md border border-line bg-surface p-3 text-sm text-muted">
      Not searched:{' '}
      {missing.map(([p, s], i) => (
        <span key={p}>
          {i > 0 && '; '}
          {providerName[p]} ({s === 'disabled' ? 'disabled in TRUTHLENS_RESEARCH_PROVIDERS' : <>set <code className="font-mono text-ink">{envFor[p]}</code> in backend/.env</>})
        </span>
      ))}
      . Results only reflect the providers that ran.
    </p>
  )
}

function Retry({ id, onStarted }: { id: string; onStarted: () => void }) {
  const [busy, setBusy] = useState(false)
  const [failure, setFailure] = useState<string>()
  return (
    <div className="grid justify-items-start gap-2">
      <button
        className={primaryButton}
        disabled={busy}
        onClick={() => {
          setBusy(true)
          retryResearch(id).then(onStarted, (e) => { setFailure(errorMessage(e)); setBusy(false) })
        }}
      >
        Retry incomplete research
      </button>
      {failure && <ErrorNote>{failure}</ErrorNote>}
    </div>
  )
}

function Run({ id, researchError }: { id: string; researchError?: string }) {
  // Bumped after a retry so both requests run again and polling resumes.
  const [attempt, setAttempt] = useState(0)
  const { data, error } = useApi<RunAssessment>(`/claim-runs/${encodeURIComponent(id)}/assessment?attempt=${attempt}`, isResearching)
  const run = useApi<ClaimRun>(`/claim-runs/${encodeURIComponent(id)}?attempt=${attempt}`, isResearching)
  if (error) return <ErrorNote>{error}</ErrorNote>
  if (!data) return <Loading />
  return (
    <div className="grid gap-4">
      <div className="flex flex-wrap items-center gap-4 text-sm">
        <StatusLabel status={asInvestigationStatus(data.status)} />
        <span className="text-muted">{runLabel[data.status]}</span>
        <Link to={`/investigations/${data.investigation_id}`} className="text-accent hover:underline">Open investigation</Link>
      </div>
      {researchError && <ErrorNote>Research could not start: {researchError}</ErrorNote>}
      {run.data?.error && <ErrorNote>{run.data.error}</ErrorNote>}
      {data.status !== 'researching' && data.claims.some((c) => c.assessment && !c.assessment.research_complete) && <Retry key={attempt} id={id} onStarted={() => setAttempt(attempt + 1)} />}
      {run.data && (
        <Panel title="Submitted text">
          <p className="text-sm break-words whitespace-pre-wrap">{run.data.original_text}</p>
          <p className="mt-2 text-xs text-muted">Submitted {formatDate(run.data.created_at)}. {data.claims.length} statement(s) extracted.</p>
        </Panel>
      )}
      {data.claims.length === 0 && <p className="text-sm text-muted">No statements could be extracted from this text.</p>}
      {data.claims.map((c, i) => <ClaimReport key={c.claim_id} claim={c} index={i} runStatus={data.status} />)}
    </div>
  )
}

export default function ClaimAnalysis() {
  const [params, setParams] = useSearchParams()
  const health = useApi<Health>('/health')
  const history = useApi<ClaimRunSummary[]>('/claim-runs', anyResearching)
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string>()
  const [researchError, setResearchError] = useState<string>()
  const selected = params.get('run') ?? history.data?.[0]?.id
  const max = health.data?.max_claim_chars ?? 20000

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (!text.trim()) return setError('Enter the text to check.')
    setError(undefined)
    setBusy(true)
    try {
      const run = await submitClaim(text)
      setResearchError(await investigate(run))
      setText('')
      setParams({ run: run.id })
    } catch (e) {
      setError(errorMessage(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <PageHeader title="Claim verification">
        Extracts the factual statements in a text, searches for sources, and compares what they say. Opinions and predictions are labelled, not checked.
      </PageHeader>
      <ProviderNotice health={health.data} />
      <form onSubmit={submit} noValidate className="mb-8 grid max-w-3xl gap-3">
        <label className="grid gap-2 text-sm font-medium">
          Text to investigate
          <textarea
            value={text}
            onChange={(e) => setText(e.target.value)}
            maxLength={max}
            disabled={busy}
            rows={6}
            aria-invalid={!!error}
            placeholder="Paste a claim, a post or an article paragraph. Each sentence is checked separately."
            className="rounded-md border border-line bg-surface p-3 font-normal placeholder:text-muted"
          />
        </label>
        <p className="text-xs text-muted">{text.length.toLocaleString()} / {max.toLocaleString()} characters</p>
        {error && <ErrorNote>{error}</ErrorNote>}
        <button className={`${primaryButton} justify-self-start`} disabled={busy || !text.trim()}>
          <Search className="size-4" aria-hidden /> {busy ? 'Extracting claims…' : 'Investigate'}
        </button>
      </form>

      {history.error ? <ErrorNote>{history.error}</ErrorNote> : !history.data ? <Loading /> : !selected ? (
        <p className="text-sm text-muted">No claim investigations yet. Submit a text to see its report here.</p>
      ) : (
        <>
          <label className="mb-6 grid max-w-xl gap-2 text-sm font-medium">
            Claim investigation
            <select
              value={selected}
              onChange={(e) => {
                setResearchError(undefined)
                setParams({ run: e.target.value })
              }}
              className="w-full rounded-md border border-line bg-surface p-2 font-normal"
            >
              {!history.data.some((r) => r.id === selected) && <option value={selected}>Selected run</option>}
              {history.data.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.original_text.slice(0, 70)}{r.original_text.length > 70 ? '…' : ''} ({formatDate(r.created_at)}, {runLabel[r.status].toLowerCase()})
                </option>
              ))}
            </select>
          </label>
          <Run key={selected} id={selected} researchError={researchError} />
        </>
      )}
    </>
  )
}
