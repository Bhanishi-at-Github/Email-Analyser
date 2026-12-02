import { useEffect, useState, type Dispatch, type SetStateAction } from 'react'
import { Link, useOutletContext, useParams } from 'react-router-dom'
import {
  getEmail,
  getClassification,
  getThreadIntelligence,
  listActionItems,
} from '../api'
import { CorrectionForm } from '../components/CorrectionForm'
import {
  confidencePct,
  formatDate,
  labelCategory,
  labelPriority,
  labelSentiment,
} from '../lib/format'
import type {
  ActionItem,
  Classification,
  Email,
  InboxRow,
  ThreadIntelligence,
} from '../types'

interface OutletCtx {
  rows: InboxRow[]
  setRows: Dispatch<SetStateAction<InboxRow[]>>
}

export function EmailDetailPage() {
  const { emailId } = useParams<{ emailId: string }>()
  const { setRows } = useOutletContext<OutletCtx>()
  const [email, setEmail] = useState<Email | null>(null)
  const [classification, setClassification] = useState<Classification | null>(
    null,
  )
  const [thread, setThread] = useState<ThreadIntelligence | null>(null)
  const [actions, setActions] = useState<ActionItem[]>([])
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    if (!emailId) return
    let cancelled = false
    setLoading(true)
    setError(null)

    ;(async () => {
      try {
        const em = await getEmail(emailId)
        if (cancelled) return
        setEmail(em)
        const [cls, acts] = await Promise.all([
          getClassification(emailId),
          listActionItems({ email_id: emailId }),
        ])
        if (cancelled) return
        setClassification(cls)
        setActions(acts)
        if (em.conversation_id) {
          const ti = await getThreadIntelligence(em.conversation_id)
          if (!cancelled) setThread(ti)
        } else {
          setThread(null)
        }
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : 'Failed to load email')
        }
      } finally {
        if (!cancelled) setLoading(false)
      }
    })()

    return () => {
      cancelled = true
    }
  }, [emailId])

  function onCorrected(next: Classification) {
    setClassification(next)
    setRows((prev) =>
      prev.map((row) =>
        row.email.id === next.email_id
          ? { ...row, classification: next }
          : row,
      ),
    )
  }

  if (!emailId) {
    return <p className="empty">Select an email.</p>
  }
  if (loading) return <p className="muted pad">Loading email…</p>
  if (error) return <p className="err banner">{error}</p>
  if (!email) return <p className="empty">Email not found.</p>

  return (
    <article className="email-detail">
      <Link to="/" className="back">
        ← Inbox
      </Link>
      <header>
        <h2>{email.subject || '(no subject)'}</h2>
        <p className="meta">
          <strong>{email.from_name || email.from_address}</strong>
          <span>&lt;{email.from_address}&gt;</span>
          <time dateTime={email.received_at}>{formatDate(email.received_at)}</time>
        </p>
      </header>

      <section className="panel">
        <h3>Classification</h3>
        {classification ? (
          <>
            <dl className="kv">
              <div>
                <dt>Category</dt>
                <dd>{labelCategory(classification.category)}</dd>
              </div>
              <div>
                <dt>Priority</dt>
                <dd>{labelPriority(classification.priority)}</dd>
              </div>
              <div>
                <dt>Sentiment</dt>
                <dd>{labelSentiment(classification.sentiment)}</dd>
              </div>
              <div>
                <dt>Confidence</dt>
                <dd>{confidencePct(classification.confidence)}</dd>
              </div>
              <div>
                <dt>Review</dt>
                <dd>
                  {classification.requires_human_review ? 'Required' : 'No'}
                </dd>
              </div>
              <div>
                <dt>Model</dt>
                <dd>
                  {classification.model_provider}/{classification.model_name}
                </dd>
              </div>
            </dl>
            <p className="summary">{classification.summary}</p>
            {classification.suggested_actions?.length ? (
              <ul className="actions">
                {classification.suggested_actions.map((a) => (
                  <li key={a}>{a}</li>
                ))}
              </ul>
            ) : null}
            <CorrectionForm
              emailId={email.id}
              classification={classification}
              onSaved={onCorrected}
            />
          </>
        ) : (
          <p className="muted">Not classified yet.</p>
        )}
      </section>

      <section className="panel">
        <h3>Body</h3>
        <pre className="body">{email.body_text || email.body_preview || '—'}</pre>
      </section>

      {thread ? (
        <section className="panel">
          <h3>Thread intelligence</h3>
          <p>{thread.overall_summary}</p>
          <dl className="kv">
            <div>
              <dt>Status</dt>
              <dd>{thread.conversation_status}</dd>
            </div>
            <div>
              <dt>Client waiting</dt>
              <dd>{thread.client_waiting ? 'Yes' : 'No'}</dd>
            </div>
            <div>
              <dt>Resolved</dt>
              <dd>{thread.issue_resolved ? 'Yes' : 'No'}</dd>
            </div>
          </dl>
        </section>
      ) : null}

      {actions.length > 0 ? (
        <section className="panel">
          <h3>Action items</h3>
          <ul className="action-items">
            {actions.map((a) => (
              <li key={a.id}>
                <strong>{a.title}</strong>
                <span className={`pill pri-${a.priority}`}>{a.priority}</span>
                <span className="muted">{a.status}</span>
                {a.description ? <p>{a.description}</p> : null}
              </li>
            ))}
          </ul>
        </section>
      ) : null}
    </article>
  )
}

export function EmailDetailEmpty() {
  return (
    <div className="detail-empty">
      <p>Select an email to inspect classification, body, and corrections.</p>
    </div>
  )
}
