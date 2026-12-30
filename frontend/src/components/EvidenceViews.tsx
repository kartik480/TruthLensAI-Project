import { ExternalLink } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useLocation } from 'react-router'
import { formatDate, webUrl, type InvestigationReport } from '../api'
import { ClaimOutcome, tiers } from './ClaimReport'
import { byClaim, usePassages, type Passage } from './evidence'
import { Facts } from './ImageReport'
import { SharedSource } from './Relations'
import { Panel, count, relations } from './ui'

const services: Record<string, string> = { encyclopedia: 'Wikipedia', web: 'Web search (Tavily)', fact_check: 'Fact-check search (Google)' }
const NOT_GIVEN = 'Not available'

export function dated(s: Passage['source']) {
  return s.published_at ? `${s.date_kind ?? 'dated'} ${s.published_at.slice(0, 10)}` : 'no date available'
}

export function SourceLink({ source }: { source: Passage['source'] }) {
  const url = webUrl(source.url)
  return url ? (
    <a href={url} target="_blank" rel="noopener noreferrer" className="wrap-anywhere text-accent hover:underline">
      {source.title || source.url} <ExternalLink className="inline size-3" aria-label="(opens in a new tab)" />
    </a>
  ) : <span className="wrap-anywhere">{source.title || source.url}</span>
}

/** Text copied from the source stands in a quotation; everything else on the page was written by TruthLens. */
export function Quote({ passage }: { passage: Passage }) {
  return (
    <blockquote cite={webUrl(passage.source.url)} className="mt-2 text-sm wrap-anywhere">
      “{passage.excerpt}”
      {passage.rating && <span className="mt-1 block text-xs text-muted">Rating given by the fact-checker: <strong className="text-ink">{passage.rating}</strong></span>}
    </blockquote>
  )
}

function Card({ passage }: { passage: Passage }) {
  return (
    <li id={`passage-${passage.id}`} className={`min-w-0 rounded-md border border-l-4 border-line bg-base/40 p-3 text-sm ${relations[passage.relation].border}`}>
      <p>{passage.position !== undefined && <span className="mr-2 font-mono text-xs text-muted">E{passage.position}</span>}<SourceLink source={passage.source} /></p>
      <p className="text-xs text-muted">{passage.source.publisher || 'Unknown publisher'}, {dated(passage.source)}</p>
      <Quote passage={passage} />
    </li>
  )
}

function Column({ relation, rows, empty }: { relation: Passage['relation']; rows: Passage[]; empty: string }) {
  const { Icon, color, label } = relations[relation]
  return (
    <div className="min-w-0">
      <h4 className="mb-2 flex items-center gap-1.5 text-sm font-semibold"><Icon className={`size-4 ${color}`} aria-hidden /> {label} ({rows.length})</h4>
      {rows.length ? <ul className="grid gap-2">{rows.map((p) => <Card key={p.id} passage={p} />)}</ul> : <p className="text-sm text-muted">{empty}</p>}
    </div>
  )
}

export function Compare({ report }: { report: InvestigationReport }) {
  const { rows, note } = usePassages(report)
  const [both, setBoth] = useState(false)
  const { hash } = useLocation()
  // The router does not scroll to a passage, and background passages are folded away.
  useEffect(() => {
    const card = hash ? document.getElementById(hash.slice(1)) : null
    card?.closest('details')?.setAttribute('open', '')
    card?.scrollIntoView({ block: 'center' })
  }, [hash])
  const groups = byClaim(report, rows).filter((g) => g.claim || g.rows.length).map((g) => ({ ...g, of: (r: Passage['relation']) => g.rows.filter((p) => p.relation === r) }))
  const conflicting = groups.filter((g) => g.of('supports').length && g.of('contradicts').length)
  const shown = both ? conflicting : groups
  if (!groups.length) return <Panel title="Compare evidence"><p className="text-sm text-muted">This investigation has no claims, so there is no evidence to compare.</p></Panel>
  return (
    <div className="grid gap-4">
      <div className="grid gap-2 text-sm text-muted">
        <p>Quoted text is copied from the source. A model sorted each passage, and sorts some wrongly. Only recognised, independent sources count toward an outcome, so more passages on one side do not decide it.</p>
        {note && <p role="note" className="text-pending">{note}</p>}
        <label className="flex items-center gap-2 text-ink">
          <input type="checkbox" checked={both} onChange={(e) => setBoth(e.target.checked)} className="accent-accent" />
          Only claims with passages on both sides ({conflicting.length})
        </label>
      </div>
      {shown.length === 0 && <p className="text-sm text-muted">No claim has passages on both sides.</p>}
      {shown.map(({ claim, name, rows, of }) => (
        <section key={name} aria-label={name} className="min-w-0 rounded-lg border border-line bg-surface p-5">
          <h3 className="font-semibold wrap-anywhere">{name}{claim && <>: <span className="font-normal">“{claim.text}”</span></>}</h3>
          <div className="mt-2 text-sm">
            {claim ? <ClaimOutcome claim={claim} /> : <p className="text-muted">The saved report links these passages to no known claim.</p>}
            {claim?.explanation && <p className="mt-1 wrap-anywhere text-muted">Written by TruthLens from fixed rules: {claim.explanation}</p>}
            {of('supports').length > 0 && of('contradicts').length > 0 && <p className="mt-1">Passages point in both directions. Read both sides before relying on the outcome.</p>}
          </div>
          {claim?.outcome && !claim.complete && <p className="mt-2 text-sm text-pending">Research did not finish for this claim, so passages may be missing.</p>}
          {claim && !rows.length && (!claim.outcome || claim.outcome === 'not_verifiable') ? <p className="mt-2 text-sm text-muted">This claim was not researched, so there is nothing to compare.</p> : <div className="mt-4 grid items-start gap-5 lg:grid-cols-2">
            <Column relation="supports" rows={of('supports')} empty="No supporting passage was found. That is not evidence against the claim." />
            <Column relation="contradicts" rows={of('contradicts')} empty="No contradicting passage was found. That is not evidence for the claim." />
          </div>}
          {(['context', 'unrelated'] as const).map((r) => of(r).length > 0 && (
            <details key={r} className="mt-4 text-sm">
              <summary className="cursor-pointer text-muted">{relations[r].label} ({of(r).length}), not used as evidence for either side</summary>
              <ul className="mt-2 grid gap-2 lg:grid-cols-2">{of(r).map((p) => <Card key={p.id} passage={p} />)}</ul>
            </details>
          ))}
        </section>
      ))}
    </div>
  )
}

export function Sources({ report }: { report: InvestigationReport }) {
  const { rows, note } = usePassages(report)
  const all = [...new Map(rows.map((p) => [p.source.id, p.source])).values()]
  const [query, setQuery] = useState('')
  const shown = all.filter((s) => `${s.title} ${s.url} ${s.publisher}`.toLowerCase().includes(query.trim().toLowerCase()))
  if (!all.length) return <Panel title="Sources"><p className="text-sm text-muted">No sources are saved with this report.</p></Panel>
  return (
    <div className="grid gap-4">
      <p className="text-sm text-muted">These details came from the search services. TruthLens did not verify the sources and gives them no credibility score.</p>
      {note && <p role="note" className="text-sm text-pending">{note}</p>}
      <label className="grid max-w-md gap-1.5 text-sm font-medium">
        Search {count(all.length, 'source')}
        <input type="search" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Title, address or publisher" className="rounded-md border border-line bg-surface p-2 font-normal placeholder:text-muted" />
      </label>
      {shown.length === 0 && <p className="text-sm text-muted">No source matches this search.</p>}
      <ul className="grid items-start gap-4 lg:grid-cols-2">
        {shown.map((s) => {
          const own = rows.filter((p) => p.source.id === s.id)
          return (
            <li key={s.id} className="min-w-0 rounded-lg border border-line bg-surface p-4">
              <h3 className="mb-3 text-sm font-semibold"><SourceLink source={s} /></h3>
              <SharedSource report={report} sourceId={s.id} />
              <Facts
                rows={[
                  ['Address', s.url],
                  ['Publisher', s.publisher || NOT_GIVEN],
                  ['Found by', services[s.source_type] ?? NOT_GIVEN],
                  [s.published_at && s.date_kind ? s.date_kind[0].toUpperCase() + s.date_kind.slice(1) : 'Publication date', s.published_at ? s.published_at.slice(0, 10) : NOT_GIVEN],
                  ['Retrieved', s.retrieved_at ? formatDate(s.retrieved_at) : NOT_GIVEN],
                  ['Publisher type', s.tier ? `${tiers[s.tier] ?? s.tier} (from a fixed list, not a rating)` : NOT_GIVEN],
                ]}
              />
              <details className="text-sm">
                <summary className="cursor-pointer">{count(own.length, 'quoted passage')}</summary>
                <ul className="mt-2 grid gap-3">
                  {byClaim(report, own).flatMap((g) => g.rows.map((p) => (
                    <li key={p.id} className={`border-l-4 pl-3 ${relations[p.relation].border}`}>
                      <p className="text-xs text-muted">{relations[p.relation].label}, {g.name}</p>
                      <Quote passage={p} />
                    </li>
                  )))}
                </ul>
              </details>
            </li>
          )
        })}
      </ul>
    </div>
  )
}
