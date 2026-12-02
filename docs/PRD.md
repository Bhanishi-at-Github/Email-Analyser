# Product Requirements - Prototype v0.1

## Problem
Client emails contain escalations, requirements, bug reports, estimation requests, and general communication. Important messages and action requests are difficult to track consistently across a team.

## Goal
Create a shared view of incoming emails with AI-generated classification and summaries, while keeping humans in control.

## Users
- Team member: reads and filters emails; corrects AI output.
- Team lead: reviews high-priority and uncertain emails.
- Admin: connects the shared mailbox and manages configuration.

## Primary workflow
1. A new email arrives in the configured company mailbox (IMAP).
2. The system ingests and stores the email.
3. The system classifies it and extracts key information.
4. The dashboard displays the result.
5. A team member can correct the result.
6. The system stores who changed what and when.

## Required categories
| Category | Meaning |
|---|---|
| escalation | Complaint, urgent concern, management escalation, severe impact |
| requirement | New feature, change request, enhancement, business requirement |
| bug_report | Defect, malfunction, unexpected behavior |
| estimation | Request for effort, timeline, quotation, or delivery estimate |
| general_communication | Updates, acknowledgements, questions, and other communication |

One primary category is required. Secondary labels may be added later; do not block v0.1 on multi-label classification.

## Required extracted fields
- short summary
- primary category
- priority: critical / high / medium / low
- sentiment: negative / neutral / positive
- response_required
- action_required
- client name hint (nullable)
- project name hint (nullable)
- explicit deadline (nullable; include source text)
- suggested actions (array)
- confidence from 0 to 1
- requires_human_review

## User stories
- As a team member, I can see newly ingested emails and their AI summaries.
- As a team member, I can filter by category and priority.
- As a team member, I can open an email and inspect the extracted fields.
- As a team member, I can correct the category and priority.
- As a team lead, I can find critical and low-confidence messages quickly.
- As an admin, I can see whether mailbox sync is healthy.

## Non-functional requirements
- Process 1,000 emails/month with modest infrastructure.
- Avoid duplicate email records.
- Store all timestamps in UTC.
- Show ingestion and processing status.
- Log errors without exposing message bodies, tokens, or secrets.
- Human review for uncertain results.
- No automatic email sending.

## Acceptance criteria
1. Overlapping IMAP syncs do not create duplicate email rows.
2. A new email appears in the dashboard after successful ingestion and processing.
3. AI output always validates against the Pydantic schema.
4. If confidence is below the configured threshold, review is required.
5. An explicit deadline is traceable to a source phrase in the email.
6. A correction records actor, timestamp, old value, and new value.
7. No endpoint or worker sends mail.
