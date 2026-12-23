import { useParams } from 'react-router'
import { formatDate, formatSize, isRunning, useApi, type ImageModel, type InvestigationDetail as Detail } from '../api'
import ImageReport, { Limitations } from '../components/ImageReport'
import { ErrorNote, Loading, PageHeader, Panel, StatusLabel } from '../components/ui'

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
        {(data.claim || data.evidence.some((e) => e.kind !== 'image')) && (
          <Panel title="Not analyzed">
            <p className="text-sm text-muted">
              Only images are analyzed so far. Claims, video and audio in this investigation are stored but have no findings.
            </p>
          </Panel>
        )}
      </div>
    </>
  )
}
