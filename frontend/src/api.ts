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
  status: 'pending' | 'processing' | 'completed' | 'failed'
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

export interface ImageFindings {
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

export interface EvidenceDetail extends Evidence {
  analysis: { findings: ImageFindings | null; error: string | null; created_at: string } | null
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
  failed: number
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

export function useApi<T>(path: string, keepPolling?: (data: T) => boolean) {
  const [state, setState] = useState<{ data?: T; error?: string }>({})
  useEffect(() => {
    const controller = new AbortController()
    let timer: number | undefined
    const load = () =>
      http
        .get<T>(path, { signal: controller.signal })
        .then((r) => {
          setState({ data: r.data })
          if (keepPolling?.(r.data)) timer = window.setTimeout(load, 1500)
        })
        .catch((e) => {
          if (!axios.isCancel(e)) setState({ error: errorMessage(e) })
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

export const hasImage = (i: Investigation) => i.evidence.some((e) => e.kind === 'image')

export const isRunning = (i: Investigation) =>
  i.status === 'processing' || (i.status === 'pending' && hasImage(i))

export const formatSize = (bytes: number) =>
  bytes < 1024 * 1024 ? `${Math.max(1, Math.round(bytes / 1024))} KB` : `${(bytes / 1024 / 1024).toFixed(1)} MB`

export const formatDate = (iso: string) =>
  new Date(iso).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })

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

export const isResearching = (r: { status: RunStatus }) => r.status === 'researching'
