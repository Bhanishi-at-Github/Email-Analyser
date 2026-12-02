export type EmailCategory =
  | 'escalation'
  | 'requirement'
  | 'bug_report'
  | 'estimation'
  | 'general_communication'

export type Priority = 'critical' | 'high' | 'medium' | 'low'
export type Sentiment = 'positive' | 'neutral' | 'negative' | 'frustrated'

export interface Email {
  id: string
  organization_id: string
  mailbox_id: string
  conversation_id: string | null
  from_address: string
  from_name: string | null
  subject: string
  received_at: string
  body_preview: string | null
  body_text?: string | null
  has_attachments: boolean
  ingestion_status: string
}

export interface Classification {
  id: string
  email_id: string
  model_provider: string
  model_name: string
  prompt_version: string
  category: EmailCategory
  priority: Priority
  sentiment: Sentiment
  summary: string
  response_required: boolean
  action_required: boolean
  client_waiting: boolean
  follow_up_required: boolean
  deadline_detected: boolean
  commitment_detected: boolean
  commitment_description: string | null
  key_points: string[]
  evidence: string[]
  explanation: string | null
  suggested_actions: string[]
  confidence: string | number
  requires_human_review: boolean
  is_current: boolean
  created_at: string
}

export interface ActionItem {
  id: string
  organization_id: string
  email_id: string | null
  conversation_id: string | null
  title: string
  description: string | null
  assigned_owner: string | null
  due_at: string | null
  priority: Priority
  status: string
  origin: 'explicit_request' | 'ai_suggestion'
  client_facing: boolean
  follow_up_required: boolean
  is_current: boolean
}

export interface ThreadIntelligence {
  id: string
  conversation_id: string
  overall_summary: string
  primary_issue: string | null
  conversation_status: string
  primary_category: EmailCategory | null
  client_waiting: boolean
  issue_resolved: boolean
  pending_actions: string[]
  outstanding_commitments: string[]
  confidence: string | number
  requires_human_review: boolean
}

export interface InboxRow {
  email: Email
  classification: Classification | null
}
