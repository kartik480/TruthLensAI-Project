// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import type { InternalAxiosRequestConfig } from 'axios'
import { MemoryRouter, Route, Routes } from 'react-router'
import { afterEach, expect, test } from 'vitest'
import { http } from '../api'
import History from './History'

const file = (kind: string, filename: string) => ({ id: filename, kind, filename })
const items = [
  { id: 'i1', claim: 'The dam is open.', status: 'partial', created_at: '2026-12-28T10:00:00Z', evidence: [] },
  { id: 'i2', claim: null, status: 'completed', created_at: '2026-12-28T09:00:00Z', evidence: [file('image', 'Bridge.png')] },
  { id: 'i3', claim: 'A tower.', status: 'pending', created_at: '2026-12-28T08:00:00Z', evidence: [file('audio', 'a.wav'), file('image', 'b.png')] },
]
const runs = [
  { id: 'r1', investigation_id: 'i1', status: 'partial', assessment: 'The evidence conflicts.', created_at: '2026-12-28T10:00:00Z', finished_at: null, unfinished: ['Source Research Agent'], claims: 1, passages: 2, sources: 1 },
  { id: 'r2', investigation_id: 'i2', status: 'failed', assessment: null, created_at: '2026-12-28T10:00:00Z', finished_at: null, unfinished: [], claims: null, passages: null, sources: null },
]
function open(address = '/history', runsFail = false) {
  http.defaults.adapter = async (config: InternalAxiosRequestConfig) => {
    if (config.url === '/runs' && runsFail) throw new Error('down')
    return { data: config.url === '/runs' ? runs : items, status: 200, statusText: '', headers: {}, config }
  }
  render(<MemoryRouter initialEntries={[address]}><Routes><Route path="history" element={<History />} /><Route path="investigations/:id" element={<p>Opened</p>} /></Routes></MemoryRouter>)
}
const rows = () => screen.queryAllByRole('link').map((l) => l.getAttribute('href')!.split('/').at(-1))
const type = (value: string) => fireEvent.change(screen.getByRole('searchbox'), { target: { value } })
afterEach(cleanup)

test('rows show saved counts and unfinished steps, and open the investigation', async () => {
  open()
  const row = (await screen.findByText('Not finished: Source Research Agent')).closest('a')!
  for (const text of ['The evidence conflicts.', '0 files, 1 claim, 2 passages, 1 source']) expect(row.textContent).toContain(text)
  expect(screen.getByRole('link', { name: /Bridge.png/ }).textContent).not.toMatch(/claim|source/)
  expect(screen.getByRole('link', { name: /A tower/ }).textContent).toContain('no run found')
  fireEvent.click(row)
  await screen.findByText('Opened')
})

test('search and filters work together and can be cleared', async () => {
  open()
  await screen.findByText('The evidence conflicts.')
  for (const [text, found] of [['DAM', ['i1']], ['bridge', ['i2']], ['conflicts', ['i1']], ['i3', ['i3']], ['nothing like it', []]] as const) {
    type(text)
    expect(rows()).toEqual(found)
  }
  screen.getByText('No investigation matches these filters.')
  type('')
  fireEvent.change(screen.getByLabelText('Content'), { target: { value: 'image' } })
  expect(rows()).toEqual(['i2', 'i3'])
  fireEvent.change(screen.getByLabelText('Status'), { target: { value: 'pending' } })
  expect(rows()).toEqual(['i3'])
  fireEvent.click(screen.getByText('Clear filters'))
  expect(rows()).toEqual(['i1', 'i2', 'i3'])
})

test('filters come from the address, and the list survives missing counts', async () => {
  open('/history?status=completed', true)
  await screen.findByText(/counts could not be loaded/)
  expect(rows()).toEqual(['i2'])
})
