import { isRunning, useApi, type Investigation } from '../api'
import { ErrorNote, InvestigationList, Loading, PageHeader } from '../components/ui'

const anyRunning = (items: Investigation[]) => items.some(isRunning)

export default function History() {
  const { data, error } = useApi<Investigation[]>('/investigations', anyRunning)
  return (
    <>
      <PageHeader title="History">The 200 most recent investigations, newest first.</PageHeader>
      {error ? <ErrorNote>{error}</ErrorNote> : !data ? <Loading /> : data.length ? (
        <div className="rounded-lg border border-line bg-surface p-3"><InvestigationList items={data} /></div>
      ) : (
        <p className="text-sm text-muted">No investigations yet.</p>
      )}
    </>
  )
}
