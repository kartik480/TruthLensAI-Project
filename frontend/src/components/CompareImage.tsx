import { useState, type FormEvent } from 'react'
import { compareImage, errorMessage, type ImageClaimResult } from '../api'
import { ErrorNote, Panel, primaryButton } from './ui'

const labels = {
  related: 'Related: the picture and the claim share a topic',
  unrelated: 'Unrelated: the picture does not appear to show this',
  unclear: 'Unclear',
}

export default function CompareImage() {
  const [file, setFile] = useState<File>()
  const [claim, setClaim] = useState('')
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState<ImageClaimResult>()
  const [error, setError] = useState<string>()

  async function submit(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError(undefined)
    setResult(undefined)
    try {
      setResult(await compareImage(file!, claim))
    } catch (e) {
      setError(errorMessage(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Panel title="Compare a picture with a claim">
      <form onSubmit={submit} className="grid gap-4 sm:grid-cols-2">
        <label className="grid content-start gap-2 text-sm">
          Picture
          <input type="file" accept=".jpg,.jpeg,.png,.webp" onChange={(e) => setFile(e.target.files?.[0])} className="min-w-0 rounded-md border border-line p-2 text-sm" />
        </label>
        <label className="grid content-start gap-2 text-sm">
          Claim
          <input value={claim} maxLength={1000} onChange={(e) => setClaim(e.target.value)} placeholder="A red fox in the snow" className="rounded-md border border-line bg-base p-2 placeholder:text-muted" />
        </label>
        <button className={`${primaryButton} justify-self-start`} disabled={busy || !file || !claim.trim()}>{busy ? 'Comparing…' : 'Compare'}</button>
      </form>
      <div aria-live="polite" className="mt-4 text-sm empty:mt-0">
        {error && <ErrorNote>{error}</ErrorNote>}
        {result && (
          <div className="grid gap-1">
            <p className="text-lg font-semibold">{labels[result.relation]}</p>
            <p className="text-muted">Similarity {result.similarity.toFixed(3)}, not a probability.</p>
            <p className="text-muted">Date: {result.date.reason}</p>
            <p className="text-muted">Place: {result.place.reason}</p>
            <ul className="mt-2 grid list-disc gap-1 pl-5 text-xs text-muted">{result.limitations.map((l) => <li key={l}>{l}</li>)}</ul>
          </div>
        )}
      </div>
    </Panel>
  )
}
