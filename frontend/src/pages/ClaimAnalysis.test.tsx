// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import type { AxiosAdapter, InternalAxiosRequestConfig } from 'axios'
import { MemoryRouter, Route, Routes } from 'react-router'
import { afterEach, beforeEach, expect, test } from 'vitest'
import { http, type RunAssessment } from '../api'
import ClaimAnalysis from './ClaimAnalysis'

const TEXT = 'The Eiffel Tower was completed in 1889. I think it is lovely.'
const source = {
  id: 's1', url: 'https://www.reuters.com/world/tower', domain: 'www.reuters.com', title: 'Tower history', publisher: 'reuters.com',
  published_at: '2024-03-01', date_kind: 'published', source_type: 'web', provider: 'web',
  quality: { tier: 'established_news', tier_reason: 'News', primary: false, limitations: ['Secondary report.'], publisher_basis: 'web address' },
}
const evidence = {
  id: 'e1', position: 1, excerpt: 'The tower was completed in 1889.', relation: 'supports', relevance: 0.8,
  scores: { entailment: 0.95, neutral: 0.04, contradiction: 0.01 }, independence_group: 'reuters.com', query: TEXT, rating: null, source,
}
const assessment = (outcome: string, extra = {}) => ({
  outcome, explanation: `Because [E1].`, rule: 'Rule text.', evidence_ids: ['e1'], research_complete: true,
  provider_status: { wikipedia: 'ok', web: 'ok' }, indicators: {}, limitations: ['Stance is uncalibrated.'],
  unresolved_questions: ['When?'], confidence: null, uncertainty: 'Not calibrated.', created_at: '2026-12-23T10:00:00Z', ...extra,
})
const report: RunAssessment = {
  run_id: 'r1', investigation_id: 'i1', status: 'completed', research_complete: true,
  claims: [
    { claim_id: 'c1', text: 'The Eiffel Tower was completed in 1889.', span: [0, 39], category: 'verifiable', specific: true,
      entities: [{ text: '1889', label: 'DATE', group: 'dates' }], supporting: [evidence], contradicting: [], contextual: [], unrelated: [],
      source_references: [source], assessment: assessment('supported'), unresolved_questions: ['When?'] },
    { claim_id: 'c2', text: 'I think it is lovely.', span: [40, 61], category: 'opinion', specific: false, entities: [],
      supporting: [], contradicting: [], contextual: [], unrelated: [], source_references: [],
      assessment: assessment('not_verifiable', { provider_status: {} }), unresolved_questions: [] },
  ],
} as unknown as RunAssessment
const run = {
  id: 'r1', investigation_id: 'i1', status: 'extracted', error: null, original_text: TEXT, created_at: '2026-12-23T10:00:00Z',
  claims: [{ id: 'c1', category: 'verifiable', text: 'x', reasons: [] }, { id: 'c2', category: 'opinion', text: 'y', reasons: [] }],
}

let calls: string[]
let researchStatus = 202
let submitted = false

function respond(config: InternalAxiosRequestConfig, status: number, data: unknown) {
  if (status >= 400) {
    return Promise.reject(Object.assign(new Error('failed'), { isAxiosError: true, config, response: { status, data, headers: {}, config, statusText: '' } }))
  }
  return Promise.resolve({ data, status, statusText: 'OK', headers: {}, config })
}

const adapter: AxiosAdapter = (config) => {
  const route = `${config.method?.toUpperCase()} ${config.url}`
  calls.push(route + (config.data ? ` ${config.data}` : ''))
  if (route === 'GET /health') {
    return respond(config, 200, { status: 'ok', max_files: 5, max_claim_chars: 20000, max_file_mb: {}, research_providers: { wikipedia: 'enabled', web: 'not_configured', fact_check: 'enabled' } })
  }
  if (route === 'GET /claim-runs') return respond(config, 200, submitted ? [{ ...run, claims: 2, verifiable: 1, outcomes: {} }] : [])
  if (route === 'POST /claims') {
    submitted = true
    return respond(config, 201, run)
  }
  if (route === 'POST /claim-runs/r1/research') {
    return researchStatus === 202 ? respond(config, 202, { ...run, status: 'researching' }) : respond(config, researchStatus, { detail: 'No research provider is available.' })
  }
  if (route === 'GET /claim-runs/r1/assessment') return respond(config, 200, report)
  if (route === 'GET /claim-runs/r1') return respond(config, 200, { ...run, status: 'completed' })
  return respond(config, 404, { detail: `unexpected ${route}` })
}

beforeEach(() => {
  calls = []
  researchStatus = 202
  submitted = false
  http.defaults.adapter = adapter
})
afterEach(cleanup)

function renderPage() {
  render(
    <MemoryRouter initialEntries={['/claims']}>
      <Routes><Route path="/claims" element={<ClaimAnalysis />} /></Routes>
    </MemoryRouter>,
  )
}

test('submits text, starts research and shows the traceable report', async () => {
  renderPage()
  expect(await screen.findByText('TRUTHLENS_TAVILY_API_KEY')).toBeTruthy()
  expect(await screen.findByText(/No claim investigations yet/)).toBeTruthy()
  const button = screen.getByRole('button', { name: /Investigate/ }) as HTMLButtonElement
  expect(button.disabled).toBe(true)

  fireEvent.change(screen.getByLabelText('Text to investigate'), { target: { value: TEXT } })
  fireEvent.click(button)

  expect(await screen.findByText('Supported by available evidence')).toBeTruthy()
  expect(calls).toContain(`POST /claims ${JSON.stringify({ text: TEXT })}`)
  expect(calls.some((c) => c.startsWith('POST /claim-runs/r1/research'))).toBe(true)
  const link = screen.getByRole('link', { name: /Tower history/ }) as HTMLAnchorElement
  expect(link.href).toBe(source.url)
  expect(link.rel).toContain('noopener')
  const item = link.closest('li')!
  expect(within(item).getByText(/published 2024-03-01/)).toBeTruthy()
  expect(within(item).getByText('Established news')).toBeTruthy()
  expect(screen.getByText('Opinion or subjective')).toBeTruthy()
  expect(screen.getByText('Not suitable for factual verification')).toBeTruthy()
  expect(screen.getAllByText('When?').length).toBeGreaterThan(0)
})

test('shows why research could not start instead of an empty result', async () => {
  researchStatus = 503
  renderPage()
  fireEvent.change(await screen.findByLabelText('Text to investigate'), { target: { value: TEXT } })
  fireEvent.click(screen.getByRole('button', { name: /Investigate/ }))
  expect(await screen.findByText(/Research could not start: No research provider is available/)).toBeTruthy()
})

test('rejects blank input without calling the API', async () => {
  renderPage()
  fireEvent.change(await screen.findByLabelText('Text to investigate'), { target: { value: '   ' } })
  fireEvent.submit(screen.getByRole('button', { name: /Investigate/ }).closest('form')!)
  expect(await screen.findByText('Enter the text to check.')).toBeTruthy()
  expect(calls.some((c) => c.startsWith('POST'))).toBe(false)
})
