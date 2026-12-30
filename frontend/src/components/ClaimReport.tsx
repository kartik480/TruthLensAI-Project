import { CircleHelp, ExternalLink, Info, Scale, ShieldCheck, ShieldX, TriangleAlert } from 'lucide-react'
import { formatDate, webUrl, type Assessment, type ClaimEvidence, type ClaimReport as Report, type InvestigationReport, type Outcome, type RunStatus } from '../api'
import { Panel } from './ui'

export const categories = {
  verifiable: ['Verifiable factual claim', 'border-accent/50 text-accent'],
  opinion: ['Opinion or subjective', 'border-line text-muted'],
  prediction: ['Prediction or speculation', 'border-line text-muted'],
  unclear: ['Unclear or insufficient', 'border-pending/50 text-pending'],
} as const

export const outcomes: Record<Outcome, { Icon: typeof Info; color: string; label: string }> = {
  supported: { Icon: ShieldCheck, color: 'text-ok', label: 'Supported by available evidence' },
  contradicted: { Icon: ShieldX, color: 'text-danger', label: 'Contradicted by available evidence' },
  mixed: { Icon: Scale, color: 'text-pending', label: 'Mixed or conflicting evidence' },
  inconclusive: { Icon: CircleHelp, color: 'text-muted', label: 'Inconclusive: insufficient evidence' },
  not_verifiable: { Icon: Info, color: 'text-muted', label: 'Not suitable for factual verification' },
}

/** The outcome saved with a report. */
export function ClaimOutcome({ claim }: { claim: InvestigationReport['claims'][number] }) {
  const shown = claim.outcome && outcomes[claim.outcome]
  if (!shown) return <span className="text-muted">No outcome saved</span>
  const { Icon, color, label } = shown
  return (
    <span className="inline-flex items-start gap-1.5 font-semibold">
      <Icon className={`mt-0.5 size-4 shrink-0 ${color}`} aria-hidden />
      {claim.outcome === 'inconclusive' && !claim.complete ? 'Research incomplete: no conclusion yet' : label}
    </span>
  )
}

export const tiers: Record<string, string> = {
  official: 'Official', peer_reviewed: 'Peer-reviewed', preprint: 'Preprint', fact_checker: 'Fact-checker',
  established_news: 'Established news', reference: 'Reference', user_generated: 'User-generated', unknown: 'Unknown publisher',
}
const providers: Record<string, string> = { wikipedia: 'Wikipedia', web: 'Web search', fact_check: 'Fact-check search' }
const percent = (x: number) => `${Math.round(x * 100)}%`

function Evidence({ item }: { item: ClaimEvidence }) {
  const { source } = item
  return (
    <li id={`evidence-${item.id}`} className="rounded-md border border-line bg-base/40 p-3 text-sm">
      <p className="flex flex-wrap items-baseline gap-x-2">
        <span className="font-mono text-xs text-muted">E{item.position}</span>
        <a href={webUrl(source.url)} target="_blank" rel="noopener noreferrer" className="inline-flex min-w-0 items-center gap-1 font-medium break-words text-accent hover:underline">
          {source.title} <ExternalLink className="size-3 shrink-0" aria-label="(opens in a new tab)" />
        </a>
      </p>
      <p className="mt-1 text-xs text-muted">
        {source.publisher}
        {source.quality.publisher_basis === 'web address' && ' (from the web address)'}
        {', '}
        {source.published_at ? `${source.date_kind ?? 'dated'} ${source.published_at.slice(0, 10)}` : 'no date given'}
        {', '}
        <span title={source.quality.tier_reason}>{tiers[source.quality.tier] ?? source.quality.tier}</span>
        {source.quality.primary && ', primary source'}
        {item.rating && <>, rating <strong className="text-ink">{item.rating}</strong></>}
      </p>
      <blockquote className="mt-2 border-l-2 border-line pl-3 break-words text-ink/90">{item.excerpt}</blockquote>
      <p className="mt-2 text-xs text-muted">
        {item.scores
          ? `Stance model: ${percent(item.scores.entailment)} entails, ${percent(item.scores.contradiction)} contradicts (uncalibrated). `
          : ''}
        Relevance {item.relevance.toFixed(2)}. Independence group: {item.independence_group}.
      </p>
      {source.quality.limitations.length > 0 && (
        <ul className="mt-1 list-disc pl-5 text-xs text-muted">
          {source.quality.limitations.map((l) => <li key={l}>{l}</li>)}
        </ul>
      )}
    </li>
  )
}

function EvidenceList({ title, items, empty }: { title: string; items: ClaimEvidence[]; empty: string }) {
  return (
    <section>
      <h4 className="mb-2 text-sm font-semibold">{title} ({items.length})</h4>
      {items.length ? <ul className="grid gap-2">{items.map((e) => <Evidence key={e.id} item={e} />)}</ul> : <p className="text-sm text-muted">{empty}</p>}
    </section>
  )
}

const strengths: Record<string, string> = {
  strong: 'Strong', moderate: 'Moderate', weak: 'Weak', none: 'None', conflicting: 'Conflicting',
}

/** Evidence strength, model scores and overall uncertainty are three different things and are shown apart. */
function Quality({ claim, a }: { claim: Report; a: Assessment }) {
  const direct = [...claim.supporting, ...claim.contradicting, ...claim.contextual]
  const tierCounts = direct.reduce<Record<string, number>>((all, e) => ({ ...all, [e.source.quality.tier]: (all[e.source.quality.tier] ?? 0) + 1 }), {})
  const groups = new Set(direct.map((e) => e.independence_group)).size
  const strength = a.indicators.evidence_strength as string | undefined
  return (
    <section>
      <h4 className="mb-2 text-sm font-semibold">Evidence quality</h4>
      <dl className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-6 gap-y-1.5 text-sm">
        <dt className="text-muted">Evidence strength</dt>
        <dd>{strength ? <><strong>{strengths[strength] ?? strength}</strong>. {a.indicators.strength_reason}</> : 'Not recorded for this assessment.'}</dd>
        <dt className="text-muted">Independent groups</dt>
        <dd>{a.indicators.independent_supporting_groups ?? 0} supporting, {a.indicators.independent_contradicting_groups ?? 0} contradicting</dd>
        <dt className="text-muted">Repeated reporting</dt>
        <dd>{direct.length} passage(s) from {groups} independent group(s); same publisher, same headline or near-identical text counts once</dd>
        <dt className="text-muted">Source types</dt>
        <dd>{Object.entries(tierCounts).map(([t, n]) => `${tiers[t] ?? t} ${n}`).join(', ') || 'none'}</dd>
        <dt className="text-muted">Model scores</dt>
        <dd>Shown on each passage. They are the stance model's output for that passage, not the probability that the claim is true.</dd>
        <dt className="text-muted">Overall uncertainty</dt>
        <dd>{a.uncertainty}</dd>
      </dl>
    </section>
  )
}

function Sources({ claim }: { claim: Report }) {
  if (!claim.source_references.length) return null
  return (
    <section>
      <h4 className="mb-1 text-sm font-semibold">Source references ({claim.source_references.length})</h4>
      <ol className="grid list-decimal gap-1 pl-5 text-sm">
        {claim.source_references.map((s) => (
          <li key={s.id} className="break-words">
            <a href={webUrl(s.url)} target="_blank" rel="noopener noreferrer" className="text-accent hover:underline">{s.title}</a>
            <span className="text-muted">
              {' '}{s.publisher}, {s.published_at ? `${s.date_kind ?? 'dated'} ${s.published_at.slice(0, 10)}` : 'no publication date'}, retrieved {formatDate(s.retrieved_at)}
            </span>
          </li>
        ))}
      </ol>
    </section>
  )
}

function Bullets({ title, items }: { title: string; items: string[] }) {
  if (!items.length) return null
  return (
    <section>
      <h4 className="mb-1 text-sm font-semibold">{title}</h4>
      <ul className="grid list-disc gap-1 pl-5 text-sm text-muted">{items.map((i) => <li key={i}>{i}</li>)}</ul>
    </section>
  )
}

export default function ClaimReport({ claim, index, runStatus }: { claim: Report; index: number; runStatus: RunStatus }) {
  const [label, badge] = categories[claim.category]
  const a = claim.assessment
  const groups = Object.entries(
    claim.entities.reduce<Record<string, string[]>>((all, e) => ({ ...all, [e.group]: [...new Set([...(all[e.group] ?? []), e.text])] }), {}),
  )
  return (
    <Panel title={`Statement ${index + 1}`}>
      <p className="text-base break-words">“{claim.text}”</p>
      <p className="mt-2 flex flex-wrap items-center gap-2 text-xs">
        <span className={`rounded-full border px-2 py-0.5 ${badge}`}>{label}</span>
        {groups.map(([group, items]) => (
          <span key={group} className="rounded-full bg-raised px-2 py-0.5 text-muted">
            {group}: <span className="text-ink">{items.join(', ')}</span>
          </span>
        ))}
      </p>
      {!a ? (
        <p role="status" className="mt-4 text-sm text-muted">
          {runStatus === 'researching' ? 'Researching sources. This page updates by itself.' : 'Not researched yet.'}
        </p>
      ) : (
        <div className="mt-4 grid gap-4">
          <div>
            <p className="flex items-center gap-2 text-lg font-semibold">
              {(() => { const { Icon, color } = outcomes[a.outcome]; return <Icon className={`size-5 ${color}`} aria-hidden /> })()}
              {a.outcome === 'inconclusive' && !a.research_complete ? 'Research incomplete: no conclusion yet' : outcomes[a.outcome].label}
            </p>
            <p className="mt-2 text-sm break-words">{a.explanation}</p>
            <p className="mt-1 text-xs text-muted">Rule: {a.rule} Confidence: {a.uncertainty}</p>
            {!a.research_complete && (
              <p className="mt-2 flex items-start gap-2 text-sm text-pending">
                <TriangleAlert className="mt-0.5 size-4 shrink-0" aria-hidden /> Research did not finish for every source. This is not a complete result.
              </p>
            )}
            {Object.keys(a.provider_status).length > 0 && (
              <p className="mt-2 text-xs text-muted">
                Research services: {Object.entries(a.provider_status).map(([p, s]) => `${providers[p] ?? p} (${s.replace('_', ' ')})`).join(', ')}
              </p>
            )}
          </div>
          {claim.category === 'verifiable' && (
            <>
              <EvidenceList title="Supporting evidence" items={claim.supporting} empty="None found." />
              <EvidenceList title="Contradicting evidence" items={claim.contradicting} empty="None found. That is not the same as evidence that the claim is true." />
              <EvidenceList title="Context" items={claim.contextual} empty="None found." />
              {claim.unrelated.length > 0 && (
                <details className="text-sm">
                  <summary className="cursor-pointer text-muted">Checked but unrelated ({claim.unrelated.length})</summary>
                  <ul className="mt-2 grid gap-2">{claim.unrelated.map((e) => <Evidence key={e.id} item={e} />)}</ul>
                </details>
              )}
            </>
          )}
          {claim.category === 'verifiable' && <Quality claim={claim} a={a} />}
          <Sources claim={claim} />
          <Bullets title="Unresolved questions" items={a.unresolved_questions} />
          <Bullets title="Limitations" items={a.limitations} />
        </div>
      )}
    </Panel>
  )
}
