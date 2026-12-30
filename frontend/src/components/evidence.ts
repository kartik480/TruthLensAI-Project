import { useApi, type ClaimEvidence, type InvestigationReport, type ReportSource, type RunAssessment } from '../api'

export const NO_CLAIM = 'Claim association unavailable'

/** Rows under the claim they are saved with. Rows whose claim is missing come last and are never given to another claim. */
export function byClaim<T extends { claim_id: string | null }>(report: InvestigationReport, rows: T[]) {
  const known = new Set(report.claims.map((c) => c.id))
  return [
    ...report.claims.map((claim, i) => ({ claim, name: `Claim ${i + 1}`, rows: rows.filter((r) => r.claim_id === claim.id) })),
    { claim: undefined, name: NO_CLAIM, rows: rows.filter((r) => !r.claim_id || !known.has(r.claim_id)) },
  ]
}

export interface Passage {
  id: string
  claim_id: string
  relation: 'supports' | 'contradicts' | 'context' | 'unrelated'
  excerpt: string
  rating: string | null
  /** The number that explanations cite, as in [E3]. */
  position?: number
  source: Omit<ReportSource, 'relations'>
}

/**
 * The passages of the saved report. The claim research (`live`) only adds what the report does not hold:
 * unrelated passages and, for older reports, the passage numbers and the kind of date.
 */
export function passages(report: InvestigationReport, live?: RunAssessment): Passage[] {
  const stored: (ClaimEvidence & { claim_id: string })[] = (live?.claims ?? []).flatMap((c) =>
    [...c.supporting, ...c.contradicting, ...c.contextual, ...c.unrelated].map((e) => ({ ...e, claim_id: c.claim_id })))
  const kinds = new Map(stored.map((e) => [e.source.id, e.source.date_kind]))
  const saved = report.sources.flatMap((s) => s.relations.map((r, i): Passage => {
    const same = stored.find((e) => e.source.id === s.id && e.claim_id === r.claim_id && e.relation === r.relation && e.excerpt.startsWith(r.excerpt))
    return { ...r, id: `${s.id}-${i}`, position: r.position ?? same?.position, source: { ...s, date_kind: s.date_kind ?? kinds.get(s.id) } }
  }))
  const unrelated = stored.filter((e) => e.relation === 'unrelated').map((e): Passage =>
    ({ id: e.id, claim_id: e.claim_id, relation: 'unrelated', excerpt: e.excerpt, rating: e.rating, position: e.position, source: { ...e.source, tier: e.source.quality.tier } }))
  return [...saved, ...unrelated]
}

/** Research that was repeated after the report must not be mixed into it. */
export const changedSince = (report: InvestigationReport, live: RunAssessment) =>
  live.status === 'researching' || live.claims.some((c) => c.assessment && Date.parse(c.assessment.created_at) > Date.parse(report.generated_at))

export function usePassages(report: InvestigationReport) {
  const { data, error } = useApi<RunAssessment>(report.claim_run_id ? `/claim-runs/${encodeURIComponent(report.claim_run_id)}/assessment` : undefined)
  const changed = !!data && changedSince(report, data)
  const note = error ? 'The claim research could not be loaded, so unrelated passages are not shown.'
    : changed ? 'The claim research was repeated after this report. This page shows what the report was based on, without unrelated passages.' : undefined
  return { rows: passages(report, changed ? undefined : data), note }
}
