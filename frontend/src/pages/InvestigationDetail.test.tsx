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

const none = { status: 'completed', claims: [] }
let research: unknown = none
const open = async (view: string) => fireEvent.click(await screen.findByRole('link', { name: view }))
let started = 0
function serve(runs: unknown[], shown: unknown = report, inconclusive_reasons?: unknown) {
  started = 0
  http.defaults.adapter = async (config: InternalAxiosRequestConfig) => {
    const url = config.url!
    if (config.method === 'post') started++
    if (url.startsWith('/claim-runs')) return { data: url.includes('assessment') ? research : [], status: 200, statusText: '', headers: {}, config }
    const data = config.method === 'post' ? run : url.startsWith('/runs/') ? { ...run, report: shown, inconclusive_reasons } : url.startsWith('/runs?') ? runs : url === '/models/image' ? undefined : investigation
    return { data, status: 200, statusText: '', headers: {}, config }
  }
  render(<MemoryRouter initialEntries={['/investigations/i1']}><Routes><Route path="investigations/:id" element={<InvestigationDetail />} /></Routes></MemoryRouter>)
}
afterEach(() => { cleanup(); research = none })

test('shows the assessment, its uncertainty, retries and gaps, and never links unsafe addresses', async () => {
  serve([{ id: 'r1' }])
  await screen.findByText('Media may not belong with the claim')
  for (const text of ['Only weak findings.', '(attempt 2)', 'No capture date.', 'F1 and F2: They disagree.']) expect(screen.getByText(text)).toBeTruthy()
  expect(document.querySelector('a[href^="javascript"]')).toBeNull()
  await open('Files')
  await screen.findByText('This does not show that the voice is genuine.')
  for (const view of ['Compare evidence', 'Sources', 'Evidence graph']) {
    await open(view)
    expect((await screen.findAllByText('Bad link')).length).toBeGreaterThan(0)
    expect(document.querySelector('a[href^="javascript"]')).toBeNull()
  }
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
    [LONG.trim(), 'Inconclusive', 'No usable finding', 'Nothing found.'],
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
  await open('Compare evidence')
  const groups = await screen.findAllByRole('region', { name: /^Claim/ })
  expect(groups.length).toBe(6)
  expect(within(groups[0]).getByRole('link', { name: /^https:\/\/x.org\/bare/ })).toBeTruthy()
  for (const text of ['Supports (2)', 'Contradicts (0)', 'It is open.', 'Bare source.', 'That is not evidence for the claim.']) expect(groups[0].textContent).toContain(text)
  for (const text of ['Supports (0)', 'Contradicts (1)', 'It is not closed.', 'Contradicted by available evidence']) expect(groups[1].textContent).toContain(text)
  expect(groups[1].textContent).not.toMatch(/It is open|Lost/)
  expect(groups[3].textContent).toContain('No supporting passage was found.')
  expect(groups[4].textContent).toContain('This claim was not researched')
  expect(groups[4].textContent).not.toContain('was found')
  expect(groups[5].textContent).toMatch(/Claim association unavailable.*Lost\./)
})

test('selecting a graph node lists its connections', async () => {
  serve([{ id: 'r1' }])
  await open('Evidence graph')
  fireEvent.click(await screen.findByRole('button', { name: 'claim: A tower.' }))
  fireEvent.click(screen.getByRole('button', { name: 'Supports: Text.' }))
  expect(screen.getByRole('button', { name: 'passage: Text.' }).getAttribute('aria-pressed')).toBe('true')
  expect(screen.getByRole('button', { name: 'Quoted from: Bad link' })).toBeTruthy()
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

const source = { id: 's1', url: 'https://x.org/a', title: 'Dam news', publisher: '', published_at: '2026-01-02', date_kind: 'published', source_type: 'web', provider: 'web', quality: { tier: 'unknown' }, retrieved_at: '2026-12-28T10:01:00Z' }
const live = (assessed: string) => ({ status: 'completed', claims: [{
  claim_id: 'a', supporting: [{ id: 'l1', position: 4, excerpt: 'It is open. And more.', relation: 'supports', rating: null, source }], contradicting: [], contextual: [],
  unrelated: [{ id: 'l2', position: 9, excerpt: 'Cats sleep.', relation: 'unrelated', rating: null, source: { ...source, id: 's9', title: 'Cats', published_at: null, date_kind: null, retrieved_at: null } }],
  assessment: { created_at: assessed },
}] })
const mixed = {
  ...several, generated_at: '2026-12-28T10:02:00Z', claim_run_id: 'cr1',
  sources: [{ ...several.sources[0], retrieved_at: '2026-12-28T10:01:00Z', source_type: 'web', tier: null, relations: [...several.sources[0].relations, { claim_id: 'a', relation: 'contradicts', excerpt: 'It is shut.', rating: 'False' }] }, several.sources[1]],
}

test('claims with passages on both sides can be picked out, with their saved numbers and outcome', async () => {
  research = live('2026-12-28T10:01:30Z')
  serve([{ id: 'r1' }], mixed)
  await open('Compare evidence')
  await screen.findByText('E4')
  fireEvent.click(screen.getByRole('checkbox', { name: /both sides \(1\)/ }))
  const [only, ...rest] = screen.getAllByRole('region', { name: /^Claim/ })
  expect(rest).toEqual([])
  for (const text of ['It is open.', 'It is shut.', 'Rating given by the fact-checker: False', 'point in both directions', 'Supported by available evidence', 'Unrelated (1)', 'Cats sleep.']) expect(only.textContent).toContain(text)
})

test('research repeated after the report is not mixed into it', async () => {
  research = live('2026-12-28T12:00:00Z')
  serve([{ id: 'r1' }], mixed)
  await open('Compare evidence')
  await screen.findByText(/repeated after this report/)
  expect(document.body.textContent).not.toMatch(/Cats sleep|E4/)
})

test('sources show their saved details and say what is unavailable', async () => {
  research = live('2026-12-28T10:01:30Z')
  serve([{ id: 'r1' }], mixed)
  await open('Sources')
  await screen.findByRole('heading', { name: /Cats/ })
  const card = (name: RegExp) => screen.getByRole('heading', { name }).parentElement!.textContent
  for (const text of ['Web search (Tavily)', 'Published2026-01-02', 'Addresshttps://x.org/a']) expect(card(/Dam news/)).toContain(text)
  for (const text of ['PublisherNot available', 'Found byNot available', 'Publication dateNot available', 'RetrievedNot available', 'Publisher typeNot available']) expect(card(/x.org\/bare/)).toContain(text)
  fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'cats' } })
  expect(screen.getAllByRole('heading', { level: 3 }).length).toBe(1)
})

test('the graph filters by relation and claim and invents no connection', async () => {
  research = live('2026-12-28T10:01:30Z')
  serve([{ id: 'r1' }], { ...mixed, graph: { nodes: mixed.claims.map((c) => ({ id: c.id, type: 'claim', label: c.text, status: c.outcome })), edges: [{ from: 's1', to: 'a', relation: 'contradicts' }] } })
  await open('Evidence graph')
  await screen.findByRole('checkbox', { name: 'Unrelated (1)' })
  expect(screen.queryByRole('button', { name: 'passage: Cats sleep.' })).toBeNull()
  fireEvent.click(screen.getByRole('checkbox', { name: 'Unrelated (1)' }))
  expect(screen.getByRole('button', { name: 'passage: Cats sleep.' })).toBeTruthy()
  expect(screen.getByText(/1 passage cannot be connected/)).toBeTruthy()
  fireEvent.click(screen.getByRole('button', { name: 'passage: Lost.' }))
  expect(screen.getByText('Claim association unavailable')).toBeTruthy()
  fireEvent.click(screen.getByRole('button', { name: 'claim: The dam is blue.' }))
  expect(screen.getByText(/No saved connection/)).toBeTruthy()
  fireEvent.change(screen.getByRole('combobox', { name: 'Claim' }), { target: { value: 'b' } })
  expect(screen.queryByRole('button', { name: 'passage: It is open.' })).toBeNull()
  expect(screen.getByRole('button', { name: 'passage: It is not closed.' })).toBeTruthy()
  expect(screen.queryByRole('button', { name: 'claim: The dam is blue.' })).toBeNull()
})

test('the timeline keeps events without a saved time apart', async () => {
  serve([{ id: 'r1', status: 'partial', created_at: run.created_at, finished_at: null }], mixed)
  await open('Timeline')
  await screen.findByText('Report written')
  const [recorded, steps] = ['Recorded events', 'Steps of this run'].map((n) => screen.getByRole('heading', { name: n }).parentElement!)
  const events = within(recorded).getAllByRole('listitem').map((l) => l.textContent)
  expect(events.findIndex((e) => e!.includes('First source saved') || e!.includes('Run requested'))).toBeLessThan(events.findIndex((e) => e!.includes('Report written')))
  expect(recorded.textContent).toMatch(/No time recorded.*Run ended, some steps did not finish/)
  expect(recorded.textContent).not.toContain('Invalid')
  expect(steps.textContent).toMatch(/time of day is not.*attempt 2.*partial, 1.0 s/)
})

test.each(['failed', 'cancelled'])('a %s run without a report shows its files and says what is missing', async (status) => {
  serve([{ id: 'r1' }])
  const normal = http.defaults.adapter as (config: InternalAxiosRequestConfig) => Promise<{ data: unknown }>
  http.defaults.adapter = (async (config: InternalAxiosRequestConfig) => {
    const response = await normal(config)
    return config.url === '/runs/r1' ? { ...response, data: { ...run, status, report: null } } : response
  }) as typeof http.defaults.adapter
  await screen.findByRole('heading', { name: 'Investigation steps: 1 did not finish' })
  expect(screen.getAllByText('No report').length).toBe(3)
  expect(screen.queryByText('Download report')).toBeNull()
  for (const view of ['Compare evidence', 'Evidence graph', 'Sources']) {
    await open(view)
    await screen.findByText(/ended without a report, so there is nothing/)
  }
  await open('Files')
  await screen.findByText(/no report covers this file/)
})

test('a recording can be played, and a file that cannot is named', async () => {
  serve([{ id: 'r1' }])
  await open('Files')
  const player = await screen.findByLabelText('Uploaded file a.wav')
  expect(player.getAttribute('src')).toBe('/api/evidence/e1/media')
  fireEvent.error(player)
  expect(screen.getByText(/could not be played/)).toBeTruthy()
  expect(screen.getByText('An indicator, not proof.')).toBeTruthy()
})

test('a run of another investigation is not shown under this one', async () => {
  serve([{ id: 'r1' }])
  const normal = http.defaults.adapter as (config: InternalAxiosRequestConfig) => Promise<{ data: unknown }>
  http.defaults.adapter = (async (config: InternalAxiosRequestConfig) => {
    const response = await normal(config)
    return config.url === '/runs/r1' ? { ...response, data: { ...run, investigation_id: 'other' } } : response
  }) as typeof http.defaults.adapter
  await screen.findByText(/belongs to another investigation/)
  expect(screen.queryByText('Media may not belong with the claim')).toBeNull()
})

test('an inconclusive claim says why and links to the passages', async () => {
  const unclear = { ...report, claims: [{ id: 'c1', text: 'A tower.', outcome: 'inconclusive', complete: true, explanation: 'x' }, { id: 'c2', text: 'A dam.', outcome: 'supported', complete: true, explanation: 'x' }],
    sources: [{ ...report.sources[0], relations: [{ claim_id: 'c1', relation: 'context', excerpt: 'Text.', position: 3 }] }] }
  serve([{ id: 'r1' }], unclear, { c1: [{ title: 'Claim details could not be verified', text: '1 passage gave background only.', passages: [{ id: 's1-0', label: 'E3' }] }] })
  const [first, second] = await screen.findAllByRole('region', { name: /^Claim \d$/ })
  expect(within(first).getByText('Inconclusive')).toBeTruthy() // the whole label: the reasons below may be a conflict
  expect(first.textContent).toContain('Why this is inconclusiveClaim details could not be verified. 1 passage gave background only.')
  expect(second.textContent).not.toContain('Why this is inconclusive')
  const scrolled: string[] = []
  Element.prototype.scrollIntoView = function () { scrolled.push(this.id) }
  fireEvent.click(within(first).getByRole('link', { name: 'E3' }))
  expect((await screen.findAllByRole('heading', { name: /Supports \(0\)/ })).length).toBe(2)
  expect(scrolled).toEqual(['passage-s1-0'])
  expect(document.getElementById('passage-s1-0')!.closest('details')!.open).toBe(true)
})
