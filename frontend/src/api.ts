import type {
  ActionItem,
  Classification,
  Email,
  InboxRow,
  ThreadIntelligence,
} from './types'

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? ''
const ORG_ID = import.meta.env.VITE_ORGANIZATION_ID as string
const ACTOR_USER_ID = import.meta.env.VITE_ACTOR_USER_ID as string | undefined

function headers(extra?: HeadersInit): HeadersInit {
  return {
    'Content-Type': 'application/json',
    'X-Organization-Id': ORG_ID,
    ...extra,
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: headers(init?.headers),
  })
  if (!res.ok) {
    const body = await res.text().catch(() => '')
    throw new Error(`${res.status} ${res.statusText}${body ? `: ${body}` : ''}`)
  }
  if (res.status === 204) return undefined as T
  return res.json() as Promise<T>
}

export async function listEmails(params?: {
  limit?: number
  offset?: number
}): Promise<Email[]> {
  const q = new URLSearchParams()
  if (params?.limit != null) q.set('limit', String(params.limit))
  if (params?.offset != null) q.set('offset', String(params.offset))
  const qs = q.toString()
  return request<Email[]>(`/api/emails${qs ? `?${qs}` : ''}`)
}

export async function getEmail(emailId: string): Promise<Email> {
  return request<Email>(`/api/emails/${emailId}`)
}

export async function listClassifications(params?: {
  limit?: number
  offset?: number
  category?: string
  priority?: string
  requires_human_review?: boolean
}): Promise<Classification[]> {
  const q = new URLSearchParams()
  if (params?.limit != null) q.set('limit', String(params.limit))
  if (params?.offset != null) q.set('offset', String(params.offset))
  if (params?.category) q.set('category', params.category)
  if (params?.priority) q.set('priority', params.priority)
  if (params?.requires_human_review != null) {
    q.set('requires_human_review', String(params.requires_human_review))
  }
  const qs = q.toString()
  return request<Classification[]>(`/api/ai/classifications${qs ? `?${qs}` : ''}`)
}

export async function getClassification(
  emailId: string,
): Promise<Classification | null> {
  try {
    return await request<Classification>(`/api/ai/classifications/${emailId}`)
  } catch (err) {
    if (err instanceof Error && err.message.startsWith('404')) return null
    throw err
  }
}

export async function listInbox(params?: {
  limit?: number
  offset?: number
}): Promise<InboxRow[]> {
  const limit = params?.limit ?? 50
  const offset = params?.offset ?? 0
  const [emails, classifications] = await Promise.all([
    listEmails({ limit, offset }),
    listClassifications({ limit: 200 }),
  ])
  const byEmail = new Map(classifications.map((c) => [c.email_id, c]))
  return emails.map((email) => ({
    email,
    classification: byEmail.get(email.id) ?? null,
  }))
}

export async function correctClassification(
  emailId: string,
  body: {
    category?: string
    priority?: string
    summary?: string
  },
): Promise<Classification> {
  return request<Classification>(`/api/ai/classifications/${emailId}`, {
    method: 'PATCH',
    body: JSON.stringify({
      ...body,
      ...(ACTOR_USER_ID ? { actor_user_id: ACTOR_USER_ID } : {}),
    }),
  })
}

export async function getThreadIntelligence(
  conversationId: string,
): Promise<ThreadIntelligence | null> {
  try {
    return await request<ThreadIntelligence>(
      `/api/ai/threads/${conversationId}`,
    )
  } catch (err) {
    if (err instanceof Error && /404|409/.test(err.message)) return null
    throw err
  }
}

export async function listActionItems(params?: {
  email_id?: string
  conversation_id?: string
}): Promise<ActionItem[]> {
  const q = new URLSearchParams()
  if (params?.email_id) q.set('email_id', params.email_id)
  if (params?.conversation_id) q.set('conversation_id', params.conversation_id)
  const qs = q.toString()
  return request<ActionItem[]>(`/api/ai/action-items${qs ? `?${qs}` : ''}`)
}

export async function healthCheck(): Promise<{ status: string }> {
  return request<{ status: string }>('/health')
}
