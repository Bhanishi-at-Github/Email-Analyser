# Data Model

Use UUID primary keys and UTC timestamps. Add `created_at` and `updated_at` where appropriate.

## organizations
- id UUID PK
- name
- created_at, updated_at

## users
- id UUID PK
- organization_id FK
- auth_subject_id (unique within org)
- email (unique within org)
- display_name
- role (`admin`, `lead`, `member`)
- is_active
- created_at, updated_at

## clients
- id UUID PK
- organization_id FK
- name (unique within org)
- primary_email nullable
- notes nullable
- is_active
- created_at, updated_at

## projects
- id UUID PK
- organization_id FK
- client_id FK nullable
- name (unique within org)
- code nullable
- description nullable
- status (`active`, `on_hold`, `completed`, `archived`)
- created_at, updated_at

## project_members
- id UUID PK
- project_id FK
- user_id FK
- role (`owner`, `lead`, `member`, `viewer`)
- created_at
- unique(project_id, user_id)

## mailboxes
- id UUID PK
- organization_id FK
- mailbox_address
- display_name
- mailbox_type (`shared`, `user`)
- is_active
- last_sync_at nullable
- created_at, updated_at

## email_conversations
- id UUID PK
- mailbox_id FK
- external_conversation_id
- subject_normalized nullable
- latest_email_at nullable
- created_at, updated_at
- unique(mailbox_id, external_conversation_id)

## emails
- id UUID PK
- organization_id FK
- mailbox_id FK
- conversation_id FK nullable
- client_id FK nullable
- project_id FK nullable
- external_message_id (provider-neutral idempotency key)
- graph_message_id nullable (optional provider-specific key)
- internet_message_id nullable
- from_address / from_name
- to_recipients / cc_recipients JSONB (denormalized preview)
- subject, received_at, body_text, body_preview
- has_attachments
- ingestion_status (`received`, `processing`, `processed`, `failed`)
- processing_error_code nullable
- created_at, updated_at
- unique(mailbox_id, external_message_id)
- unique(mailbox_id, graph_message_id) WHERE graph_message_id IS NOT NULL

## email_recipients
- id UUID PK
- email_id FK
- recipient_type (`to`, `cc`, `bcc`)
- address
- display_name nullable
- created_at
- unique(email_id, recipient_type, address)

## email_classifications
- id UUID PK
- email_id FK
- model_provider, model_name, prompt_version
- category, priority, sentiment, summary
- response_required, action_required
- client_name / project_name nullable (hints only; do not invent)
- deadline_at / deadline_source_text nullable
- suggested_actions JSONB
- confidence numeric(4,3)
- requires_human_review
- raw_output JSONB nullable
- is_current
- created_at

## classification_corrections
- id UUID PK
- email_id FK
- actor_user_id FK
- field_name
- old_value / new_value JSONB
- created_at

## tasks
- id UUID PK
- organization_id FK
- email_id / project_id / client_id / assignee_user_id nullable FKs
- title, description
- status (`open`, `in_progress`, `blocked`, `done`, `cancelled`)
- priority
- due_at nullable
- created_at, updated_at

## task_history
- id UUID PK
- task_id FK
- actor_user_id nullable FK
- field_name
- old_value / new_value JSONB
- created_at

## reminders
- id UUID PK
- organization_id FK
- user_id FK
- task_id / email_id nullable FKs
- remind_at
- status (`pending`, `sent`, `cancelled`, `failed`)
- title, message
- created_at, updated_at

## notifications
- id UUID PK
- organization_id FK
- user_id FK
- notification_type
- title, body
- is_read
- related_email_id / related_task_id nullable
- created_at, updated_at

## audit_logs
- id UUID PK
- organization_id FK
- actor_user_id nullable FK
- action
- entity_type
- entity_id nullable
- metadata JSONB
- created_at

## Notes
- Apply organization-level authorization in every query.
- Do not store IMAP passwords on mailbox rows.
- Do not invent clients/projects from AI output; nullable FKs are set only when known.
- Task / reminder / notification tables are schema-ready; autonomous assignment and email sending remain out of scope.
