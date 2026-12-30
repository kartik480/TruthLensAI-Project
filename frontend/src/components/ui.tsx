import { AlertTriangle, CheckCircle2, Clock, LoaderCircle, MinusCircle, XCircle } from 'lucide-react'
import type { ReactNode } from 'react'
import { Link } from 'react-router'
import { formatDate, type Investigation } from '../api'

export const primaryButton =
  'inline-flex items-center justify-center gap-2 rounded-md bg-accent px-4 py-2 text-sm font-semibold text-[#06121f] transition-colors hover:bg-sky-300 disabled:cursor-not-allowed disabled:opacity-50'

export function PageHeader({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <header className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 className="text-2xl font-semibold">{title}</h1>
        {children && <p className="mt-1 max-w-2xl text-sm text-muted">{children}</p>}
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

export function InvestigationList({ items }: { items: Investigation[] }) {
  return (
    <ul className="divide-y divide-line">
      {items.map((i) => (
        <li key={i.id}>
          <Link
            to={`/investigations/${i.id}`}
            className="flex items-center justify-between gap-4 rounded-sm px-2 py-3 transition-colors hover:bg-raised"
          >
            <span className="min-w-0">
              <span className="block truncate text-sm">
                {i.claim ?? i.evidence.map((e) => e.filename).join(', ')}
              </span>
              <span className="mt-0.5 block text-xs text-muted">
                {formatDate(i.created_at)}, {i.evidence.length} {i.evidence.length === 1 ? 'file' : 'files'}
              </span>
            </span>
            <StatusLabel status={i.status} />
          </Link>
        </li>
      ))}
    </ul>
  )
}
