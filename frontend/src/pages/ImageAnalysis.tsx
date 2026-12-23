import { Link, useSearchParams } from 'react-router'
import { formatDate, hasImage, isRunning, useApi, type ImageModel, type Investigation, type InvestigationDetail } from '../api'
import ImageReport, { Limitations } from '../components/ImageReport'
import { ErrorNote, Loading, PageHeader, StatusLabel, primaryButton } from '../components/ui'

function Selected({ id }: { id: string }) {
  const { data, error } = useApi<InvestigationDetail>(`/investigations/${encodeURIComponent(id)}`, isRunning)
  const model = useApi<ImageModel>('/models/image')
  if (error) return <ErrorNote>{error}</ErrorNote>
  if (!data) return <Loading />
  return (
    <div className="grid gap-4">
      <div className="flex flex-wrap items-center gap-4 text-sm">
        <StatusLabel status={data.status} />
        <Link to={`/investigations/${data.id}`} className="text-accent hover:underline">Open full investigation</Link>
      </div>
      {data.evidence.filter((e) => e.kind === 'image').map((e) => <ImageReport key={e.id} evidence={e} model={model.data} />)}
      {model.data && <Limitations model={model.data} />}
    </div>
  )
}

export default function ImageAnalysis() {
  const [params, setParams] = useSearchParams()
  const { data, error } = useApi<Investigation[]>('/investigations')
  const items = data?.filter(hasImage)
  const selected = params.get('id') ?? items?.[0]?.id
  return (
    <>
      <PageHeader title="Image analysis" action={<Link to="/new" className={primaryButton}>Analyze an image</Link>}>
        AI generation check, metadata, file integrity and forensic indicators.
      </PageHeader>
      {error ? <ErrorNote>{error}</ErrorNote> : !items ? <Loading /> : !selected ? (
        <p className="text-sm text-muted">No images yet. Upload one to see its analysis here.</p>
      ) : (
        <>
          <label className="mb-6 grid max-w-xl gap-2 text-sm font-medium">
            Investigation
            <select
              value={selected}
              onChange={(e) => setParams({ id: e.target.value })}
              className="w-full rounded-md border border-line bg-surface p-2 font-normal"
            >
              {items.map((i) => (
                <option key={i.id} value={i.id}>
                  {i.evidence.filter((e) => e.kind === 'image').map((e) => e.filename).join(', ')} ({formatDate(i.created_at)})
                </option>
              ))}
            </select>
          </label>
          <Selected key={selected} id={selected} />
        </>
      )}
    </>
  )
}
