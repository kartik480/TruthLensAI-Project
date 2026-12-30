import { FilePlus } from 'lucide-react'
import { Link } from 'react-router'
import { Bar, BarChart, LabelList, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { isActive, isRunning, useApi, type ImageModel, type Investigation, type RunSummary, type Stats } from '../api'
import { ErrorNote, InvestigationList, Loading, PageHeader, Panel, primaryButton } from '../components/ui'

const anyRunning = (items: Investigation[]) => items.some(isRunning)
const anyActive = (runs: RunSummary[]) => runs.some(isActive)
const busy = (s: Stats) => s.processing > 0
const percent = (x: number) => `${(x * 100).toFixed(1)}%`

function ModelPerformance({ model }: { model: ImageModel }) {
  return (
    <div className="grid gap-4 text-sm">
      {Object.values(model.evaluation.splits).map((s) => (
        <div key={s.name}>
          <h3 className="font-medium">{s.name}</h3>
          <dl className="mt-1 grid grid-cols-[1fr_auto] gap-x-4 gap-y-1 text-muted">
            <dt>AI images flagged</dt><dd className="text-ink">{percent(s.flagged_ai_correct)}</dd>
            <dt>Real images wrongly flagged</dt><dd className="text-ink">{percent(s.real_flagged_ai)}</dd>
            <dt>Left inconclusive</dt><dd className="text-ink">{percent(s.inconclusive)}</dd>
          </dl>
        </div>
      ))}
      <p className="text-xs text-muted">Image detector, measured on this computer with {model.evaluation.dataset}.</p>
    </div>
  )
}

function Tile({ label, value, note }: { label: string; value: string | number; note?: string }) {
  return (
    <div className="rounded-lg border border-line bg-surface p-5">
      <dt className="text-sm text-muted">{label}</dt>
      <dd className="mt-2 text-3xl font-semibold">{value}</dd>
      {note && <dd className="mt-1 text-xs text-muted">{note}</dd>}
    </div>
  )
}

function MediaChart({ counts }: { counts: Stats['evidence_by_kind'] }) {
  const rows = [
    { kind: 'Images', files: counts.image },
    { kind: 'Videos', files: counts.video },
    { kind: 'Audio', files: counts.audio },
  ]
  if (!rows.some((r) => r.files)) return <p className="text-sm text-muted">No files uploaded yet.</p>
  return (
    <div role="img" aria-label={rows.map((r) => `${r.kind}: ${r.files}`).join(', ')}>
      <ResponsiveContainer width="100%" height={150}>
        <BarChart data={rows} layout="vertical" margin={{ right: 32 }} accessibilityLayer={false}>
          <XAxis type="number" hide allowDecimals={false} />
          <YAxis type="category" dataKey="kind" width={60} axisLine={false} tickLine={false} tick={{ fill: 'var(--color-muted)', fontSize: 13 }} />
          <Tooltip
            cursor={{ fill: 'var(--color-raised)' }}
            contentStyle={{ background: 'var(--color-raised)', border: '1px solid var(--color-line)', borderRadius: 6 }}
            itemStyle={{ color: 'var(--color-ink)' }}
          />
          <Bar dataKey="files" name="Files" fill="var(--color-mark)" barSize={16} isAnimationActive={false} radius={[0, 4, 4, 0]}>
            <LabelList dataKey="files" position="right" fill="var(--color-ink)" fontSize={13} />
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}

export default function Dashboard() {
  const stats = useApi<Stats>('/stats', busy)
  const recent = useApi<Investigation[]>('/investigations', anyRunning)
  const model = useApi<ImageModel>('/models/image')
  const runs = useApi<RunSummary[]>('/runs', anyActive)
  const error = stats.error ?? recent.error

  return (
    <>
      <PageHeader
        title="Dashboard"
        action={<Link to="/new" className={primaryButton}><FilePlus className="size-4" aria-hidden /> New investigation</Link>}
      />
      {error ? <ErrorNote>{error}</ErrorNote> : !stats.data || !recent.data ? <Loading /> : (
        <div className="grid gap-4">
          <dl className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Tile label="Total investigations" value={stats.data.total} />
            <Tile label="Pending" value={stats.data.pending + stats.data.processing} note={stats.data.processing ? `${stats.data.processing} processing now` : undefined} />
            <Tile label="Completed" value={stats.data.completed} note={[stats.data.partial && `${stats.data.partial} partial`, stats.data.failed && `${stats.data.failed} failed`, stats.data.cancelled && `${stats.data.cancelled} cancelled`].filter(Boolean).join(', ')} />
            <Tile label="Images flagged as likely AI" value={stats.data.images_flagged} note="An indicator, not proof" />
          </dl>
          <div className="grid items-start gap-4 lg:grid-cols-3">
            <Panel title="Recent investigations" className="lg:col-span-2">
              {recent.data.length ? <InvestigationList items={recent.data.slice(0, 6)} runs={runs.data} /> : (
                <p className="text-sm text-muted">No investigations yet. Create one to see it here.</p>
              )}
              {recent.data.length > 0 && <Link to="/history" className="mt-3 inline-block px-2 text-sm text-accent hover:underline">Search all investigations</Link>}
            </Panel>
            <div className="grid gap-4">
              <Panel title="Files by media type"><MediaChart counts={stats.data.evidence_by_kind} /></Panel>
              <Panel title="Model performance">
                {model.data ? <ModelPerformance model={model.data} /> : <p className="text-sm text-muted">{model.error ?? 'Loading…'}</p>}
              </Panel>
            </div>
          </div>
        </div>
      )}
    </>
  )
}
