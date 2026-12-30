import type { Credentials as Found } from '../api'
import { formatDate } from '../api'
import { Facts } from './ImageReport'
import { Panel } from './ui'

const titles: Record<Found['status'], string> = {
  valid: 'Signed by a recognised signer',
  invalid: 'Signature does not match the file',
  missing: 'None in this file',
  unsupported: 'Not readable for this file type',
  unverifiable: 'Cannot be verified',
}

export default function Credentials({ found }: { found?: Found }) {
  if (!found) {
    return <Panel title="Content Credentials"><p className="text-sm text-muted">Not checked. This file was analyzed before the check existed.</p></Panel>
  }
  const claimed = found.status === 'valid' ? '' : ' (unconfirmed)'
  const rows: [string, string][] = []
  if (found.signer) rows.push([`Signer${claimed}`, found.signer])
  if (found.signed_at) rows.push([`Signed${claimed}`, formatDate(found.signed_at)])
  if (found.tool) rows.push([`Made with${claimed}`, found.tool])
  if (found.actions?.length) rows.push([`Editing history${claimed}`, found.actions.map((a) => a.replace(/^c2pa\./, '').replaceAll('_', ' ')).join(', ')])
  if (found.problems?.length) rows.push(['Check codes', found.problems.join(', ')])
  return (
    <Panel title="Content Credentials">
      <p className="font-semibold">{titles[found.status]}</p>
      <p className="mt-1 mb-3 text-sm text-muted">{found.reason}</p>
      <Facts rows={rows} />
      {found.declares_ai && <p className="text-sm">The credentials state that generative AI was used{claimed}.</p>}
      <p className="mt-3 text-xs text-muted">Checked offline with {found.library}. Not used in any result or assessment.</p>
    </Panel>
  )
}
