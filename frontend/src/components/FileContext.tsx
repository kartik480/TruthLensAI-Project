import { Link } from 'react-router'
import { formatDate, formatSize, type EvidenceDetail, type InvestigationReport } from '../api'
import { byClaim } from './evidence'
import { Facts } from './ImageReport'
import { FileRelations } from './Relations'
import { Panel } from './ui'

const match = { related: 'Related', unrelated: 'Unrelated', unclear: 'Unclear' }

/** What the saved report says about this file, next to its analysis. */
export default function FileContext({ evidence, report }: { evidence: EvidenceDetail; report?: InvestigationReport | null }) {
  const origin = report?.provenance.find((p) => p.evidence_id === evidence.id)
  const links = report?.links.filter((l) => l.evidence_id === evidence.id) ?? []
  const checks = origin?.claim_checks ?? []
  const groups = report ? byClaim(report, links) : []
  return (
    <div className="grid items-start gap-4 lg:grid-cols-2">
      <Panel title="File and origin">
        <Facts
          rows={[
            ['Type', `${evidence.kind}, ${evidence.format.toUpperCase()}, ${formatSize(evidence.size)}`],
            ['SHA-256', evidence.sha256],
            ...Object.entries(origin?.metadata ?? {}),
          ]}
        />
        {!origin ? <p className="text-sm text-muted">Origin data is not available, because no report covers this file.</p>
          : Object.keys(origin.metadata).length === 0 && <p className="text-sm text-muted">The file carries no origin data, such as a camera or a capture date. That is common and proves nothing.</p>}
        {!!origin?.notes.length && <ul className="mt-2 grid list-disc gap-1 pl-5 text-sm">{origin.notes.map((n) => <li key={n}>{n}</li>)}</ul>}
        {!!origin?.seen_in.length && (
          <p className="mt-3 text-sm">
            The same file was also uploaded to {origin.seen_in.map((s, i) => (
              <span key={s.investigation_id}>{i > 0 && ', '}<Link to={`/investigations/${s.investigation_id}`} className="text-accent hover:underline">the investigation of {formatDate(s.created_at)}</Link></span>
            ))}.
          </p>
        )}
      </Panel>
      <Panel title="File and claims">
        {links.length === 0 ? (
          <p className="text-sm text-muted">{evidence.kind !== 'image' ? `A ${evidence.kind === 'video' ? 'video' : 'recording'} is not compared with claims.` : 'No comparison with a claim is saved for this picture.'}</p>
        ) : (
          <>
            <ul className="grid gap-4">
              {groups.flatMap((g) => g.rows.map((l) => {
                const check = checks.find((c) => c.claim_id === l.claim_id)
                return (
                  <li key={l.claim_id} className="text-sm">
                    <p className="wrap-anywhere">{g.name}{g.claim && `: “${g.claim.text}”`}</p>
                    <p className="mt-1 font-medium">{match[l.relation]} <span className="font-normal text-muted">(similarity {l.similarity.toFixed(3)}, not a probability)</span></p>
                    {check && check.date.status !== 'not_applicable' && <p className="mt-1 text-muted">Date: {check.date.reason}</p>}
                    {check && check.place.status !== 'not_applicable' && <p className="text-muted">Place: {check.place.reason}</p>}
                  </li>
                )
              }))}
            </ul>
            <p className="mt-4 text-xs text-muted">Related only means the same topic. Cut-offs come from development samples and are provisional.</p>
          </>
        )}
      </Panel>
      {report && <div className="lg:col-span-2"><FileRelations report={report} evidenceId={evidence.id} /></div>}
    </div>
  )
}
