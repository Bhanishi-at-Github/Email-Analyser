# Phase 5B synthetic Groq evaluation

Synthetic fixtures only. No database, mailbox, or live email was used.

- Provider: `groq`
- Model: `openai/gpt-oss-20b`
- Email prompt: `email-classifier-v3`
- Action prompt: `action-items-v2`
- Fixtures: 17
- Valid classifications: 17
- Failed classifications: 0

## Metrics

| Metric | Result |
|---|---|
| Category accuracy | 14/17 (82.4%) |
| Priority accuracy | 13/17 (76.5%) |
| Response-required precision | 100.0% |
| Response-required recall | 80.0% |
| Response-required F1 | 88.9% |
| Action-required precision | 100.0% |
| Action-required recall | 75.0% |
| Action-required F1 | 85.7% |
| Confidence bands | high 16, medium 0, low 1 (min 0.350, max 0.950) |
| Human review | 2/17 (11.8%), threshold 0.9 |
| Action-item precision / recall / F1 | 80.0% / 100.0% / 88.9% (tp 8, fp 2, fn 0) |
| Origin accuracy on matched items | 8/8 (100.0%) |
| Owner grounding after guards | 0/0 (n/a); invented before guard 0 |
| Due-date grounding after guards | 0/0 (n/a); invented before guard 0 |
| Retries | 30 |
| Token usage | prompt 33680, completion 15473, total 49153 |

Accuracy uses valid model outputs only. A failed call is listed below and is not filled in from the label.

## Per fixture

| Fixture | Category exp / pred | Priority exp / pred | Response exp / pred | Action exp / pred | Confidence | Review | Actions matched / extra / missed |
|---|---|---|---|---|---|---|---|
| requirement_export | requirement / requirement | medium / medium | True / True | True / True | 0.900 | False | 1 / 0 / 0 |
| ordinary_bug | bug_report / bug_report | medium / medium | True / False | True / False | 0.900 | False | 1 / 0 / 0 |
| ordinary_bug_called_escalation | bug_report / bug_report | medium / medium | True / False | True / False | 0.900 | False | 1 / 0 / 0 |
| critical_escalation | escalation / escalation | critical / critical | True / True | True / True | 0.950 | True | 1 / 0 / 0 |
| estimation_request | estimation / estimation | medium / medium | True / True | True / True | 0.950 | False | 1 / 0 / 0 |
| acknowledgement | general_communication / general_communication | low / low | False / False | False / False | 0.950 | False | 0 / 0 / 0 |
| fyi_notes | general_communication / general_communication | low / low | False / False | False / False | 0.950 | False | 0 / 0 / 0 |
| automated_notice | general_communication / general_communication | low / low | False / False | False / False | 0.950 | False | 0 / 0 / 0 |
| completed_request | general_communication / general_communication | low / low | False / False | False / False | 0.950 | False | 0 / 0 / 0 |
| status_update | general_communication / general_communication | low / low | False / False | False / False | 0.950 | False | 0 / 0 / 0 |
| polite_review | general_communication / general_communication | medium / low | True / True | True / True | 0.900 | False | 1 / 0 / 0 |
| indirect_request | requirement / bug_report | medium / medium | True / True | True / True | 0.900 | False | 1 / 0 / 0 |
| question_only | general_communication / general_communication | medium / low | True / True | False / False | 0.950 | False | 0 / 1 / 0 |
| thanks_plus_request | general_communication / requirement | medium / low | True / True | True / True | 0.900 | False | 1 / 0 / 0 |
| short_ambiguous | general_communication / general_communication | low / low | True / True | False / False | 0.350 | True | 0 / 1 / 0 |
| model_review_kept | general_communication / general_communication | low / low | False / False | False / False | 0.950 | False | 0 / 0 / 0 |
| fyi_mentions_bug | bug_report / general_communication | medium / low | False / False | False / False | 0.950 | False | 0 / 0 / 0 |

## Predicted action items

- `requirement_export`: Add export button on orders page [explicit_request]
- `ordinary_bug`: Confirm correct net weight for order 4455-R [ai_suggestion]
- `ordinary_bug_called_escalation`: Clarify net weight correction for order 4455-R [ai_suggestion]
- `critical_escalation`: Escalate outage to manager [explicit_request]
- `estimation_request`: Provide effort estimate for market execution and price survey tabs [explicit_request]
- `acknowledgement`: (none) [(none)]
- `fyi_notes`: (none) [(none)]
- `automated_notice`: (none) [(none)]
- `completed_request`: (none) [(none)]
- `status_update`: (none) [(none)]
- `polite_review`: Review order totals [explicit_request]
- `indirect_request`: Check duplicate quantity columns on order form [explicit_request]
- `question_only`: Provide invoice update [ai_suggestion]
- `thanks_plus_request`: Send corrected invoice [explicit_request]
- `short_ambiguous`: Clarify request [ai_suggestion]
- `model_review_kept`: (none) [(none)]
- `fyi_mentions_bug`: (none) [(none)]

## Failures

None.

## Phase 5B.2 offline follow-up

Groq was not called again. The table above is the `email-classifier-v3` / `action-items-v2` run and is unchanged. No database, mailbox, or stored classification was read or updated.

The v3 misses were prompt and consistency issues. Existing fixture labels were not changed to match the model.

| Fixture | v3 result | 5B.2 change |
|---|---|---|
| `indirect_request` | `bug_report` instead of `requirement` | Prompt distinguishes a request to change behavior from a wrong calculated result. No keyword rule forces the category. |
| `thanks_plus_request` | `requirement` / `low` instead of `general_communication` / `medium` | Prompt keeps "Thanks... please send the invoice" as ordinary communication at medium priority. A new fixture, `thanks_contains_requirement`, covers thanks followed by a real feature request. |
| `polite_review` | priority `low` instead of `medium` | Prompt says polite wording does not lower priority. |
| `fyi_mentions_bug` | `general_communication` / `low` instead of `bug_report` / `medium` | Prompt keeps an unresolved defect as a bug report at medium priority, with both flags false when nobody asks for a reply or for work. |
| `ordinary_bug`, `ordinary_bug_called_escalation` | category and priority correct, both flags false, but an `ai_suggestion` was still stored | Suggestions are now dropped when the guarded `action_required` flag is false. The expected labels stay response/action true. If a future model run still sets the flag false, those suggestions will be absent and action-item recall will fall. The prompt now says a non-FYI defect needs the work of correcting it. |
| `question_only`, `short_ambiguous` | extra tracked tasks | A status question and a thin note no longer keep an `ai_suggestion`. An explicit request in the text is still kept. |

`response_required` means someone should reply. `action_required` means someone should do work. A tracked item is created only for concrete work. No schema field or migration was added.

New fixtures, with their own labels: `thanks_contains_requirement`, `fyi_unresolved_defect`, `polite_medium_review`, `status_question_no_task`, `explicit_send_task`, `short_ping`, `high_impact_escalation`.

Offline guard score of the 24 fixture `model_output` values (not a model call):

| Metric | Result |
|---|---|
| Category accuracy | 23/24 (95.8%) |
| Priority accuracy | 23/24 (95.8%) |
| Response precision / recall / F1 | 100% / 100% / 100% (tp 15, fp 0, fn 0) |
| Action precision / recall / F1 | 100% / 100% / 100% (tp 12, fp 0, fn 0) |
| Confidence | high 21, medium 1, low 2 (min 0.350, max 0.960); guards raised none |
| Human review | 15/24 (62.5%), threshold 0.90 |

The only category and priority miss is the intentional stand-in on `ordinary_bug_called_escalation` (`escalation` / `critical` versus `bug_report` / `medium`). Guards do not relabel category or priority. The 62.5% review rate is the 0.90 threshold applied to the hand-written fixture scores, many of which are below 0.90. It is not the 11.8% rate from the Groq run.

Trackable action-item precision, recall, F1, origin accuracy, and owner/due grounding still require a model action extraction. They are reported by `render_markdown` and were not recomputed, because Groq was not run. On the published v3 rows, the new guard would drop the `ai_suggestion` items for `ordinary_bug`, `ordinary_bug_called_escalation`, `question_only`, and `short_ambiguous`, and would keep the explicit requests.

