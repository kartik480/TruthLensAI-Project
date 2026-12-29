import type { ReactNode } from 'react'
import { Link, useSearchParams } from 'react-router'
import { formatDate, hasKind, isRunning, useApi, type ImageModel, type Investigation, type InvestigationDetail, type Kind } from '../api'
import CompareImage from '../components/CompareImage'
import { Limitations } from '../components/ImageReport'
import MediaReport from '../components/MediaReport'
import { ErrorNote, Loading, PageHeader, StatusLabel, primaryButton } from '../components/ui'

const pages: Record<Kind, { title: string; text: string; action: string; empty: string; extra?: ReactNode }> = {
  image: {
    title: 'Image analysis', action: 'Analyze an image', empty: 'No images yet. Upload one to see its analysis here.',
    text: 'AI generation check, metadata, file integrity and forensic indicators.', extra: <CompareImage />,
  },
  video: {
    title: 'Video analysis', action: 'Analyze a video', empty: 'No videos yet. Upload one to see its analysis here.',
    text: 'A prototype that checks single frames and the sound. It does not examine motion or lip sync.',
  },
  audio: {
    title: 'Audio analysis', action: 'Analyze a recording', empty: 'No recordings yet. Upload one to see its analysis here.',
    text: 'A prototype synthetic voice check with sound measurements. It missed all 40 modern AI voices we tested.',
  },
}

function Selected({ id, kind }: { id: string; kind: Kind }) {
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
      {data.evidence.filter((e) => e.kind === kind).map((e) => <MediaReport key={e.id} evidence={e} model={model.data} />)}
      {kind === 'image' && model.data && <Limitations model={model.data} />}
    </div>
  )
}

export default function MediaAnalysis({ kind }: { kind: Kind }) {
  const [params, setParams] = useSearchParams()
  const { data, error } = useApi<Investigation[]>('/investigations')
  const items = data?.filter((i) => hasKind(i, kind))
  const selected = params.get('id') ?? items?.[0]?.id
  const page = pages[kind]
  return (
    <>
      <PageHeader title={page.title} action={<Link to="/new" className={primaryButton}>{page.action}</Link>}>{page.text}</PageHeader>
      {page.extra && <div className="mb-6">{page.extra}</div>}
      {error ? <ErrorNote>{error}</ErrorNote> : !items ? <Loading /> : !selected ? (
        <p className="text-sm text-muted">{page.empty}</p>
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
                  {i.evidence.filter((e) => e.kind === kind).map((e) => e.filename).join(', ')} ({formatDate(i.created_at)})
                </option>
              ))}
            </select>
          </label>
          <Selected key={selected} id={selected} kind={kind} />
        </>
      )}
    </>
  )
}
