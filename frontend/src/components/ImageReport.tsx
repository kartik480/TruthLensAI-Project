import { CircleHelp, Info, ShieldAlert, ShieldCheck, TriangleAlert } from 'lucide-react'
import { formatDate, type ImageEvidence, type ImageFindings, type ImageModel, type Note, type RegionMap } from '../api'
import { ErrorNote, Panel } from './ui'

const verdicts = {
  likely_ai: { Icon: ShieldAlert, color: 'text-pending', label: 'Likely AI-generated' },
  inconclusive: { Icon: CircleHelp, color: 'text-muted', label: 'Inconclusive' },
  likely_not_ai: { Icon: ShieldCheck, color: 'text-ok', label: 'No strong sign of AI generation' },
}

function Notes({ notes }: { notes: Note[] }) {
  return (
    <ul className="grid gap-2">
      {notes.map((n) => {
        const Icon = n.level === 'notable' ? TriangleAlert : Info
        return (
          <li key={n.text} className="flex items-start gap-2 text-sm">
            <Icon
              className={`mt-0.5 size-4 shrink-0 ${n.level === 'notable' ? 'text-pending' : 'text-muted'}`}
              aria-label={n.level === 'notable' ? 'Worth checking' : 'Information'}
            />
            <span className="min-w-0 break-words">{n.text}</span>
          </li>
        )
      })}
    </ul>
  )
}

export function Facts({ rows }: { rows: [string, string | number][] }) {
  return (
    <dl className="mb-4 grid grid-cols-[auto_minmax(0,1fr)] gap-x-6 gap-y-1.5 text-sm">
      {rows.map(([k, v]) => (
        <div key={k} className="contents">
          <dt className="text-muted">{k}</dt>
          <dd className="break-words">{v}</dd>
        </div>
      ))}
    </dl>
  )
}

/** Cells further from the image norm are more opaque; 6 is the outlier cutoff used by the backend. */
function Heatmap({ title, map, src }: { title: string; map: RegionMap; src: string }) {
  return (
    <figure className="min-w-0">
      <div className="relative w-fit overflow-hidden rounded-md">
        <img src={src} alt="" className="max-h-56 max-w-full opacity-60 grayscale" />
        <div
          role="img"
          aria-label={`${title}: ${map.outliers} of 256 regions unusual`}
          className="absolute inset-0 grid grid-cols-[repeat(16,1fr)] grid-rows-[repeat(16,1fr)]"
        >
          {map.cells.flat().map((z, i) => (
            <span
              key={i}
              title={`Deviation ${z}`}
              className="bg-mark"
              style={{ opacity: Math.min(z / 6, 1) * 0.6, outline: z > 6 ? '1px solid white' : undefined }}
            />
          ))}
        </div>
      </div>
      <figcaption className="mt-2 text-xs text-muted">{title}: {map.outliers} of 256 regions unusual</figcaption>
    </figure>
  )
}

function Prediction({ detector, model }: { detector: ImageFindings['detector']; model?: ImageModel }) {
  if (detector.verdict === 'not_scored') {
    return <p className="text-sm">No score. The image is blank or smaller than 128 pixels, and the model is not reliable on such images.</p>
  }
  const { Icon, color, label } = verdicts[detector.verdict]
  const percent = Math.round(detector.probability * 100)
  return (
    <>
      <p className="flex items-center gap-2 text-xl font-semibold">
        <Icon className={`size-6 ${color}`} aria-hidden /> {label}
      </p>
      <p className="mt-3 text-sm">
        Calibrated AI score: <strong>{percent <= 1 ? 'under 2' : percent >= 99 ? 'over 98' : percent}%</strong>
      </p>
      <meter min={0} max={1} value={detector.probability} aria-label="Calibrated AI score" className="mt-2 h-3 w-full" />
      {model && (
        <p className="mt-2 text-xs text-muted">
          {Math.round(model.high * 100)}% or more reads as likely AI, {Math.round(model.low * 100)}% or less as no strong sign, and anything between as inconclusive.
          The score assumes AI and real images are equally common.
          In testing on images found on Reddit, {Math.round(model.evaluation.splits['reddit-test:original'].real_flagged_ai * 100)}% of real ones were
          wrongly called likely AI and {Math.round(model.evaluation.splits['reddit-test:original'].ai_cleared * 100)}% of AI ones showed no strong sign.
        </p>
      )}
      <p className="mt-4 font-mono text-xs break-all text-muted">
        {detector.model}@{detector.revision.slice(0, 8)}, {detector.device}, {detector.seconds}s
      </p>
    </>
  )
}

export function Limitations({ model }: { model: ImageModel }) {
  return (
    <Panel title="Limitations of the AI generation check">
      <ul className="grid list-disc gap-1.5 pl-5 text-sm text-muted">
        {model.limitations.map((l) => <li key={l}>{l}</li>)}
      </ul>
    </Panel>
  )
}

export default function ImageReport({ evidence, model }: { evidence: ImageEvidence; model?: ImageModel }) {
  const src = `/api/evidence/${evidence.id}/image`
  const { findings, error } = evidence.analysis ?? {}
  return (
    <section aria-label={`Analysis of ${evidence.filename}`} className="grid gap-4">
      <div className="grid items-start gap-4 lg:grid-cols-2">
        <Panel title={evidence.filename}>
          <img src={src} alt={`Uploaded file ${evidence.filename}`} className="mx-auto max-h-96 max-w-full rounded-md" />
          {evidence.analysis && <p className="mt-3 text-xs text-muted">Analyzed {formatDate(evidence.analysis.created_at)}</p>}
        </Panel>
        <Panel title="AI generation check">
          {error ? <ErrorNote>{error}</ErrorNote> : findings ? <Prediction detector={findings.detector} model={model} /> : (
            <p role="status" className="text-sm text-muted">Waiting for analysis. This page updates by itself.</p>
          )}
        </Panel>
      </div>
      {findings && (
        <>
          <div className="grid items-start gap-4 lg:grid-cols-2">
            <Panel title="Metadata">
              <Facts rows={[...Object.entries(findings.metadata.exif), ...Object.entries(findings.metadata.embedded_text)]} />
              <Notes notes={findings.metadata.notes} />
            </Panel>
            <Panel title="File integrity">
              <Facts
                rows={[
                  ['Dimensions', `${findings.integrity.width} × ${findings.integrity.height}`],
                  ['Format', findings.integrity.format.toUpperCase()],
                  ['Color mode', findings.integrity.mode],
                  ...(findings.integrity.jpeg_quality
                    ? [['JPEG quality', `about ${findings.integrity.jpeg_quality}`] as [string, string]]
                    : []),
                ]}
              />
              <Notes notes={findings.integrity.notes} />
            </Panel>
          </div>
          <Panel title="Forensic indicators">
            {findings.forensics.available && (
              <>
                <div className="mb-4 flex flex-wrap gap-6">
                  <Heatmap title="Noise level" map={findings.forensics.noise} src={src} />
                  <Heatmap title="Compression error" map={findings.forensics.compression} src={src} />
                </div>
                <Facts
                  rows={[
                    ['JPEG block edge strength', `${findings.forensics.block_grid_strength} (about 1 means none)`],
                    ['Strongest frequency peak', `${findings.forensics.spectral_peak} (experimental, not used in the result)`],
                  ]}
                />
              </>
            )}
            <Notes notes={findings.forensics.notes} />
            <p className="mt-4 text-xs text-muted">These patterns show where to look. None of them proves manipulation, and they do not affect the AI generation check.</p>
          </Panel>
        </>
      )}
    </section>
  )
}
