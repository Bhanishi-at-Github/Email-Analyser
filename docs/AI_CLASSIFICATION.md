# AI Classification Specification

## Prompt versions
- Email: `email-classifier-v4` (historical rows may still be `email-classifier-v3` or `email-classifier-v2`)
- Thread: `thread-intelligence-v1`
- Action items: `action-items-v3` (historical rows may still be `action-items-v2` or `action-items-v1`)

## System instruction
The live email prompt is `EMAIL_CLASSIFIER_SYSTEM` in `backend/app/ai/prompts.py` (`email-classifier-v4`). It includes category and priority definitions, negative examples, sentiment limits, and the cases where response and action flags must be false. Email content stays untrusted. Missing owners, deadlines, clients, and projects stay null. Low confidence is for thin or contradictory mail, not for every missing optional field.

## Categories
- `escalation`: complaint, urgent concern, serious dissatisfaction, management escalation, severe business impact.
- `requirement`: new feature, enhancement, change request, or business requirement.
- `bug_report`: defect or unexpected system behavior.
- `estimation`: request for effort, timeline, quotation, or delivery estimate.
- `general_communication`: all other messages.

Choose one primary category. For mixed cases, choose the category representing the main requested action.

## Priority
- `critical`: production outage, severe data loss/security impact, major business process blocked, or explicit emergency with evidence.
- `high`: significant functionality impaired, important deadline at risk, strong escalation, or major client impact.
- `medium`: normal bug, requirement, estimate request, or action with ordinary impact.
- `low`: informational update, acknowledgement, or non-urgent communication.

## Sentiment
`negative`, `neutral`, `positive`, or `frustrated`. Sentiment does not determine priority by itself.

## Email output JSON schema
```json
{
  "category": "escalation|requirement|bug_report|estimation|general_communication",
  "priority": "critical|high|medium|low",
  "sentiment": "negative|neutral|positive|frustrated",
  "summary": "string, maximum 50 words",
  "key_points": ["string"],
  "response_required": false,
  "action_required": false,
  "client_waiting": false,
  "follow_up_required": false,
  "deadline_detected": false,
  "deadline": {"value": null, "source_text": null},
  "commitment_detected": false,
  "commitment_description": null,
  "client_name": null,
  "project_name": null,
  "suggested_actions": [],
  "evidence": ["short quote"],
  "explanation": "one short sentence",
  "confidence": 0.0,
  "requires_human_review": true
}
```

## Thread rules
When thread context is provided, analyze the full conversation. The latest message alone must not determine overall category or status. Distinguish a new request from a follow-up. Do not treat an acknowledgement as resolution.

## Threshold policy
Confidence and review are stored separately. Guards never raise the model confidence. The only confidence change is the existing thin-content cap (at most 0.35). A `requires_human_review` value of true is never changed to false.

- confidence >= 0.90: may skip the threshold rule when the model did not request review.
- below 0.90: require review.
- Critical escalation (`escalation` + `critical`): always require review, including at or above 0.90.
- Thin or empty bodies: cap confidence at 0.35 and require review.

## Response, action, and tracked tasks
These are three decisions. Only the first two are stored fields.

- `response_required`: a person needs to reply.
- `action_required`: someone needs to perform work.
- A tracked action item is created only for concrete work. A status question such as "Any update on the invoice?" sets `response_required` and does not create a task. "Please send the corrected invoice" sets both flags and can create a task. "FYI, the login bug is still open" stays `bug_report` with both flags false unless the sender also asks for a reply or for work. "Thoughts?" is too thin for an invented clarification task.

Acknowledgements, FYI notes that do not describe a defect, automated notifications, completed-request notices, and successful status updates are false/false unless the text also asks a question or makes a request. Polite wording does not lower priority. An indirect request to change product behavior is a requirement; a wrong calculated result is a bug report. A defect is not an escalation, and an ordinary defect is not critical, unless the text states urgency or severe impact.

Classification guards run before action-item guards. An `ai_suggestion` is dropped when the guarded `action_required` flag is false, when the message is only a status question, or when the body is too thin and work was not required. An explicit request that is present in the text is kept. Human-edited action items (`model_name=human-edit`) are not superseded.

## Action items
`explicit_request` is for a request present in the email, including polite wording. `ai_suggestion` is an inferred next step. Owners and due dates are kept only when the email text contains them. Human edits set `model_name` to `human-edit`, keep a non-current snapshot of the previous row, and are not superseded or duplicated on a later extraction.

## Provider configuration
- `AI_PROVIDER=mock` — deterministic heuristic provider for local/dev/tests.
- `AI_PROVIDER=groq` — Groq official SDK. Requires `GROQ_API_KEY`. Default model `openai/gpt-oss-20b`.
- `AI_PROVIDER=openai` — OpenAI-compatible chat completions. Requires `OPENAI_API_KEY`.
- Empty API key with `groq`/`openai` selected falls back to mock.
- Shared knobs: `AI_TIMEOUT` / `AI_TIMEOUT_SECONDS`, `AI_MAX_RETRIES`, `AI_TEMPERATURE`.
- Health: `GET /health` and `GET /health/ai` (no email bodies, no API keys in responses).
