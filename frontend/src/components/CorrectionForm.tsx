import { useState, type FormEvent } from 'react'
import type { Classification, EmailCategory, Priority } from '../types'
import { correctClassification } from '../api'

const CATEGORIES: EmailCategory[] = [
  'escalation',
  'requirement',
  'bug_report',
  'estimation',
  'general_communication',
]

const PRIORITIES: Priority[] = ['critical', 'high', 'medium', 'low']

interface Props {
  emailId: string
  classification: Classification
  onSaved: (next: Classification) => void
}

export function CorrectionForm({ emailId, classification, onSaved }: Props) {
  const [category, setCategory] = useState(classification.category)
  const [priority, setPriority] = useState(classification.priority)
  const [summary, setSummary] = useState(classification.summary)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [ok, setOk] = useState(false)

  async function onSubmit(e: FormEvent) {
    e.preventDefault()
    setSaving(true)
    setError(null)
    setOk(false)
    try {
      const body: {
        category?: string
        priority?: string
        summary?: string
      } = {}
      if (category !== classification.category) body.category = category
      if (priority !== classification.priority) body.priority = priority
      if (summary !== classification.summary) body.summary = summary
      if (Object.keys(body).length === 0) {
        setError('No changes to save')
        return
      }
      const next = await correctClassification(emailId, body)
      onSaved(next)
      setOk(true)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Save failed')
    } finally {
      setSaving(false)
    }
  }

  return (
    <form className="correction-form" onSubmit={onSubmit}>
      <h3>Correct classification</h3>
      <label>
        Category
        <select
          value={category}
          onChange={(e) => setCategory(e.target.value as EmailCategory)}
        >
          {CATEGORIES.map((c) => (
            <option key={c} value={c}>
              {c.replaceAll('_', ' ')}
            </option>
          ))}
        </select>
      </label>
      <label>
        Priority
        <select
          value={priority}
          onChange={(e) => setPriority(e.target.value as Priority)}
        >
          {PRIORITIES.map((p) => (
            <option key={p} value={p}>
              {p}
            </option>
          ))}
        </select>
      </label>
      <label>
        Summary
        <textarea
          rows={3}
          value={summary}
          onChange={(e) => setSummary(e.target.value)}
        />
      </label>
      <div className="form-actions">
        <button type="submit" disabled={saving}>
          {saving ? 'Saving…' : 'Save correction'}
        </button>
        {ok ? <span className="ok">Saved</span> : null}
        {error ? <span className="err">{error}</span> : null}
      </div>
    </form>
  )
}
