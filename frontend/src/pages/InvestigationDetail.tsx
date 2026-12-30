import { useEffect, useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router'
import {
  cancelRun, errorMessage, formatDate, formatSize, isActive, isRunning, startRun, useApi, type ImageModel, type InvestigationDetail as Detail,
  type InvestigationRun, type RunSummary,
} from '../api'
import { Limitations } from '../components/ImageReport'
import MediaReport from '../components/MediaReport'
import RunReport, { Steps } from '../components/RunReport'
import { ErrorNote, Loading, PageHeader, Panel, StatusLabel, primaryButton } from '../components/ui'

type OnStatus = (status: Detail['status']) => void

function Run({ id, again, onStatus }: { id: string; again: () => void; onStatus: OnStatus }) {
  const { data, error } = useApi<InvestigationRun>(`/runs/${encodeURIComponent(id)}`, isActive)
  const status = data?.status
  const [cancelling, setCancelling] = useState(false)
  const [failure, setFailure] = useState<string>()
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
  if (!data) return <Loading />
  return (
    <>
      <Panel title={isActive(data) ? 'Investigation in progress' : 'Investigation steps'}>
        <div aria-live="polite">{data.trace.length ? <Steps trace={data.trace} /> : <p className="text-sm text-muted">Waiting to start. Investigations run one at a time.</p>}</div>
        <div className="mt-4 flex flex-wrap items-center gap-4 text-sm">
          {isActive(data) && <button className="text-accent hover:underline disabled:opacity-60" disabled={cancelling} onClick={cancel}>{cancelling ? 'Cancelling after the current piece of work…' : 'Cancel'}</button>}
          {!isActive(data) && <button className="text-accent hover:underline" onClick={again}>Run again</button>}
          {data.report?.claim_run_id && <Link to={`/claims?run=${data.report.claim_run_id}`} className="text-accent hover:underline">Open the full claim report</Link>}
        </div>
        {failure && <ErrorNote>{failure}</ErrorNote>}
      </Panel>
      <RunReport run={data} />
    </>
  )
}

function Runs({ investigationId, onStatus }: { investigationId: string; onStatus: OnStatus }) {
  const [params, setParams] = useSearchParams()
  const { data, error } = useApi<RunSummary[]>(`/runs?investigation_id=${encodeURIComponent(investigationId)}`)
  const [failure, setFailure] = useState<string>()
  async function start() {
    setFailure(undefined)
    try {
      setParams({ run: (await startRun(investigationId)).id }, { replace: true })
    } catch (e) {
      setFailure(errorMessage(e))
    }
  }
  const id = params.get('run') ?? data?.[0]?.id
  return (
    <>
      {failure && <ErrorNote>{failure}</ErrorNote>}
      {error ? <ErrorNote>{error}</ErrorNote> : !data ? <Loading /> : id ? <Run key={id} id={id} again={start} onStatus={onStatus} /> : (
        <Panel title="Investigation">
          <p className="mb-3 text-sm text-muted">Not investigated yet. This checks the files, researches the claim and combines the findings.</p>
          <button className={primaryButton} onClick={start}>Start investigation</button>
        </Panel>
      )}
    </>
  )
}

export default function InvestigationDetail() {
  const { id } = useParams()
  const { data, error } = useApi<Detail>(`/investigations/${encodeURIComponent(id!)}`, isRunning)
  const model = useApi<ImageModel>('/models/image')
  // The run on screen decides the label: it can be older than the newest one, or just restarted.
  const [shown, setShown] = useState<Detail['status']>()
  useEffect(() => setShown(undefined), [id])
  if (error) return <ErrorNote>{error}</ErrorNote>
  if (!data) return <Loading />
  return (
    <>
      <PageHeader title="Investigation" action={<StatusLabel status={shown ?? data.status} />}>
        <span className="font-mono text-xs break-all">{data.id}</span>
        <span className="block">Opened {formatDate(data.created_at)}</span>
      </PageHeader>
      <div className="grid gap-4">
        {data.claim && (
          <Panel title="Claim">
            <p className="text-sm break-words whitespace-pre-wrap">{data.claim}</p>
          </Panel>
        )}
        <Runs investigationId={data.id} onStatus={setShown} />
        {data.evidence.length > 0 && (
          <Panel title="Files">
            <ul className="divide-y divide-line">
              {data.evidence.map((e) => (
                <li key={e.id} className="py-3 first:pt-0 last:pb-0">
                  <p className="text-sm break-words">{e.filename}</p>
                  <p className="mt-0.5 text-xs text-muted">{e.kind}, {e.format.toUpperCase()}, {formatSize(e.size)}</p>
                  <p className="mt-1 font-mono text-xs break-all text-muted">SHA-256 {e.sha256}</p>
                </li>
              ))}
            </ul>
          </Panel>
        )}
        {data.evidence.map((e) => <MediaReport key={e.id} evidence={e} model={model.data} />)}
        {model.data && data.evidence.some((e) => e.kind === 'image') && <Limitations model={model.data} />}
      </div>
    </>
  )
}
