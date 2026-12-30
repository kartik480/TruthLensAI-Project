// @vitest-environment jsdom
import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, expect, test } from 'vitest'
import type { Credentials, EvidenceDetail, ImageModel } from '../api'
import MediaReport from './MediaReport'

afterEach(cleanup)

const credentials: Credentials = { status: 'unverifiable', reason: 'The signer is not on the list.', library: 'c2pa 1', signer: 'Someone', declares_ai: true, actions: ['c2pa.created'], problems: [] }
const file = { id: 'e1', filename: 'a', size: 1, sha256: 'ab' }
const show = (kind: string, format: string, findings: unknown, model?: unknown) =>
  render(<MediaReport evidence={{ ...file, kind, format, analysis: { findings, error: null, created_at: '2026-12-30T10:00:00Z' } } as unknown as EvidenceDetail} model={model as ImageModel} />)
const page = () => document.body.textContent!

const image = {
  detector: { verdict: 'likely_ai', probability: 0.9, raw_logit: 2.5, device: 'cpu', seconds: 1, model: 'some/model', revision: '1234567890' },
  metadata: { exif: {}, embedded_text: {}, notes: [] }, integrity: { width: 1, height: 1, format: 'jpg', mode: 'RGB', jpeg_quality: null, progressive: false, notes: [] },
  forensics: { available: false, notes: [] },
}

test('an image score is not shown as a probability, and the detector is named', () => {
  const split = { real_flagged_ai: 0.109, ai_cleared: 0.12, calibration_error: 0.165 }
  show('image', 'jpg', { ...image, credentials }, { high: 0.8, low: 0.2, evaluation: { splits: { 'reddit-test:original': split } } })
  expect(page()).toContain('AI score: 90 of 100')
  expect(page()).toContain('it was off by 17 points on average')
  expect(page()).toContain('some/model@12345678, raw model output 2.5')
  expect(page()).not.toContain('Calibrated')
  expect(screen.getByText('Cannot be verified')).toBeTruthy()
  expect(screen.getByText('Signer (unconfirmed)')).toBeTruthy()
  expect(page()).toContain('state that generative AI was used (unconfirmed)')
})

test('a result saved before the credentials check says so', () => {
  show('image', 'jpg', image)
  expect(screen.getByText(/Not checked. This file was analyzed before/)).toBeTruthy()
})

test('video checks are marked as experimental or not available', () => {
  const checks = [
    { key: 'a', name: 'Scene changes', status: 'experimental', result: 'One found.', times: [1.5] },
    { key: 'b', name: 'Lip sync', status: 'unavailable', result: 'No tested model.', times: [] },
  ]
  show('video', 'mp4', {
    duration_seconds: 2, frame_size: [1, 1], frames: [], audio_track: null, credentials: { ...credentials, status: 'missing', signer: null, declares_ai: false },
    summary: { verdict: 'inconclusive', reason: 'Few.', suspicious_frames: [], frames_scored: 0, median_probability: null, highest_probability: null },
    temporal: { version: 'v', frames_examined: 48, seconds_examined: 2, whole_video: true, checks }, card: { method: 'm', detector: 'd@1', faces: 'f@2', limitations: [] },
  })
  expect(screen.getByText('Changes over time (experimental)')).toBeTruthy()
  expect(page()).toContain('Scene changes (Experimental)One found. At 0:01.5.')
  expect(page()).toContain('Lip sync (Not available)No tested model.')
  expect(page()).toContain('Frames: d@1. Faces: f@2.')
  expect(screen.getByText('None in this file')).toBeTruthy()
})
