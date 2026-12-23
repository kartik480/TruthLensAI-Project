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
}

const http = axios.create({ baseURL: '/api' })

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
