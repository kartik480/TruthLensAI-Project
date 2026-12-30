import { AlertTriangle, CheckCircle2, Clock, Info, LoaderCircle, MinusCircle, XCircle } from 'lucide-react'
import { useState, type ReactNode } from 'react'
import { Link } from 'react-router'
import { formatDate, latest, type Evidence, type Investigation, type RunSummary } from '../api'

export const primaryButton =
  'inline-flex items-center justify-center gap-2 rounded-md bg-accent px-4 py-2 text-sm font-semibold text-[#06121f] transition-colors hover:bg-sky-300 disabled:cursor-not-allowed disabled:opacity-50'

export function PageHeader({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <header className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 className="text-2xl font-semibold">{title}</h1>
        {children && <div className="mt-1 max-w-2xl text-sm text-muted">{children}</div>}
      </div>
      {action}
    </header>
  )
}

export function Panel({ title, children, className = '' }: { title: string; children: ReactNode; className?: string }) {
  return (
    <section className={`min-w-0 rounded-lg border border-line bg-surface p-5 ${className}`}>
      <h2 className="mb-4 text-sm font-semibold">{title}</h2>
      {children}
    </section>
  )
}

export function ErrorNote({ children }: { children: ReactNode }) {
  return (
    <p role="alert" className="flex items-start gap-2 rounded-md border border-red-400/40 bg-red-950/40 p-3 text-sm text-danger">
      <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden />
      <span className="min-w-0 break-words">{children}</span>
    </p>
  )
}

export const Loading = () => <p role="status" className="text-sm text-muted">Loading…</p>

export function StatusLabel({ status }: { status: Investigation['status'] }) {
  const [Icon, color, label] = {
    pending: [Clock, 'text-pending', 'Pending'] as const,
    processing: [LoaderCircle, 'text-accent animate-spin', 'Processing'] as const,
    completed: [CheckCircle2, 'text-ok', 'Completed'] as const,
    partial: [AlertTriangle, 'text-pending', 'Partial'] as const,
    failed: [XCircle, 'text-danger', 'Failed'] as const,
    cancelled: [MinusCircle, 'text-muted', 'Cancelled'] as const,
  }[status]
  return (
    <span className="inline-flex items-center gap-1.5 text-sm whitespace-nowrap">
      <Icon className={`size-4 ${color}`} aria-hidden />
      {label}
    </span>
  )
}

/** One look for each relation, used in every view. Icon and words repeat the color. */
export const relations = {
  supports: { Icon: CheckCircle2, color: 'text-ok', border: 'border-l-ok', line: 'var(--color-ok)', dash: undefined, label: 'Supports' },
  contradicts: { Icon: XCircle, color: 'text-danger', border: 'border-l-danger', line: 'var(--color-danger)', dash: '8 4', label: 'Contradicts' },
  context: { Icon: Info, color: 'text-muted', border: 'border-l-muted', line: 'var(--color-muted)', dash: '2 4', label: 'Background' },
  unrelated: { Icon: MinusCircle, color: 'text-muted', border: 'border-l-line', line: 'var(--color-line)', dash: '1 5', label: 'Unrelated' },
} as const

export const count = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`

/** The uploaded file itself. The analysis below it stays readable when the file is gone or cannot be played. */
export function StoredFile({ evidence }: { evidence: Evidence }) {
  const [broken, setBroken] = useState(false)
  const src = `/api/evidence/${evidence.id}/${evidence.kind === 'image' ? 'image' : 'media'}`
  const failed = () => setBroken(true)
  if (broken) return (
    <p role="status" className="rounded-md bg-raised p-4 text-sm text-muted">
      {evidence.kind === 'image' ? 'The stored picture could not be loaded.' : `This ${evidence.kind} could not be played. The file may be missing, or this browser cannot play ${evidence.format.toUpperCase()} files.`}
    </p>
  )
  if (evidence.kind === 'image') return <img src={src} alt={`Uploaded file ${evidence.filename}`} onError={failed} className="mx-auto max-h-96 max-w-full rounded-md" />
  return evidence.kind === 'video'
    ? <video controls preload="metadata" src={src} onError={failed} aria-label={`Uploaded file ${evidence.filename}`} className="mx-auto max-h-96 max-w-full rounded-md" />
    : <audio controls preload="metadata" src={src} onError={failed} aria-label={`Uploaded file ${evidence.filename}`} className="w-full" />
}

export function InvestigationList({ items, runs }: { items: Investigation[]; runs?: RunSummary[] }) {
  return (
    <ul className="divide-y divide-line">
      {items.map((i) => {
        const run = runs?.find((r) => r.investigation_id === i.id) // newest first
        return (
          <li key={i.id}>
            <Link to={`/investigations/${i.id}`} className="flex items-start justify-between gap-4 rounded-sm px-2 py-3 transition-colors hover:bg-raised">
              <span className="min-w-0">
                <span className="block truncate text-sm font-medium">{i.claim ?? i.evidence.map((e) => e.filename).join(', ')}</span>
                {run?.assessment && <span className="mt-0.5 block text-sm">{run.assessment}</span>}
                <span className="mt-0.5 block text-xs text-muted">
                  Opened {formatDate(i.created_at)}
                  {run && `, last activity ${formatDate(latest([run.created_at, run.finished_at]))}`}
                </span>
                <span className="mt-0.5 block text-xs text-muted">
                  {count(i.evidence.length, 'file')}
                  {run?.claims != null && `, ${count(run.claims, 'claim')}, ${count(run.passages!, 'passage')}, ${count(run.sources!, 'source')}`}
                  {runs && !run && ', no run found'}
                </span>
                {!!run?.unfinished.length && <span className="mt-1 flex items-start gap-1.5 text-xs text-pending"><AlertTriangle className="mt-0.5 size-3 shrink-0" aria-hidden /> Not finished: {run.unfinished.join(', ')}</span>}
              </span>
              <StatusLabel status={i.status} />
            </Link>
          </li>
        )
      })}
    </ul>
  )
}
