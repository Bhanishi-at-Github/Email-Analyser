import { useEffect, useState } from 'react'
import { Outlet, useParams } from 'react-router-dom'
import { listInbox } from '../api'
import { InboxList } from '../components/InboxList'
import type { InboxRow } from '../types'

export function InboxPage() {
  const { emailId } = useParams()
  const [rows, setRows] = useState<InboxRow[]>([])
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    let cancelled = false
    setLoading(true)
    listInbox({ limit: 50 })
      .then((data) => {
        if (!cancelled) {
          setRows(data)
          setError(null)
        }
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : 'Failed to load inbox')
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [])

  const classified = rows.filter((r) => r.classification).length
  const review = rows.filter((r) => r.classification?.requires_human_review).length

  return (
    <div className="inbox-layout">
      <aside className="inbox-pane">
        <header className="pane-header">
          <h1>Inbox</h1>
          <p className="stats">
            {loading
              ? 'Loading…'
              : `${rows.length} shown · ${classified} classified · ${review} need review`}
          </p>
        </header>
        {error ? <p className="err banner">{error}</p> : null}
        {!loading && !error ? (
          <InboxList rows={rows} selectedId={emailId} />
        ) : null}
      </aside>
      <main className="detail-pane">
        <Outlet context={{ rows, setRows }} />
      </main>
    </div>
  )
}
