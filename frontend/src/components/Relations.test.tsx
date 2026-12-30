// @vitest-environment jsdom
import { cleanup, render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { afterEach, expect, test } from 'vitest'
import type { EvidenceDetail, EvidenceRecord, InvestigationReport, InvestigationRun, Relation } from '../api'
import EvidenceGraph from './EvidenceGraph'
import { Sources } from './EvidenceViews'
import FileContext from './FileContext'
import RunReport from './RunReport'

afterEach(cleanup)

const record = (id: string, extra: Partial<EvidenceRecord>): EvidenceRecord => ({
  id, investigation_id: 'i', claim_id: null, evidence_id: null, source_id: null, modality: 'text', nature: 'quote', summary: `Summary ${id}`, reference: { table: 't', id }, time_range: null,
  provider: null, version: null, raw_scores: {}, classification: null, status: 'ok', provenance: {}, limitations: [], ...extra,
})
const relation = (id: string, type: string, stance: Relation['stance'], extra: Partial<Relation>): Relation => ({ id, type, stance, explanation: `Why ${id}`, evidence: [], from: null, to: null, claim_id: null, evidence_id: null, findings: [], ...extra })
const quote = (id: string, title: string) => ({ claim_id: 'c', source_id: id, provenance: { url: id === 's1' ? 'javascript:alert(1)' : 'https://x.org/2', title } })
const source = (id: string, title: string) => ({ id, url: `https://x.org/${id}`, title, publisher: 'p', published_at: null, source_type: 'web', tier: null, retrieved_at: null, relations: [{ claim_id: 'c', relation: 'supports', excerpt: `Text ${id}`, rating: null }] })
const report = {
  claim_run_id: null, generated_at: '2026-12-30T10:00:00Z', links: [], provenance: [], media: [], limitations: [],
  claims: [{ id: 'c', text: 'A tower.', outcome: 'supported', complete: true, explanation: '' }], sources: [source('s1', 'One'), source('s2', 'Two')],
  fusion: {
    version: 'v', assessment: { label: 'x', title: 'T', explanation: 'E', support_level: 'weak', basis: [], uncertainty: [] }, missing_evidence: [],
    findings: ['F1', 'F2'].map((id) => ({ id, modality: 'm', component: 'k', finding: id, signal: 'neutral', strength: 'weak', score: null, claim_id: 'c' })),
    contradictions: [{ from: 'F1', to: 'F2', explanation: 'They differ.' }],
  },
  graph: { nodes: [{ id: 'c', type: 'claim', label: 'A tower.', status: 'supported' }, { id: 'e1', type: 'image', label: 'a.png', status: 'x' }, { id: 'e2', type: 'video', label: 'b.mp4', status: 'x' }],
    edges: [{ from: 'e1', to: 'e2', relation: 'picture_and_video: insufficient', relation_id: 'R4' }] },
  cross_modal: {
    version: 'cross-modal/1', limitations: ['A limit.'],
    records: [record('p1', quote('s1', 'One')), record('p2', quote('s2', 'Two')), record('m', { evidence_id: 'e1', nature: 'model', provider: 'match-model', version: 'abc', raw_scores: { similarity: 0.01 }, provenance: { filename: 'a.png' } }),
      record('f', { evidence_id: 'e2', nature: 'model', time_range: [1, 9], provenance: { filename: 'b.mp4' } })],
    relations: [
      relation('R1', 'passage', 'supporting', { claim_id: 'c', evidence: ['p1'], from: 's1', to: 'c' }), relation('R2', 'picture', 'unrelated', { claim_id: 'c', evidence_id: 'e1', from: 'e1', to: 'c', evidence: ['m'] }),
      relation('R3', 'transcript', 'unavailable', { evidence_id: 'e2', from: 'e2' }), relation('R4', 'picture_and_video', 'insufficient', { from: 'e1', to: 'e2', evidence: ['m', 'f'] }),
      relation('R5', 'findings', 'disagreement', { claim_id: 'c', evidence_id: 'e1', from: 'e1', to: 'c', evidence: ['p1', 'm'], findings: ['F1', 'F2'] }),
    ],
    shared_origin: [{ kind: 'publisher', claim_id: 'c', explanation: 'They count as one source.', evidence: ['p1', 'p2'] }],
  },
} as unknown as InvestigationReport
const run = (r: InvestigationReport) => ({ id: 'r', status: 'completed', trace: [], report: r, created_at: '2026-12-30T10:00:00Z', finished_at: null }) as unknown as InvestigationRun
const box = (name: string) => screen.getByRole('heading', { name }).parentElement!

test('a relation is shown once in its place, with the evidence behind it', () => {
  render(<RunReport run={run(report)} />)
  const claim = screen.getByRole('region', { name: 'Claim 1' })
  for (const text of ['UnrelatedPicture and claim, a.png', 'Why R2', 'Result of an AI model, a.png: Summary m', 'match-model abc. raw scores: similarity 0.01']) expect(claim.textContent).toContain(text)
  expect(claim.textContent).not.toMatch(/Why R[134]/)
  const rest = box('How the evidence connects')
  for (const text of ['Not availableContent and claim, b.mp4', 'Why R3No evidence is saved for this.', 'UncertainPicture and video', 'from 1 to 9 s', 'They count as one source. (Claim 1)', 'A limit.']) expect(rest.textContent).toContain(text)
  expect(rest.textContent).not.toMatch(/Why R[125]/)
  const conflict = within(box('Conflicts between findings')).getAllByRole('listitem')[0].textContent
  for (const text of ['F1 and F2: They differ.', 'Evidence behind this (2)', '“Summary p1”']) expect(conflict).toContain(text)
  expect(document.querySelector('a[href^="javascript"]')).toBeNull()
})

test('uncertain and unavailable relations have their own words and border', () => {
  render(<RunReport run={run(report)} />)
  const border = (text: string) => screen.getAllByText(text)[0].closest('li')!.className
  expect(border('Why R4')).toContain('border-dashed')
  expect(border('Why R3')).toContain('border-dotted')
  expect(border('Why R2')).toContain('border-solid')
})

test.each([undefined, null])('a report without relations (%s) says so', (cross_modal) => {
  render(<RunReport run={run({ ...report, cross_modal })} />)
  expect(box('How the evidence connects').textContent).toContain('Not saved in this report')
})

test('files, sources and the graph show their relations', async () => {
  const file = { id: 'e1', kind: 'image', format: 'png', filename: 'a.png', size: 1, sha256: 'ab', analysis: null } as unknown as EvidenceDetail
  render(<MemoryRouter><FileContext evidence={file} report={report} /><Sources report={report} /><EvidenceGraph report={report} /></MemoryRouter>)
  const own = box('Connections of this file').textContent
  expect(own).toMatch(/Why R2.*Why R4.*Why R5/)
  expect(own).not.toMatch(/Why R[13]/)
  expect(screen.getByRole('heading', { name: /^One/ }).parentElement!.textContent).toContain('Counts as one source together with: Two')
  expect(within(screen.getByRole('list', { name: 'Line types' })).getByText('Picture and video: uncertain')).toBeTruthy()
  screen.getByRole('button', { name: 'video: b.mp4' }).dispatchEvent(new MouseEvent('click', { bubbles: true }))
  expect((await screen.findByText('Why, and what is missing')).parentElement!.textContent).toMatch(/Picture and video: uncertain: a.png.*Why R3.*Why R4/)
})
