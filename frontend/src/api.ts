import axios from 'axios'
import { useEffect, useState } from 'react'

export type Kind = 'image' | 'video' | 'audio'

export interface Evidence {
  id: string
  kind: Kind
  format: string
  filename: string
  size: number
  sha256: string
}

export interface Investigation {
  id: string
  claim: string | null
  status: 'pending' | 'processing' | 'completed' | 'partial' | 'failed' | 'cancelled'
  created_at: string
  evidence: Evidence[]
}

export interface Note {
  level: 'info' | 'notable'
  text: string
}

export interface RegionMap {
  cells: number[][]
  outliers: number
}

/** Missing in analyses saved before M15. */
export interface Credentials {
  status: 'valid' | 'invalid' | 'missing' | 'unsupported' | 'unverifiable'
  reason: string
  library: string
  signer?: string | null
  signed_at?: string | null
  tool?: string | null
  actions?: string[]
  declares_ai?: boolean
  problems?: string[]
}

export interface ImageFindings {
  credentials?: Credentials
  detector: { model: string; revision: string } & (
    | { verdict: 'not_scored'; probability: null }
    | {
        verdict: 'likely_ai' | 'inconclusive' | 'likely_not_ai'
        probability: number
        raw_logit: number
        device: string
        seconds: number
      }
  )
  metadata: { exif: Record<string, string>; embedded_text: Record<string, string>; notes: Note[] }
  integrity: {
    width: number
    height: number
    format: string
    mode: string
    jpeg_quality: number | null
    progressive: boolean
    notes: Note[]
  }
  forensics:
    | { available: false; notes: Note[] }
    | {
        available: true
        noise: RegionMap
        compression: RegionMap
        block_grid_strength: number
        spectral_peak: number
        notes: Note[]
      }
}

export interface AudioFindings {
  credentials?: Credentials
  detector: {
    verdict: 'likely_synthetic' | 'inconclusive' | 'not_scored'
    score: number | null
    reason: string
    windows: { start: number; score: number }[]
  }
  features: {
    duration_seconds: number
    sample_rate: number
    level_rms: number
    peak: number
    clipped_share: number
    silent_share: number
    spectral_centroid_hz: number | null
    rolloff_85_hz: number | null
    zero_crossing_rate: number
    waveform: number[]
  }
  card: { model: string; revision: string; flag_from?: number; limitations: string[] }
}

export interface VideoFrame {
  index: number
  seconds: number
  verdict: 'likely_ai' | 'inconclusive' | 'likely_not_ai' | 'not_scored'
  probability: number | null
  faces: { box: number[]; score: number }[]
}

export interface TemporalCheck {
  key: string
  name: string
  status: 'experimental' | 'unavailable' | 'failed'
  result: string
  times: number[]
}

export interface VideoFindings {
  credentials?: Credentials
  temporal?: { version: string; frames_examined: number; seconds_examined: number; whole_video: boolean; checks: TemporalCheck[] }
  duration_seconds: number
  frame_size: [number, number]
  summary: {
    verdict: VideoFrame['verdict']
    reason: string
    suspicious_frames: number[]
    frames_scored: number
    median_probability: number | null
    highest_probability: number | null
  }
  frames: VideoFrame[]
  audio_track: AudioFindings | null
  audio_error?: string
  card: { method: string; detector: string; faces: string; limitations: string[] }
}

interface Analysis<T> {
  findings: T | null
  error: string | null
  created_at: string
}

export type ImageEvidence = Evidence & { kind: 'image'; analysis: Analysis<ImageFindings> | null }
export type AudioEvidence = Evidence & { kind: 'audio'; analysis: Analysis<AudioFindings> | null }
export type VideoEvidence = Evidence & { kind: 'video'; analysis: Analysis<VideoFindings> | null }
export type EvidenceDetail = ImageEvidence | AudioEvidence | VideoEvidence

export interface Step {
  key: string
  agent: string
  status: 'running' | 'completed' | 'partial' | 'failed' | 'skipped'
  summary: string
  attempt: number
  seconds: number
}

export interface Finding {
  id: string
  modality: string
  component: string
  finding: string
  signal: 'supports' | 'against' | 'authenticity_concern' | 'context_concern' | 'conflict' | 'neutral' | 'missing'
  strength: string
  score: number | null
  claim_id: string | null
}

export interface GraphNode {
  id: string
  type: 'claim' | 'image' | 'video' | 'audio' | 'source' | 'provenance'
  label: string
  status: string | null
  url?: string
}

export interface GraphEdge {
  from: string
  to: string
  relation: string
  score?: number
  /** Set for edges drawn from a cross-modal relation. */
  relation_id?: string
}

/** One observation. Fields without a saved value are null or empty. */
export interface EvidenceRecord {
  id: string
  investigation_id: string
  claim_id: string | null
  evidence_id: string | null
  source_id: string | null
  modality: string
  nature: 'quote' | 'file_data' | 'measurement' | 'model'
  summary: string
  reference: { table: string; id: string; part?: string }
  time_range: [number, number] | null
  provider: string | null
  version: string | null
  raw_scores: Record<string, number | null>
  classification: string | null
  status: 'ok' | 'not_scored' | 'failed' | 'unavailable'
  provenance: { url?: string; title?: string; filename?: string; sha256?: string }
  limitations: string[]
}

export interface Relation {
  id: string
  type: string
  stance: 'supporting' | 'contradicting' | 'contextual' | 'unrelated' | 'insufficient' | 'disagreement' | 'missing_modality' | 'unavailable'
  explanation: string
  /** IDs of the records behind it. */
  evidence: string[]
  from: string | null
  to: string | null
  claim_id: string | null
  evidence_id: string | null
  findings: string[]
}

export interface CrossModal {
  version: string
  records: EvidenceRecord[]
  relations: Relation[]
  shared_origin: { kind: 'publisher' | 'model' | 'file'; claim_id: string | null; explanation: string; evidence: string[] }[]
  limitations: string[]
}

export interface ReportSource {
  id: string
  url: string
  title: string
  publisher: string
  published_at: string | null
  source_type: string
  tier: string | null
  retrieved_at: string | null
  /** Not saved in reports made before M20. */
  date_kind?: string | null
  relations: { claim_id: string; relation: 'supports' | 'contradicts' | 'context'; excerpt: string; rating: string | null; position?: number }[]
}

export interface InvestigationReport {
  generated_at: string
  claim_run_id: string | null
  fusion: {
    version: string
    assessment: { label: string; title: string; explanation: string; support_level: string; basis: string[]; uncertainty: string[] }
    findings: Finding[]
    contradictions: { from: string; to: string; explanation: string }[]
    missing_evidence: string[]
  }
  claims: { id: string; text: string; outcome: Outcome | null; complete: boolean; explanation: string }[]
  media: { evidence_id: string; filename: string }[]
  links: { evidence_id: string; claim_id: string; similarity: number; relation: 'related' | 'unrelated' | 'unclear' }[]
  provenance: {
    evidence_id: string
    filename: string
    metadata: Record<string, string>
    notes: string[]
    seen_in: { investigation_id: string; created_at: string }[]
    claim_checks: { claim_id: string; date: Check; place: Check }[]
  }[]
  sources: ReportSource[]
  graph: { nodes: GraphNode[]; edges: GraphEdge[] }
  /** Missing in reports made before M16; null if connecting the evidence failed. */
  cross_modal?: CrossModal | null
  limitations: string[]
}

export interface Check {
  status: 'consistent' | 'possible_mismatch' | 'unclear' | 'not_checkable' | 'not_applicable'
  reason: string
}

export interface RunSummary {
  id: string
  investigation_id: string
  status: 'running' | 'completed' | 'partial' | 'failed' | 'cancelled'
  title: string
  assessment: string | null
  created_at: string
  finished_at: string | null
  /** Agents whose step ended partial or failed. */
  unfinished: string[]
  /** From the saved report; null when the run has none. */
  claims: number | null
  passages: number | null
  sources: number | null
}

export interface InconclusiveReason {
  title: string
  text: string
  /** The id is that of the passage in evidence.ts. */
  passages: { id: string; label: string }[]
}

export interface InvestigationRun extends Pick<RunSummary, 'id' | 'investigation_id' | 'status' | 'created_at' | 'finished_at'> {
  trace: Step[]
  report: InvestigationReport | null
  /** By claim id, only for inconclusive claims. */
  inconclusive_reasons?: Record<string, InconclusiveReason[]>
}

export interface ImageClaimResult {
  similarity: number
  relation: 'related' | 'unrelated' | 'unclear'
  date: Check
  place: Check
  limitations: string[]
}

export interface InvestigationDetail extends Investigation {
  evidence: EvidenceDetail[]
}

export interface ImageModel {
  model: string
  revision: string
  architecture: string
  license: string
  low: number
  high: number
  limitations: string[]
  evaluation: {
    dataset: string
    splits: Record<string, {
      name: string
      images: number
      auc: number
      flagged_ai_correct: number
      real_flagged_ai: number
      ai_cleared: number
      inconclusive: number
      calibration_error: number
    }>
  }
}

export interface Stats {
  total: number
  pending: number
  processing: number
  completed: number
  partial: number
  failed: number
  cancelled: number
  images_flagged: number
  evidence_by_kind: Record<Kind, number>
}

export interface Health {
  status: 'ok'
  max_files: number
  max_claim_chars: number
  max_file_mb: Record<Kind, number>
  research_providers: Record<Provider, 'enabled' | 'disabled' | 'not_configured'>
}

export type Provider = 'wikipedia' | 'web' | 'fact_check'
export type Category = 'verifiable' | 'opinion' | 'prediction' | 'unclear'
export type Outcome = 'supported' | 'contradicted' | 'mixed' | 'inconclusive' | 'not_verifiable'
export type RunStatus = 'extracted' | 'researching' | 'completed' | 'failed'

export interface Entity {
  text: string
  label: string
  group: string
}

export interface Assessment {
  outcome: Outcome
  explanation: string
  rule: string
  evidence_ids: string[]
  research_complete: boolean
  provider_status: Partial<Record<Provider, string>>
  indicators: Record<string, number | string>
  limitations: string[]
  unresolved_questions: string[]
  confidence: null
  uncertainty: string
  created_at: string
}

export interface Source {
  id: string
  url: string
  domain: string
  title: string
  publisher: string
  published_at: string | null
  date_kind: 'published' | 'last edited' | 'reviewed' | null
  source_type: 'encyclopedia' | 'web' | 'fact_check'
  provider: Provider
  quality: { tier: string; tier_reason: string; primary: boolean; limitations: string[]; publisher_basis: string }
  retrieved_at: string
}

export interface ClaimEvidence {
  id: string
  position: number
  excerpt: string
  relation: 'supports' | 'contradicts' | 'context' | 'unrelated'
  relevance: number
  scores: { entailment: number; neutral: number; contradiction: number } | null
  independence_group: string
  query: string
  rating: string | null
  source: Source
}

export interface ClaimReport {
  claim_id: string
  text: string
  span: [number, number]
  category: Category
  specific: boolean
  entities: Entity[]
  supporting: ClaimEvidence[]
  contradicting: ClaimEvidence[]
  contextual: ClaimEvidence[]
  unrelated: ClaimEvidence[]
  source_references: Source[]
  assessment: Assessment | null
  unresolved_questions: string[]
}

export interface RunAssessment {
  run_id: string
  investigation_id: string
  status: RunStatus
  research_complete: boolean
  claims: ClaimReport[]
}

export interface ClaimRun {
  id: string
  investigation_id: string
  status: RunStatus
  error: string | null
  original_text: string
  created_at: string
  claims: { id: string; category: Category; text: string; reasons: string[] }[]
}

export interface ClaimRunSummary {
  id: string
  investigation_id: string
  status: RunStatus
  created_at: string
  finished_at: string | null
  original_text: string
  claims: number
  verifiable: number
  /** Completed research only; interrupted research is counted in incomplete. */
  outcomes: Partial<Record<Outcome, number>>
  incomplete: number
}

export const http = axios.create({ baseURL: '/api' })

export function errorMessage(error: unknown): string {
  if (!axios.isAxiosError(error)) return 'Something went wrong. Try again.'
  const detail = error.response?.data?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) return detail.map((d) => d.msg).join('. ')
  return 'Cannot reach the TruthLens API. Check that the backend is running on port 8010.'
}

/** Without a path nothing is requested. */
export function useApi<T>(path: string | undefined, keepPolling?: (data: T) => boolean) {
  const [state, setState] = useState<{ data?: T; error?: string }>({})
  useEffect(() => {
    if (!path) return setState({})
    const controller = new AbortController()
    let timer: number | undefined
    let polling = false
    const load = () =>
      http
        .get<T>(path, { signal: controller.signal })
        .then((r) => {
          setState({ data: r.data })
          polling = !!keepPolling?.(r.data)
          if (polling) timer = window.setTimeout(load, 1500)
        })
        .catch((e) => {
          if (axios.isCancel(e)) return
          setState({ error: errorMessage(e) })
          // One dropped request must not freeze a page that follows a running investigation.
          if (polling) timer = window.setTimeout(load, 3000)
        })
    setState({})
    load()
    return () => {
      controller.abort()
      clearTimeout(timer)
    }
    // keepPolling is a module-level function at every call site.
  }, [path, keepPolling])
  return state
}

export async function createInvestigation(claim: string, files: File[], onProgress: (percent: number) => void) {
  const form = new FormData()
  form.append('claim', claim)
  files.forEach((f) => form.append('files', f))
  const { data } = await http.post<Investigation>('/investigations', form, {
    onUploadProgress: (e) => onProgress(Math.round((e.progress ?? 0) * 100)),
  })
  return data
}

export const hasKind = (i: Investigation, kind: Kind) => i.evidence.some((e) => e.kind === kind)

export const isRunning = (i: Investigation) =>
  i.status === 'processing' || (i.status === 'pending' && i.evidence.length > 0)

export const formatSize = (bytes: number) =>
  bytes < 1024 * 1024 ? `${Math.max(1, Math.round(bytes / 1024))} KB` : `${(bytes / 1024 / 1024).toFixed(1)} MB`

export const formatDate = (iso: string | null | undefined, timeStyle: 'short' | 'medium' = 'short') =>
  iso && !Number.isNaN(Date.parse(iso)) ? new Date(iso).toLocaleString(undefined, { dateStyle: 'medium', timeStyle }) : 'time not recorded'

/** The newest saved time. ISO texts from the API are all UTC, but differ in precision, so they are compared as dates. */
export const latest = (times: (string | null | undefined)[]) =>
  times.filter((t): t is string => !!t).reduce<string | undefined>((a, b) => (a && Date.parse(a) >= Date.parse(b) ? a : b), undefined)

export async function submitClaim(text: string) {
  return (await http.post<ClaimRun>('/claims', { text })).data
}

export async function extractClaims(investigationId: string) {
  return (await http.post<ClaimRun>(`/investigations/${encodeURIComponent(investigationId)}/claim-runs`)).data
}

export async function startResearch(runId: string) {
  return (await http.post<ClaimRun>(`/claim-runs/${encodeURIComponent(runId)}/research`, {})).data
}

/** Extract, then research every verifiable claim. Research errors (for example no provider) are returned, not thrown. */
export async function investigate(run: ClaimRun): Promise<string | undefined> {
  if (!run.claims.some((c) => c.category === 'verifiable')) return undefined
  try {
    await startResearch(run.id)
  } catch (e) {
    return errorMessage(e)
  }
}

export async function retryResearch(runId: string) {
  return (await http.post<ClaimRun>(`/claim-runs/${encodeURIComponent(runId)}/retry`)).data
}

export async function startRun(investigationId: string) {
  return (await http.post<InvestigationRun>(`/investigations/${encodeURIComponent(investigationId)}/runs`)).data
}

export async function cancelRun(runId: string) {
  await http.post(`/runs/${encodeURIComponent(runId)}/cancel`)
}

export async function compareImage(file: File, claim: string) {
  const form = new FormData()
  form.append('file', file)
  form.append('claim', claim)
  return (await http.post<ImageClaimResult>('/image-claim', form)).data
}

export const isActive = (r: { status: RunSummary['status'] }) => r.status === 'running'

/** Provider results are untrusted: only web addresses may become links. */
export const webUrl = (url: string) => (/^https?:\/\//i.test(url) ? url : undefined)

export const isResearching = (r: { status: RunStatus }) => r.status === 'researching'
