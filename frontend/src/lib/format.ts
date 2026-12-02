import type { EmailCategory, Priority, Sentiment } from '../types'

export function formatDate(value: string | null | undefined): string {
  if (!value) return '—'
  const d = new Date(value)
  if (Number.isNaN(d.getTime())) return value
  return d.toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

export function labelCategory(c: EmailCategory | string | null | undefined): string {
  if (!c) return 'Unclassified'
  return c.replaceAll('_', ' ')
}

export function labelPriority(p: Priority | string | null | undefined): string {
  return p ?? '—'
}

export function labelSentiment(s: Sentiment | string | null | undefined): string {
  return s ?? '—'
}

export function confidencePct(value: string | number | null | undefined): string {
  if (value == null) return '—'
  const n = typeof value === 'string' ? Number(value) : value
  if (Number.isNaN(n)) return String(value)
  return `${Math.round(n * 100)}%`
}
