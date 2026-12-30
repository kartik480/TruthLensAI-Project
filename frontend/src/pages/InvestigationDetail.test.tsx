// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import type { InternalAxiosRequestConfig } from 'axios'
import { MemoryRouter, Route, Routes } from 'react-router'
import { afterEach, expect, test } from 'vitest'
import { http } from '../api'
import InvestigationDetail from './InvestigationDetail'

const report = {
  claim_run_id: 'cr1',
  fusion: {
    version: 'cef-baseline/1', contradictions: [{ from: 'F1', to: 'F2', explanation: 'They disagree.' }], missing_evidence: ['No capture date.'],
    assessment: { label: 'x', title: 'Media may not belong with the claim', explanation: 'Why.', support_level: 'weak', basis: ['F1'], uncertainty: ['Only weak findings.'] },
    findings: [{ id: 'F1', modality: 'text', component: 'source research', finding: 'Two sources.', signal: 'supports', strength: 'weak', score: null, claim_id: 'c1' }],
  },
  claims: [{ id: 'c1', text: 'A tower.', outcome: 'supported', complete: true }], media: [{ evidence_id: 'e1', filename: 'a.wav' }], links: [], provenance: [],
  sources: [{ id: 's1', url: 'javascript:alert(1)', title: 'Bad link', publisher: 'p', published_at: null, relations: [{ claim_id: 'c1', relation: 'supports', excerpt: 'Text.' }] }],
  graph: { nodes: [{ id: 'c1', type: 'claim', label: 'A tower.', status: 'supported' }, { id: 's1', type: 'source', label: 'Bad link', status: 'news', url: 'javascript:alert(1)' }], edges: [{ from: 's1', to: 'c1', relation: 'supports' }] },
  limitations: ['A guide.'],
}
const run = { id: 'r1', investigation_id: 'i1', status: 'partial', created_at: '2026-12-28T10:00:00Z', finished_at: null, report,
  trace: [{ key: 'source_research', agent: 'Source Research Agent', status: 'partial', summary: 'One provider failed.', attempt: 2, seconds: 1 }] }
const audio = { detector: { verdict: 'inconclusive', score: 0.2, reason: 'This does not show that the voice is genuine.', windows: [{ start: 0, score: 0.2 }] },
  features: { duration_seconds: 3, sample_rate: 16000, level_rms: 0.1, peak: 0.3, clipped_share: 0, silent_share: 0, spectral_centroid_hz: null, rolloff_85_hz: null, zero_crossing_rate: 0, waveform: [0.1] },
  card: { model: 'm', revision: 'r', limitations: ['Prototype.'] } }
const investigation = { id: 'i1', claim: 'A tower.', status: 'completed', created_at: '2026-12-28T10:00:00Z',
  evidence: [{ id: 'e1', kind: 'audio', format: 'wav', filename: 'a.wav', size: 10, sha256: 'ab', analysis: { findings: audio, error: null, created_at: '2026-12-28T10:00:00Z' } }] }

let started = 0
function serve(runs: unknown[], shown: unknown = report) {
  started = 0
  http.defaults.adapter = async (config: InternalAxiosRequestConfig) => {
    const url = config.url!
    if (config.method === 'post') started++
    const data = config.method === 'post' ? run : url.startsWith('/runs/') ? { ...run, report: shown } : url.startsWith('/runs?') ? runs : url === '/models/image' ? undefined : investigation
    return { data, status: 200, statusText: '', headers: {}, config }
  }
  render(<MemoryRouter initialEntries={['/investigations/i1']}><Routes><Route path="investigations/:id" element={<InvestigationDetail />} /></Routes></MemoryRouter>)
}
afterEach(cleanup)

test('shows the assessment, its uncertainty, retries and gaps, and never links unsafe addresses', async () => {
  serve([{ id: 'r1' }])
  await screen.findByText('Media may not belong with the claim')
  for (const text of ['Only weak findings.', '(attempt 2)', 'No capture date.', 'F1 and F2: They disagree.']) expect(screen.getByText(text)).toBeTruthy()
  expect(screen.getByText('This does not show that the voice is genuine.')).toBeTruthy()
  expect(document.querySelector('a[href^="javascript"]')).toBeNull()
  expect(screen.getByText('Download report').getAttribute('href')).toBe('/api/runs/r1/report.html')
})

const LONG = `A very long claim ${'without any end '.repeat(60)}${'x'.repeat(300)}`
const finding = (id: string, claim_id: string | null, signal: string, text: string) => ({ id, claim_id, signal, finding: text, modality: 'text', component: 'source research', strength: 'weak', score: null })
const several = {
  ...report,
  claims: [
    { id: 'a', text: 'The dam is open.', outcome: 'supported', complete: true }, { id: 'b', text: 'The dam is closed.', outcome: 'contradicted', complete: true },
    { id: 'c', text: 'The dam is old.', outcome: 'mixed', complete: true }, { id: 'd', text: LONG, outcome: 'inconclusive', complete: true }, { id: 'e', text: 'The dam is blue.', outcome: null, complete: false },
  ],
  fusion: {
    ...report.fusion, contradictions: [{ from: 'F1', to: 'F6', explanation: 'They disagree.' }, { from: 'F5', to: 'F6', explanation: 'Checks differ.' }], missing_evidence: ['Nothing found.', 'No media was given.'],
    assessment: { ...report.fusion.assessment, basis: ['F1', 'F2', 'F3'] },
    // Not in claim order, so the page has to group them.
    findings: [
      finding('F3', 'c', 'conflict', 'Sources differ on age.'), finding('F2', 'b', 'against', 'One source says open.'), finding('F1', 'a', 'supports', 'Two sources say open.'),
      finding('F7', 'a', 'supports', 'A photo shows it open.'), finding('F8', 'b', 'against', 'A log says open.'),
      finding('F4', 'd', 'missing', 'Nothing found.'), finding('F5', null, 'authenticity_concern', 'a.jpg looks generated.'), finding('F6', 'gone', 'against', 'Orphan.'),
    ],
  },
  sources: [{ id: 's1', url: 'https://x.org/a', title: 'Dam news', publisher: 'p', published_at: '2026-01-02', relations: [
    { claim_id: 'a', relation: 'supports', excerpt: 'It is open.' }, { claim_id: 'b', relation: 'contradicts', excerpt: 'It is not closed.' }, { claim_id: 'gone', relation: 'contradicts', excerpt: 'Lost.' }] },
    { id: 's2', url: 'https://x.org/bare', title: '', publisher: '', published_at: null, relations: [{ claim_id: 'a', relation: 'supports', excerpt: 'Bare source.' }] }],
}

test('every finding, conflict and source is shown under the claim it is saved with', async () => {
  serve([{ id: 'r1' }], several)
  const claims = await screen.findAllByRole('region', { name: /^Claim \d$/ })
  const expected = [
    ['The dam is open.', 'Supported by available evidence', 'F1, source research: Supports this claim', 'F7, source research: Supports this claim', 'Two sources say open.', 'A photo shows it open.'],
    ['The dam is closed.', 'Contradicted by available evidence', 'F2, source research: Contradicts this claim', 'F8, source research: Contradicts this claim', 'One source says open.', 'A log says open.'],
    ['The dam is old.', 'Mixed or conflicting evidence', 'Sources disagree about this claim', 'Sources differ on age.'],
    [LONG.trim(), 'Inconclusive: insufficient evidence', 'No usable finding', 'Nothing found.'],
    ['The dam is blue.', 'No outcome saved', 'No findings for this claim.'],
  ]
  expect(claims.length).toBe(expected.length)
  claims.forEach((c, i) => {
    for (const text of expected[i]) expect(c.textContent).toContain(text)
    for (const other of expected.filter((_, j) => j !== i)) expect(c.textContent).not.toContain(other.at(-1))
  })
  const unlinked = screen.getByRole('region', { name: 'Claim association unavailable' })
  for (const text of ['a.jpg looks generated.', 'Contradicts an unknown claim', 'Orphan.']) expect(unlinked.textContent).toContain(text)
  expect(document.body.textContent).not.toMatch(/(Supports|Contradicts) the claim/)

  const box = (title: string | RegExp) => screen.getByRole('heading', { name: title }).parentElement!
  const behind = box('Claims behind this assessment').textContent!
  for (const text of ['Claim 1: “The dam is open.”Supported', 'Claim 2: “The dam is closed.”Contradicted', 'Claim 3: “The dam is old.”Mixed']) expect(behind).toContain(text)
  expect(behind).not.toContain('Claim 4')
  const [first, second] = within(box('Conflicts between findings')).getAllByRole('listitem')
  expect(first.textContent).toBe('F1 and F6: They disagree.Claim 1: “The dam is open.”')
  expect(second.textContent).toBe('F5 and F6: Checks differ.Claim association unavailable')
  const missing = within(box('Missing evidence')).getAllByRole('listitem')
  expect(missing[0].textContent).toContain('Claim 4:')
  expect(missing[1].textContent).toBe('No media was given.')
  expect(screen.getByRole('link', { name: 'https://x.org/bare' }).closest('details')!.textContent).toMatch(/^Claim 1: .*Bare source\./)
  const against = [...box(/^Contradicting sources/).querySelectorAll('details')].map((d) => d.textContent)
  expect(against[0]).toMatch(/^Claim 2: “The dam is closed.” \(1\).*It is not closed\./)
  expect(against[1]).toMatch(/^Claim association unavailable \(1\).*Lost\./)
})

test('selecting a graph node lists its connections', async () => {
  serve([{ id: 'r1' }])
  fireEvent.click(await screen.findByRole('button', { name: 'claim: A tower.' }))
  expect(screen.getByText('Supports: Bad link')).toBeTruthy()
})

test('an investigation without a run can be started', async () => {
  serve([])
  fireEvent.click(await screen.findByRole('button', { name: 'Start investigation' }))
  await screen.findByText('Media may not belong with the claim')
  expect(started).toBe(1)
})

test('a dropped request during a running investigation recovers by itself', async () => {
  serve([{ id: 'r1' }])
  let calls = 0
  const normal = http.defaults.adapter as (config: InternalAxiosRequestConfig) => Promise<{ data: unknown }>
  http.defaults.adapter = (async (config: InternalAxiosRequestConfig) => {
    const response = await normal(config)
    if (config.url === '/runs/r1' && ++calls === 1) return { ...response, data: { ...run, status: 'running', report: null } }
    if (config.url === '/runs/r1' && calls === 2) throw new Error('dropped')
    return response
  }) as typeof http.defaults.adapter
  await screen.findByText('Investigation in progress')
  await screen.findByText('Media may not belong with the claim', {}, { timeout: 8000 })
  expect(calls).toBe(3)
}, 10_000)

test.each([['completed', 'Completed'], ['partial', 'Partial'], ['failed', 'Failed'], ['running', 'Processing']])('a %s run is labelled %s, even if the files are done', async (status, label) => {
  serve([{ id: 'r1' }])
  const normal = http.defaults.adapter as (config: InternalAxiosRequestConfig) => Promise<{ data: unknown }>
  http.defaults.adapter = (async (config: InternalAxiosRequestConfig) => {
    const response = await normal(config)
    return config.url === '/runs/r1' ? { ...response, data: { ...run, status } } : response
  }) as typeof http.defaults.adapter
  const header = (await screen.findByRole('heading', { name: 'Investigation' })).closest('header')!
  await screen.findByText('Media may not belong with the claim')
  await within(header).findByText(label)
})

test('a running investigation can be cancelled and then run again', async () => {
  serve([{ id: 'r1' }])
  const normal = http.defaults.adapter as (config: InternalAxiosRequestConfig) => Promise<{ data: unknown }>
  let state = 'running'
  const posts: string[] = []
  http.defaults.adapter = (async (config: InternalAxiosRequestConfig) => {
    if (config.method === 'post') posts.push(config.url!)
    if (config.url === '/runs/r1/cancel') state = 'cancelled'
    const response = await normal(config)
    return config.url === '/runs/r1' ? { ...response, data: { ...run, status: state, report: null } } : response
  }) as typeof http.defaults.adapter
  fireEvent.click(await screen.findByRole('button', { name: 'Cancel' }))
  await screen.findByText(/This run was cancelled/, {}, { timeout: 4000 })
  expect(posts).toEqual(['/runs/r1/cancel'])
  await screen.findByText('Cancelled')
  expect(screen.queryByRole('button', { name: 'Cancel' })).toBeNull()
  expect(screen.getByRole('button', { name: 'Run again' })).toBeTruthy()
})
