import { Link } from 'react-router-dom'
import type { InboxRow } from '../types'
import { confidencePct, formatDate, labelCategory } from '../lib/format'

interface Props {
  rows: InboxRow[]
  selectedId?: string
}

export function InboxList({ rows, selectedId }: Props) {
  if (rows.length === 0) {
    return <p className="empty">No emails found for this organization.</p>
  }

  return (
    <ul className="inbox-list">
      {rows.map(({ email, classification }) => {
        const active = email.id === selectedId
        const category = classification?.category
        const priority = classification?.priority
        const review = classification?.requires_human_review
        return (
          <li key={email.id}>
            <Link
              to={`/emails/${email.id}`}
              className={`inbox-row${active ? ' is-active' : ''}${review ? ' needs-review' : ''}`}
            >
              <div className="inbox-row-top">
                <span className="from">
                  {email.from_name || email.from_address}
                </span>
                <time dateTime={email.received_at}>
                  {formatDate(email.received_at)}
                </time>
              </div>
              <div className="subject">{email.subject || '(no subject)'}</div>
              <div className="inbox-row-meta">
                <span className={`pill cat-${category ?? 'none'}`}>
                  {labelCategory(category)}
                </span>
                {priority ? (
                  <span className={`pill pri-${priority}`}>{priority}</span>
                ) : null}
                {review ? <span className="pill review">review</span> : null}
                {classification ? (
                  <span className="conf">
                    {confidencePct(classification.confidence)}
                  </span>
                ) : (
                  <span className="conf muted">pending</span>
                )}
              </div>
              {email.body_preview ? (
                <p className="preview">{email.body_preview}</p>
              ) : null}
            </Link>
          </li>
        )
      })}
    </ul>
  )
}
