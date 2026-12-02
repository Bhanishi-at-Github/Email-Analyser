# Phase 5A — AI Processing Audit & Data Quality Report

**Scope:** Read-only audit of live PostgreSQL data  
**Organization:** `fa027c0d-9b3a-493d-a2d1-57340d1d6693`  
**Provider / model:** Groq · `openai/gpt-oss-20b` · prompt `email-classifier-v2`  
**Corpus:** 177 imported emails · 177 current classifications  
**Audit script:** `scripts/phase5a_audit.py`  
**Confidence bands used:** high ≥ 0.80 · medium 0.50–0.79 · low &lt; 0.50  
**Review threshold (app config):** `classification_confidence_review_threshold = 0.90`

---

## Processing completeness

| Check | Result |
|---|---|
| Imported emails | **177** |
| Current classifications | **177 (100%)** |
| Emails missing current classification | **0** |
| Emails with &gt;1 current classification | **0** |
| Open AI jobs (`pending` / `processing`) | **0** |
| Failed AI jobs (historical) | **61** (eventually recovered via retries/later batches) |
| Wrong-organization email/classification/action/thread rows | **0** |
| Human corrections preserved | **Yes** — 1 current `human-correction`, 1 audit row, 3 superseded classification rows retained |

**Verdict:** Email-level classification is complete and structurally sound. Thread intelligence coverage is partial by design of the rate-limited remainder run (`analyze_threads=false`).

---

## 1. Email classification audit

| Category | Count | % of 177 |
|---|---:|---:|
| Escalation | 1 | 0.6% |
| Requirement | 67 | 37.9% |
| Bug Report | 65 | 36.7% |
| Estimation | 14 | 7.9% |
| General Communication | 30 | 16.9% |
| **Total** | **177** | **100%** |

Corpus is dominated by **requirement + bug_report (74.6%)**, which matches a product/support inbox.

---

## 2. Priority audit

| Priority | Count | % of 177 |
|---|---:|---:|
| Critical | 4 | 2.3% |
| High | 62 | 35.0% |
| Medium | 78 | 44.1% |
| Low | 33 | 18.6% |

**37.3%** are critical/high. Of those, **51** still have `requires_human_review=true` and should be triaged first in the dashboard.

Notable crosstab:
- Bug reports: 3 critical, 47 high
- Escalation: 1 critical (also flagged for review)
- Requirements: mostly medium (46/67)

---

## 3. Confidence and review audit

| Band | Definition | Count | % |
|---|---|---:|---:|
| High confidence | ≥ 0.80 | 75 | 42.4% |
| Medium confidence | 0.50–0.79 | 27 | 15.3% |
| Low confidence | &lt; 0.50 | 75 | 42.4% |

| Review metric | Count | % |
|---|---:|---:|
| `requires_human_review=true` | 152 | 85.9% |
| Confidence &lt; 0.90 (app threshold) | 153 | 86.4% |
| Confidence ≤ 0.35 **and** review required | 73 | 41.2% |
| Insufficient / very short body (&lt; 40 chars) | **0** | 0.0% |

**Distribution stats:** avg 0.58 · median 0.70 · min 0.20 · max 0.90

### Interpretation
- No emails look empty/insufficient by body-length heuristic.
- Review volume is high largely because the **0.90 threshold** sits at/above the observed max confidence (0.90), so nearly every AI row is review-eligible.
- The 73 rows at ≤ 0.35 + review are the strongest candidates for ambiguous / guard-capped classifications.

---

## 4. Action-item audit

| Metric | Count |
|---|---:|
| Current action items | **63** |
| Superseded action items | 21 |
| Explicit requests | 36 (57.1%) |
| AI suggestions | 27 (42.9%) |
| Without clear ownership (`assigned_owner` null/blank) | **37 (58.7%)** |

### By priority
| Priority | Count |
|---|---:|
| Critical | 2 |
| High | 26 |
| Medium | 23 |
| Low | 12 |

### By status
| Status | Count |
|---|---:|
| Open | 63 |
| In progress / completed / cancelled | 0 |

### Duplicate / near-duplicate titles (current)
Repeated normalized titles across the corpus (top):
| Title | Occurrences |
|---|---:|
| ensure category filter defaults to 'all' when opening or creating an order | 3 |
| clarify duplicate order quantity columns | 3 |
| provide effort estimation for market execution, ims file upload, and price survey tabs | 2 |
| investigate incorrect net weight calculation for order 4455-r | 2 |

Same-email exact title duplicates (true duplicates):
| Email | Title | Count |
|---|---|---:|
| `d2ea5879-…` | ensure category filter defaults to 'all'… | 2 |
| `c065f255-…` | clarify duplicate order quantity columns | 2 |
| `05900d04-…` | investigate incorrect net weight calculation… | 2 |

---

## 5. Thread intelligence audit

| Metric | Count | % |
|---|---:|---:|
| Total conversations | 77 | 100% |
| With current intelligence | 21 | 27.3% |
| Without intelligence | 56 | 72.7% |
| Superseded intelligence rows | 2 | — |
| Conversations with &gt;1 current intelligence | 0 | — |

### Current conversation status (n=21)
| Status | Count |
|---|---:|
| Waiting on internal | 12 |
| Waiting on client | 5 |
| Open | 4 |
| Resolved | **0** |
| Stalled | 0 |

**Pending (non-resolved):** 21 · **Resolved:** 0  
**Client waiting:** 11 · **Needs human review:** 19 / 21

Coverage gap is expected: later classification batches disabled thread analysis to clear Groq rate limits.

---

## 6. Processing integrity checklist

| Rule | Status |
|---|---|
| All 177 emails have a current classification | Pass |
| No email has multiple current classifications | Pass |
| No email left in AI `pending`/`processing` | Pass |
| Human corrections preserved | Pass (1 current + audit trail) |
| Superseded records retained for history | Pass (3 classification, 21 action, 2 thread) |
| All audited rows belong to the org | Pass |
| Ingestion status advanced to `processed` | **Fail / gap** — all 177 remain `received` |
| Failed job history cleaned | N/A — 61 failed jobs remain as history (acceptable) |

**Model mix (current):** 176 Groq AI rows · 1 `human-correction` (provider still recorded as `groq`).

**Operational flags (current classifications):**
| Flag | Count | % |
|---|---:|---:|
| Response required | 168 | 94.9% |
| Action required | 168 | 94.9% |
| Client waiting | 38 | 21.5% |
| Follow-up required | 33 | 18.6% |
| Deadline detected | 3 | 1.7% |
| Commitment detected | 13 | 7.3% |

---

## Data quality concerns

1. **Review queue is saturated (85.9%).** With max confidence 0.90 and threshold 0.90, almost everything needs review. The queue is not actionable without further sorting (priority × confidence × category).
2. **Response/action flags look over-fired (94.9%).** Likely reduces signal for “what needs a reply today.”
3. **Thread intelligence only 27.3% complete.** No resolved threads; most analyzed threads still waiting on internal.
4. **Action items lack ownership (58.7%)** and all remain `open`. Three same-email duplicate titles indicate extraction dedupe gaps.
5. **Only 1 escalation** in 177 emails may be under-calling true escalations, or the inbox genuinely rarely escalates — needs spot-check of high-priority frustrated bug reports.
6. **Ingestion status never moved to `processed`** after AI success — status semantics are incomplete for ops monitoring.
7. **Historical failed jobs (61)** show rate-limit / provider pressure during the batch campaign; final email coverage recovered, but job table is noisy.

---

## Recommended corrections (manual / product — not applied)

1. **Triage first:** critical/high + `requires_human_review` (51 emails), especially the single escalation and 3 critical bugs.
2. **Spot-check low-confidence band (75)** and the 73 ≤0.35 review rows for category drift (requirement vs bug vs general).
3. **Deduplicate action items** on `(email_id, lower(title))` before exposing a work queue; assign owners for the 37 unowned items.
4. **Backfill thread intelligence** for the remaining 56 conversations in a separate, rate-limited pass (do not reclassify emails).
5. **Calibrate review threshold / confidence** — either raise model calibration or lower the review threshold slightly so “needs review” is selective, not default.
6. **Audit response_required / action_required prompting** — aim for fewer true positives on FYI/general communication.
7. **Optionally update ingestion_status → `processed`** when a current classification exists (schema/behavior change; out of scope for this audit).

---

## Summary

Email classification for the prototype corpus is **complete and consistent** (177/177, unique current rows, org-scoped, human correction preserved). Quality risk is concentrated in **over-broad review flags**, **incomplete thread intelligence**, and **unowned / duplicate action items** — not in missing classifications.
