import { Upload, X } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router'
import { createInvestigation, errorMessage, startRun, formatSize, useApi, type Health, type Kind } from '../api'
import { ErrorNote, PageHeader, primaryButton } from '../components/ui'

const accept = '.jpg,.jpeg,.png,.webp,.mp4,.mov,.avi,.webm,.mkv,.wav,.mp3,.m4a,.flac,.ogg'

export default function NewInvestigation() {
  const navigate = useNavigate()
  const { data: limits } = useApi<Health>('/health')
  const [claim, setClaim] = useState('')
  const [files, setFiles] = useState<File[]>([])
  const [progress, setProgress] = useState<number>()
  const [error, setError] = useState<string>()
  const busy = progress !== undefined

  function addFiles(added: FileList | null) {
    if (!added || busy) return
    const next = [...files, ...added]
    // The server enforces these too; checking here avoids a long upload that ends in rejection.
    const oversized = limits && next.find((f) => f.size > (limits.max_file_mb[f.type.split('/')[0] as Kind] ?? Infinity) * 1024 * 1024)
    if (limits && next.length > limits.max_files) return setError(`At most ${limits.max_files} files per investigation.`)
    if (oversized) return setError(`${oversized.name} is too large (${formatSize(oversized.size)}).`)
    setError(undefined)
    setFiles(next)
  }

  async function submit(event: FormEvent) {
    event.preventDefault()
    setError(undefined)
    setProgress(0)
    try {
      const created = await createInvestigation(claim, files, setProgress)
      // The investigation exists either way; its page offers the start button if this fails.
      await startRun(created.id).catch(() => undefined)
      navigate(`/investigations/${created.id}`)
    } catch (e) {
      setError(errorMessage(e))
      setProgress(undefined)
    }
  }

  return (
    <>
      <PageHeader title="New investigation">
        Add media, a claim, or both. Files are analyzed on this computer. Researching a claim sends its text, never your files, to the configured search services.
      </PageHeader>
      <form onSubmit={submit} className="grid max-w-3xl gap-6">
        <div>
          <label
            onDragOver={(e) => e.preventDefault()}
            onDrop={(e) => {
              e.preventDefault()
              addFiles(e.dataTransfer.files)
            }}
            className="flex cursor-pointer flex-col items-center gap-2 rounded-lg border border-dashed border-line bg-surface p-10 text-center transition-colors focus-within:border-accent hover:border-accent"
          >
            <Upload className="size-6 text-accent" aria-hidden />
            <span className="text-sm font-medium">Drop files here or browse</span>
            <span className="text-xs text-muted">
              Images, video or audio
              {limits && `. Up to ${limits.max_file_mb.image} MB per image, ${limits.max_file_mb.audio} MB per audio file, ${limits.max_file_mb.video} MB per video`}
            </span>
            <input
              type="file"
              multiple
              accept={accept}
              disabled={busy}
              className="sr-only"
              onChange={(e) => {
                addFiles(e.target.files)
                e.target.value = ''
              }}
            />
          </label>
          {files.length > 0 && (
            <ul className="mt-3 grid gap-2">
              {files.map((f, index) => (
                <li key={index} className="flex items-center justify-between gap-3 rounded-md bg-surface py-1 pr-1 pl-3 text-sm">
                  <span className="min-w-0 truncate">{f.name}</span>
                  <span className="ml-auto shrink-0 text-xs text-muted">{formatSize(f.size)}</span>
                  <button
                    type="button"
                    disabled={busy}
                    aria-label={`Remove ${f.name}`}
                    className="rounded p-2 text-muted hover:bg-raised hover:text-ink"
                    onClick={() => setFiles(files.filter((_, i) => i !== index))}
                  >
                    <X className="size-4" aria-hidden />
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
        <label className="grid gap-2 text-sm font-medium">
          Claim or article text
          <textarea
            value={claim}
            onChange={(e) => setClaim(e.target.value)}
            maxLength={limits?.max_claim_chars}
            disabled={busy}
            rows={5}
            placeholder="Paste the statement you want to check"
            className="rounded-md border border-line bg-surface p-3 font-normal placeholder:text-muted"
          />
        </label>
        {error && <ErrorNote>{error}</ErrorNote>}
        {busy && (
          <label className="grid gap-2 text-sm text-muted">
            {progress < 100 ? `Uploading, ${progress}%` : 'Saving and fingerprinting files'}
            <progress value={progress} max={100} className="h-2 w-full accent-accent" />
          </label>
        )}
        <button className={`${primaryButton} justify-self-start`} disabled={busy || (!files.length && !claim.trim())}>
          Start investigation
        </button>
      </form>
    </>
  )
}
