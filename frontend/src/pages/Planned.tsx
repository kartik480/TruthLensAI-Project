import { PageHeader } from '../components/ui'

export default function Planned({ title, what }: { title: string; what: string }) {
  return (
    <>
      <PageHeader title={title} />
      <div className="rounded-lg border border-dashed border-line p-8">
        <p className="font-medium">Not built yet.</p>
        <p className="mt-1 text-sm text-muted">This page will show: {what}.</p>
      </div>
    </>
  )
}
