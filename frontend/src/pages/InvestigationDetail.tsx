import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import {
  errorMessage, extractClaims, formatDate, formatSize, investigate, isResearching, isRunning, useApi, type ClaimRunSummary,
  type ImageModel, type InvestigationDetail as Detail,
} from '../api'
import { outcomes } from '../components/ClaimReport'
import ImageReport, { Limitations } from '../components/ImageReport'
import { ErrorNote, Loading, PageHeader, Panel, StatusLabel, primaryButton } from '../components/ui'

const anyResearching = (runs: ClaimRunSummary[]) => runs.some(isResearching)

function ClaimRuns({ investigationId }: { investigationId: string }) {
  const navigate = useNavigate()
  const { data, error } = useApi<ClaimRunSummary[]>(`/claim-runs?investigation_id=${encodeURIComponent(investigationId)}`, anyResearching)
  const [busy, setBusy] = useState(false)
  const [failure, setFailure] = useState<string>()
  async function start() {
    setBusy(true)
    try {
      const run = await extractClaims(investigationId)
      await investigate(run)
      navigate(`/claims?run=${run.id}`)
    } catch (e) {
      setFailure(errorMessage(e))
      setBusy(false)
    }
  }
  const latest = data?.[0]
  return (
    <Panel title="Claim verification">
      {error ? <ErrorNote>{error}</ErrorNote> : !data ? <Loading /> : latest ? (
        <div className="grid gap-2 text-sm">
          <p>
            {latest.claims} statement(s), {latest.verifiable} verifiable. {latest.status === 'researching' ? 'Research is running.' : ''}
            {Object.entries(latest.outcomes).filter(([o]) => o !== 'not_verifiable').map(([o, n]) => ` ${outcomes[o as keyof typeof outcomes].label}: ${n}.`)}
            {latest.incomplete > 0 && ` Research incomplete: ${latest.incomplete}.`}
          </p>
          <Link to={`/claims?run=${latest.id}`} className="text-accent hover:underline">Open the claim report</Link>
        </div>
      ) : (
        <div className="grid gap-3 justify-items-start">
          <p className="text-sm text-muted">The claim has not been checked yet.</p>
          <button className={primaryButton} disabled={busy} onClick={start}>{busy ? 'Extracting…' : 'Extract and research claims'}</button>
        </div>
      )}
      {failure && <div className="mt-3"><ErrorNote>{failure}</ErrorNote></div>}
    </Panel>
  )
}

export default function InvestigationDetail() {
  const { id } = useParams()
  const { data, error } = useApi<Detail>(`/investigations/${encodeURIComponent(id!)}`, isRunning)
  const model = useApi<ImageModel>('/models/image')
  if (error) return <ErrorNote>{error}</ErrorNote>
  if (!data) return <Loading />
  return (
    <>
      <PageHeader title="Investigation" action={<StatusLabel status={data.status} />}>
        <span className="font-mono text-xs break-all">{data.id}</span>
        <span className="block">Opened {formatDate(data.created_at)}</span>
      </PageHeader>
      <div className="grid gap-4">
        {data.claim && (
          <Panel title="Claim">
            <p className="text-sm break-words whitespace-pre-wrap">{data.claim}</p>
          </Panel>
        )}
        {data.claim && <ClaimRuns investigationId={data.id} />}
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
        {data.evidence.filter((e) => e.kind === 'image').map((e) => (
          <ImageReport key={e.id} evidence={e} model={model.data} />
        ))}
        {model.data && data.evidence.some((e) => e.kind === 'image') && <Limitations model={model.data} />}
        {data.evidence.some((e) => e.kind !== 'image') && (
          <Panel title="Not analyzed">
            <p className="text-sm text-muted">
              Video and audio are not analyzed yet. They are stored but have no findings.
            </p>
          </Panel>
        )}
      </div>
    </>
  )
}
