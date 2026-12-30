import { CircleHelp, Info, ShieldAlert } from 'lucide-react'
import type { AudioEvidence, AudioFindings, EvidenceDetail, ImageModel, VideoEvidence, VideoFindings, VideoFrame } from '../api'
import Credentials from './Credentials'
import ImageReport, { Facts } from './ImageReport'
import { ErrorNote, Panel, StoredFile } from './ui'

const verdicts = {
  likely_ai: { Icon: ShieldAlert, color: 'text-pending', label: 'Frames look AI-generated' },
  likely_synthetic: { Icon: ShieldAlert, color: 'text-pending', label: 'Voice may be synthetic' },
  inconclusive: { Icon: CircleHelp, color: 'text-muted', label: 'Inconclusive' },
  not_scored: { Icon: CircleHelp, color: 'text-muted', label: 'Not scored' },
  likely_not_ai: { Icon: Info, color: 'text-muted', label: 'No strong sign of AI generation' },
}
const frameLabel = { likely_ai: 'Likely AI', inconclusive: 'Inconclusive', likely_not_ai: 'No strong sign', not_scored: 'Not scored' }
const time = (s: number) => `${Math.floor(s / 60)}:${(s % 60).toFixed(1).padStart(4, '0')}`
const percent = (n: number) => `${Math.round(n * 100)}%`
const points = (n: number) => `${Math.round(n * 100)} of 100`

function Verdict({ verdict, reason }: { verdict: keyof typeof verdicts; reason: string }) {
  const { Icon, color, label } = verdicts[verdict]
  return (
    <>
      <p className="flex items-center gap-2 text-xl font-semibold"><Icon className={`size-6 ${color}`} aria-hidden /> {label}</p>
      <p className="mt-1 text-xs text-muted">An indicator, not proof.</p>
      <p className="mt-3 text-sm">{reason}</p>
    </>
  )
}

function Limits({ items }: { items: string[] }) {
  return (
    <Panel title="Limitations">
      <ul className="grid list-disc gap-1.5 pl-5 text-sm text-muted">{items.map((l) => <li key={l}>{l}</li>)}</ul>
    </Panel>
  )
}

const Waiting = () => <p role="status" className="text-sm text-muted">Waiting for analysis. This page updates by itself.</p>

function Sound({ found }: { found: AudioFindings }) {
  const { features: f, detector } = found
  return (
    <div className="grid items-start gap-4 lg:grid-cols-2">
      <Panel title="Synthetic voice check (prototype)">
        <Verdict verdict={detector.verdict} reason={detector.reason} />
        {detector.windows.length > 0 && (
          <ul className="mt-4 grid gap-2 text-xs text-muted">
            {detector.windows.map((w) => (
              <li key={w.start} className="grid grid-cols-[4rem_1fr_3rem] items-center gap-3">
                <span>{time(w.start)}</span>
                <meter min={0} max={1} value={w.score} aria-label={`Model score at ${time(w.start)}`} className="h-2 w-full" />
                <span className="text-right">{w.score.toFixed(2)}</span>
              </li>
            ))}
          </ul>
        )}
        <p className="mt-3 text-xs text-muted">
          Model score per section. It is not a probability.{found.card.flag_from !== undefined && ` A median of ${found.card.flag_from} or more is flagged.`}
        </p>
        <p className="mt-2 font-mono text-xs break-all text-muted">{found.card.model}@{found.card.revision.slice(0, 8)}</p>
      </Panel>
      <Panel title="Sound measurements">
        <svg viewBox="0 0 160 40" preserveAspectRatio="none" role="img" aria-label="Loudness over time" className="mb-4 h-20 w-full">
          {f.waveform.map((p, i) => <rect key={i} x={i} y={20 - p * 20} width={0.7} height={Math.max(p * 40, 0.4)} fill="var(--color-mark)" />)}
        </svg>
        <Facts
          rows={[
            ['Length', time(f.duration_seconds)],
            ['Sample rate', `${f.sample_rate.toLocaleString()} Hz`],
            ['Silent part', percent(f.silent_share)],
            ['Clipped samples', `${(f.clipped_share * 100).toFixed(2)}%`],
            ['Average level', f.level_rms],
            ['Spectral centroid', f.spectral_centroid_hz === null ? 'none' : `${f.spectral_centroid_hz} Hz`],
            ['85% of energy below', f.rolloff_85_hz === null ? 'none' : `${f.rolloff_85_hz} Hz`],
          ]}
        />
        <p className="text-xs text-muted">These describe the sound. They are not used in the synthetic voice check.</p>
      </Panel>
    </div>
  )
}

function Frame({ frame, evidenceId, size }: { frame: VideoFrame; evidenceId: string; size: [number, number] }) {
  const flagged = frame.verdict === 'likely_ai'
  return (
    <li className={`overflow-hidden rounded-md border ${flagged ? 'border-pending' : 'border-line'}`}>
      <div className="relative">
        <img src={`/api/evidence/${evidenceId}/frames/${frame.index}`} alt={`Frame at ${time(frame.seconds)}`} loading="lazy" className="block w-full" />
        {frame.faces.map(({ box: [x, y, w, h] }, i) => (
          <span
            key={i}
            className="absolute border border-accent"
            style={{ left: percent(x / size[0]), top: percent(y / size[1]), width: percent(w / size[0]), height: percent(h / size[1]) }}
          />
        ))}
      </div>
      <p className="p-2 text-xs">
        <span className={flagged ? 'font-semibold text-pending' : 'font-medium'}>{frameLabel[frame.verdict]}</span>
        {frame.probability !== null && `, score ${points(frame.probability)}`}
        <span className="block text-muted">{time(frame.seconds)}, {frame.faces.length} {frame.faces.length === 1 ? 'face' : 'faces'}</span>
      </p>
    </li>
  )
}

const checkStatus = { experimental: 'Experimental', unavailable: 'Not available', failed: 'Failed' }

function Temporal({ found }: { found: NonNullable<VideoFindings['temporal']> }) {
  return (
    <Panel title="Changes over time (experimental)">
      <ul className="grid gap-3 text-sm">
        {found.checks.map((c) => (
          <li key={c.key}>
            <p className="font-medium">{c.name} <span className="font-normal text-muted">({checkStatus[c.status]})</span></p>
            <p className="text-muted">{c.result}{c.times.length > 0 && ` At ${c.times.map(time).join(', ')}.`}</p>
          </li>
        ))}
      </ul>
      <p className="mt-4 text-xs text-muted">
        {found.whole_video ? 'The whole video was' : `Only the first ${time(found.seconds_examined)} was`} examined ({found.frames_examined.toLocaleString()} frames).
        These checks were never tested on labelled videos. They are not signs of a deepfake and are not used in any result.
      </p>
    </Panel>
  )
}

function VideoReport({ evidence }: { evidence: VideoEvidence }) {
  const { findings: found, error } = evidence.analysis ?? {}
  return (
    <section aria-label={`Analysis of ${evidence.filename}`} className="grid gap-4">
      <Panel title={evidence.filename}><StoredFile evidence={evidence} /></Panel>
      <Panel title="Frame check (prototype)">
        {error ? <ErrorNote>{error}</ErrorNote> : !found ? <Waiting /> : (
          <>
            <Verdict verdict={found.summary.verdict} reason={found.summary.reason} />
            <p className="mt-2 text-sm text-muted">
              {time(found.duration_seconds)} long, {found.frames.length} frames examined.
              {found.summary.median_probability !== null && ` Median frame score ${points(found.summary.median_probability)}, highest ${points(found.summary.highest_probability!)}.`}
            </p>
            <ul className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
              {found.frames.map((f) => <Frame key={f.index} frame={f} evidenceId={evidence.id} size={found.frame_size} />)}
            </ul>
            <p className="mt-4 text-xs text-muted">A frame is flagged from 80 of 100, and the video when at least half of its scored frames are. Scores are not probabilities.</p>
            <p className="mt-2 font-mono text-xs break-all text-muted">Frames: {found.card.detector}. Faces: {found.card.faces}.</p>
          </>
        )}
      </Panel>
      {found?.temporal && <Temporal found={found.temporal} />}
      {found && (found.audio_track ? <Sound found={found.audio_track} /> : <p className="text-sm text-muted">{found.audio_error ?? 'This video has no sound.'}</p>)}
      {found && <Credentials found={found.credentials} />}
      {found && <Limits items={[...found.card.limitations, ...(found.audio_track?.card.limitations ?? [])]} />}
    </section>
  )
}

function AudioReport({ evidence }: { evidence: AudioEvidence }) {
  const { findings: found, error } = evidence.analysis ?? {}
  return (
    <section aria-label={`Analysis of ${evidence.filename}`} className="grid gap-4">
      <Panel title={evidence.filename}><StoredFile evidence={evidence} /></Panel>
      {error ? <ErrorNote>{error}</ErrorNote> : !found ? <Waiting /> : <><Sound found={found} /><Credentials found={found.credentials} /><Limits items={found.card.limitations} /></>}
    </section>
  )
}

export default function MediaReport({ evidence, model }: { evidence: EvidenceDetail; model?: ImageModel }) {
  if (evidence.kind === 'image') return <ImageReport evidence={evidence} model={model} />
  return evidence.kind === 'video' ? <VideoReport evidence={evidence} /> : <AudioReport evidence={evidence} />
}
