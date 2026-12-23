import {
  AudioLines, FilePlus, FileText, FlaskConical, History, Image, LayoutDashboard, Menu, MessageSquare,
  ScanSearch, Settings, Share2, Video,
} from 'lucide-react'
import { useState } from 'react'
import { NavLink, Outlet } from 'react-router'
import { useApi, type Health } from '../api'

const nav = [
  ['/', 'Dashboard', LayoutDashboard],
  ['/new', 'New investigation', FilePlus],
  ['/image', 'Image analysis', Image],
  ['/video', 'Video analysis', Video],
  ['/audio', 'Audio analysis', AudioLines],
  ['/claims', 'Claim verification', MessageSquare],
  ['/graph', 'Evidence graph', Share2],
  ['/history', 'History', History],
  ['/reports', 'Reports', FileText],
  ['/research', 'Research lab', FlaskConical],
  ['/settings', 'Settings', Settings],
] as const

export default function Layout() {
  const [open, setOpen] = useState(false)
  const { data, error } = useApi<Health>('/health')
  return (
    <div className="min-h-screen md:grid md:grid-cols-[15rem_minmax(0,1fr)]">
      <aside className="border-b border-line bg-surface md:sticky md:top-0 md:flex md:h-screen md:flex-col md:border-r md:border-b-0">
        <div className="flex items-center justify-between p-4">
          <span className="flex items-center gap-2 font-semibold">
            <ScanSearch className="size-5 text-accent" aria-hidden /> TruthLens AI
          </span>
          <button
            className="rounded p-2 hover:bg-raised md:hidden"
            aria-label="Menu"
            aria-expanded={open}
            onClick={() => setOpen(!open)}
          >
            <Menu className="size-5" aria-hidden />
          </button>
        </div>
        <nav aria-label="Main" className={`${open ? 'block' : 'hidden'} flex-1 overflow-y-auto px-2 pb-3 md:block`}>
          {nav.map(([to, label, Icon]) => (
            <NavLink
              key={to}
              to={to}
              onClick={() => setOpen(false)}
              className={({ isActive }) =>
                `mb-0.5 flex items-center gap-3 rounded-md px-3 py-2 text-sm transition-colors ${
                  isActive ? 'bg-raised text-ink' : 'text-muted hover:bg-raised hover:text-ink'
                }`
              }
            >
              <Icon className="size-4" aria-hidden /> {label}
            </NavLink>
          ))}
        </nav>
        <p role="status" className="hidden items-center gap-2 border-t border-line p-4 text-xs text-muted md:flex">
          <span className={`size-2 rounded-full ${data ? 'bg-ok' : error ? 'bg-red-400' : 'bg-pending'}`} aria-hidden />
          {data ? 'API connected' : error ? 'API offline' : 'Connecting to API'}
        </p>
      </aside>
      <main className="mx-auto w-full max-w-6xl p-4 md:p-8">
        <Outlet />
      </main>
    </div>
  )
}
