#!/usr/bin/env python3
"""Read-only Phase 5A AI processing audit against live PostgreSQL."""

from __future__ import annotations

import json
import os
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

ORG = "fa027c0d-9b3a-493d-a2d1-57340d1d6693"
ROOT = Path(__file__).resolve().parents[1]


def load_env() -> None:
    for line in (ROOT / ".env").read_text().splitlines():
        if "=" in line and not line.strip().startswith("#"):
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def pct(n: int, d: int) -> float:
    return round(100.0 * n / d, 1) if d else 0.0


def main() -> None:
    load_env()
    url = os.environ.get("DATABASE_URL") or os.environ.get("POSTGRES_DSN")
    if not url:
        raise SystemExit("DATABASE_URL missing")
    if url.startswith("postgresql+"):
        url = "postgresql://" + url.split("://", 1)[1]

    with psycopg.connect(url, row_factory=dict_row) as conn:
        cur = conn.cursor()

        cur.execute("SELECT count(*) AS n FROM emails")
        emails_total = cur.fetchone()["n"]
        cur.execute(
            "SELECT count(*) AS n FROM emails WHERE organization_id=%s", (ORG,)
        )
        emails_org = cur.fetchone()["n"]
        cur.execute(
            "SELECT count(*) AS n FROM emails WHERE organization_id<>%s", (ORG,)
        )
        emails_other_org = cur.fetchone()["n"]

        cur.execute(
            "SELECT count(DISTINCT email_id) AS n FROM email_classifications WHERE is_current"
        )
        classified_current = cur.fetchone()["n"]

        cur.execute(
            """
            SELECT count(*) AS n FROM (
              SELECT email_id FROM email_classifications
              WHERE is_current GROUP BY email_id HAVING count(*) > 1
            ) t
            """
        )
        multi_current = cur.fetchone()["n"]

        cur.execute(
            """
            SELECT count(*) AS n FROM emails e
            WHERE NOT EXISTS (
              SELECT 1 FROM email_classifications c
              WHERE c.email_id=e.id AND c.is_current
            )
            """
        )
        missing_current = cur.fetchone()["n"]

        cur.execute(
            """
            SELECT ingestion_status::text AS k, count(*) AS n
            FROM emails GROUP BY 1 ORDER BY 2 DESC
            """
        )
        ingestion = {r["k"]: r["n"] for r in cur.fetchall()}

        cur.execute(
            """
            SELECT status::text AS k, count(*) AS n
            FROM ai_processing_jobs GROUP BY 1 ORDER BY 2 DESC
            """
        )
        jobs = {r["k"]: r["n"] for r in cur.fetchall()}

        cur.execute(
            """
            SELECT count(*) AS n FROM ai_processing_jobs
            WHERE status IN ('pending','processing')
            """
        )
        jobs_open = cur.fetchone()["n"]
        cur.execute(
            "SELECT count(*) AS n FROM ai_processing_jobs WHERE status='failed'"
        )
        jobs_failed = cur.fetchone()["n"]

        cur.execute(
            """
            SELECT category::text AS category, count(*) AS n
            FROM email_classifications WHERE is_current
            GROUP BY 1 ORDER BY 2 DESC
            """
        )
        categories = cur.fetchall()

        cur.execute(
            """
            SELECT priority::text AS priority, count(*) AS n
            FROM email_classifications WHERE is_current
            GROUP BY 1 ORDER BY
              CASE priority::text
                WHEN 'critical' THEN 1 WHEN 'high' THEN 2
                WHEN 'medium' THEN 3 WHEN 'low' THEN 4 ELSE 5 END
            """
        )
        priorities = cur.fetchall()

        # Confidence bands used for this audit:
        # high >= 0.80, medium 0.50–0.79, low < 0.50
        cur.execute(
            """
            SELECT
              count(*) FILTER (WHERE confidence >= 0.80) AS high,
              count(*) FILTER (WHERE confidence >= 0.50 AND confidence < 0.80) AS medium,
              count(*) FILTER (WHERE confidence < 0.50) AS low,
              count(*) FILTER (WHERE requires_human_review) AS needs_review,
              count(*) FILTER (WHERE confidence < 0.90) AS below_review_threshold,
              avg(confidence)::float AS avg_conf,
              min(confidence)::float AS min_conf,
              max(confidence)::float AS max_conf,
              percentile_cont(0.5) WITHIN GROUP (ORDER BY confidence)::float AS p50
            FROM email_classifications WHERE is_current
            """
        )
        conf = cur.fetchone()

        cur.execute(
            """
            SELECT count(*) AS n
            FROM email_classifications c
            JOIN emails e ON e.id = c.email_id
            WHERE c.is_current
              AND length(trim(coalesce(e.body_text,''))) < 40
            """
        )
        short_body = cur.fetchone()["n"]

        cur.execute(
            """
            SELECT count(*) AS n
            FROM email_classifications c
            WHERE c.is_current AND c.confidence <= 0.35 AND c.requires_human_review
            """
        )
        low_conf_review = cur.fetchone()["n"]

        cur.execute(
            """
            SELECT e.subject,
                   length(trim(coalesce(e.body_text,''))) AS body_len,
                   c.category::text AS category,
                   c.confidence::float AS confidence,
                   c.requires_human_review
            FROM email_classifications c
            JOIN emails e ON e.id=c.email_id
            WHERE c.is_current AND length(trim(coalesce(e.body_text,''))) < 40
            ORDER BY body_len ASC
            LIMIT 12
            """
        )
        short_samples = cur.fetchall()

        cur.execute(
            """
            SELECT count(*) AS n FROM email_classifications
            WHERE is_current AND model_name = 'human-correction'
            """
        )
        human_current = cur.fetchone()["n"]
        cur.execute(
            "SELECT count(*) AS n FROM email_classifications WHERE model_name='human-correction'"
        )
        human_all = cur.fetchone()["n"]
        cur.execute("SELECT count(*) AS n FROM classification_corrections")
        correction_rows = cur.fetchone()["n"]

        cur.execute(
            "SELECT count(*) AS n FROM email_classifications WHERE NOT is_current"
        )
        superseded_cls = cur.fetchone()["n"]
        cur.execute("SELECT count(*) AS n FROM email_classifications")
        total_cls_rows = cur.fetchone()["n"]

        cur.execute(
            """
            SELECT count(*) AS n
            FROM email_classifications c
            JOIN emails e ON e.id = c.email_id
            WHERE e.organization_id <> %s
            """,
            (ORG,),
        )
        cls_wrong_org = cur.fetchone()["n"]

        cur.execute(
            """
            SELECT model_provider, model_name, prompt_version, count(*) AS n
            FROM email_classifications WHERE is_current
            GROUP BY 1,2,3 ORDER BY n DESC
            """
        )
        models = cur.fetchall()

        cur.execute(
            """
            SELECT sentiment::text AS sentiment, count(*) AS n
            FROM email_classifications WHERE is_current
            GROUP BY 1 ORDER BY 2 DESC
            """
        )
        sentiments = cur.fetchall()

        cur.execute(
            """
            SELECT
              count(*) FILTER (WHERE response_required) AS response_required,
              count(*) FILTER (WHERE action_required) AS action_required,
              count(*) FILTER (WHERE client_waiting) AS client_waiting,
              count(*) FILTER (WHERE follow_up_required) AS follow_up_required,
              count(*) FILTER (WHERE deadline_detected) AS deadline_detected,
              count(*) FILTER (WHERE commitment_detected) AS commitment_detected
            FROM email_classifications WHERE is_current
            """
        )
        flags = cur.fetchone()

        cur.execute(
            "SELECT count(*) AS n FROM ai_action_items WHERE is_current"
        )
        actions_current = cur.fetchone()["n"]
        cur.execute(
            "SELECT count(*) AS n FROM ai_action_items WHERE NOT is_current"
        )
        actions_superseded = cur.fetchone()["n"]

        cur.execute(
            """
            SELECT origin::text AS origin, count(*) AS n
            FROM ai_action_items WHERE is_current GROUP BY 1
            """
        )
        action_origins = {r["origin"]: r["n"] for r in cur.fetchall()}

        cur.execute(
            """
            SELECT priority::text AS priority, count(*) AS n
            FROM ai_action_items WHERE is_current
            GROUP BY 1 ORDER BY
              CASE priority::text
                WHEN 'critical' THEN 1 WHEN 'high' THEN 2
                WHEN 'medium' THEN 3 WHEN 'low' THEN 4 ELSE 5 END
            """
        )
        action_priorities = cur.fetchall()

        cur.execute(
            """
            SELECT status::text AS status, count(*) AS n
            FROM ai_action_items WHERE is_current GROUP BY 1 ORDER BY 2 DESC
            """
        )
        action_statuses = cur.fetchall()

        cur.execute(
            """
            SELECT count(*) AS n FROM ai_action_items
            WHERE is_current AND (assigned_owner IS NULL OR btrim(assigned_owner)='')
            """
        )
        actions_no_owner = cur.fetchone()["n"]

        cur.execute(
            """
            SELECT lower(btrim(title)) AS title, count(*) AS n
            FROM ai_action_items
            WHERE is_current AND organization_id=%s
            GROUP BY 1 HAVING count(*) > 1
            ORDER BY n DESC
            LIMIT 25
            """,
            (ORG,),
        )
        action_dups = cur.fetchall()

        cur.execute(
            """
            SELECT email_id::text AS email_id, lower(btrim(title)) AS title, count(*) AS n
            FROM ai_action_items
            WHERE is_current AND email_id IS NOT NULL
            GROUP BY 1,2 HAVING count(*) > 1
            ORDER BY n DESC
            LIMIT 25
            """
        )
        action_dups_same_email = cur.fetchall()

        cur.execute(
            "SELECT count(*) AS n FROM ai_action_items WHERE organization_id<>%s",
            (ORG,),
        )
        actions_wrong_org = cur.fetchone()["n"]

        cur.execute("SELECT count(*) AS n FROM email_conversations")
        conv_total = cur.fetchone()["n"]
        cur.execute(
            """
            SELECT count(DISTINCT conversation_id) AS n
            FROM emails WHERE conversation_id IS NOT NULL AND organization_id=%s
            """,
            (ORG,),
        )
        conv_with_emails = cur.fetchone()["n"]
        cur.execute(
            """
            SELECT count(DISTINCT conversation_id) AS n
            FROM thread_intelligence WHERE is_current
            """
        )
        conv_with_intel = cur.fetchone()["n"]
        cur.execute(
            """
            SELECT count(*) AS n FROM email_conversations ec
            WHERE NOT EXISTS (
              SELECT 1 FROM thread_intelligence ti
              WHERE ti.conversation_id = ec.id AND ti.is_current
            )
            """
        )
        conv_without_intel = cur.fetchone()["n"]
        cur.execute(
            "SELECT count(*) AS n FROM thread_intelligence WHERE NOT is_current"
        )
        intel_superseded = cur.fetchone()["n"]
        cur.execute(
            """
            SELECT conversation_status::text AS status, count(*) AS n
            FROM thread_intelligence WHERE is_current
            GROUP BY 1 ORDER BY 2 DESC
            """
        )
        conv_status = cur.fetchall()
        cur.execute(
            """
            SELECT
              count(*) FILTER (WHERE issue_resolved) AS resolved,
              count(*) FILTER (WHERE NOT issue_resolved) AS not_resolved,
              count(*) FILTER (WHERE client_waiting) AS client_waiting,
              count(*) FILTER (WHERE requires_human_review) AS needs_review
            FROM thread_intelligence WHERE is_current
            """
        )
        thread_flags = cur.fetchone()
        cur.execute(
            """
            SELECT count(*) AS n FROM (
              SELECT conversation_id FROM thread_intelligence
              WHERE is_current GROUP BY conversation_id HAVING count(*) > 1
            ) t
            """
        )
        multi_current_intel = cur.fetchone()["n"]
        cur.execute(
            "SELECT count(*) AS n FROM thread_intelligence WHERE organization_id<>%s",
            (ORG,),
        )
        intel_wrong_org = cur.fetchone()["n"]

        cur.execute(
            """
            SELECT status::text AS status, count(*) AS n,
                   coalesce(sum(completed_count),0) AS completed,
                   coalesce(sum(failed_count),0) AS failed
            FROM ai_batch_runs GROUP BY 1
            """
        )
        batches = cur.fetchall()

        cur.execute(
            """
            SELECT count(*) AS n FROM email_classifications
            WHERE is_current AND category='escalation' AND requires_human_review
            """
        )
        esc_review = cur.fetchone()["n"]
        cur.execute(
            """
            SELECT count(*) AS n FROM email_classifications
            WHERE is_current AND priority IN ('critical','high') AND requires_human_review
            """
        )
        high_pri_review = cur.fetchone()["n"]

        # Category x priority crosstab for quality notes
        cur.execute(
            """
            SELECT category::text, priority::text, count(*) AS n
            FROM email_classifications WHERE is_current
            GROUP BY 1,2 ORDER BY 1,2
            """
        )
        cat_pri = cur.fetchall()

        # Pending vs resolved conversation statuses
        pending_statuses = {
            "open",
            "waiting_on_client",
            "waiting_on_internal",
            "stalled",
        }
        pending_n = sum(
            r["n"] for r in conv_status if r["status"] in pending_statuses
        )
        resolved_n = sum(r["n"] for r in conv_status if r["status"] == "resolved")

    out = {
        "emails_total": emails_total,
        "emails_org": emails_org,
        "emails_other_org": emails_other_org,
        "classified_current": classified_current,
        "multi_current": multi_current,
        "missing_current": missing_current,
        "ingestion": ingestion,
        "jobs": jobs,
        "jobs_open": jobs_open,
        "jobs_failed": jobs_failed,
        "categories": categories,
        "priorities": priorities,
        "conf": conf,
        "short_body": short_body,
        "low_conf_review": low_conf_review,
        "short_samples": short_samples,
        "human_current": human_current,
        "human_all": human_all,
        "correction_rows": correction_rows,
        "superseded_cls": superseded_cls,
        "total_cls_rows": total_cls_rows,
        "cls_wrong_org": cls_wrong_org,
        "models": models,
        "sentiments": sentiments,
        "flags": flags,
        "actions_current": actions_current,
        "actions_superseded": actions_superseded,
        "action_origins": action_origins,
        "action_priorities": action_priorities,
        "action_statuses": action_statuses,
        "actions_no_owner": actions_no_owner,
        "action_dups": action_dups,
        "action_dups_same_email": action_dups_same_email,
        "actions_wrong_org": actions_wrong_org,
        "conv_total": conv_total,
        "conv_with_emails": conv_with_emails,
        "conv_with_intel": conv_with_intel,
        "conv_without_intel": conv_without_intel,
        "intel_superseded": intel_superseded,
        "conv_status": conv_status,
        "thread_flags": thread_flags,
        "multi_current_intel": multi_current_intel,
        "intel_wrong_org": intel_wrong_org,
        "batches": batches,
        "esc_review": esc_review,
        "high_pri_review": high_pri_review,
        "cat_pri": cat_pri,
        "pending_n": pending_n,
        "resolved_n": resolved_n,
        "pct": {
            "classified": pct(classified_current, emails_total),
            "categories": {
                r["category"]: {"n": r["n"], "pct": pct(r["n"], classified_current)}
                for r in categories
            },
            "priorities": {
                r["priority"]: {"n": r["n"], "pct": pct(r["n"], classified_current)}
                for r in priorities
            },
            "conf_high": pct(conf["high"], classified_current),
            "conf_medium": pct(conf["medium"], classified_current),
            "conf_low": pct(conf["low"], classified_current),
            "needs_review": pct(conf["needs_review"], classified_current),
            "short_body": pct(short_body, classified_current),
            "actions_no_owner": pct(actions_no_owner, actions_current)
            if actions_current
            else 0.0,
            "thread_coverage": pct(conv_with_intel, conv_total) if conv_total else 0.0,
        },
    }

    Path("/tmp/phase5a_audit.json").write_text(
        json.dumps(out, indent=2, default=str)
    )
    print(json.dumps(out, indent=2, default=str))


if __name__ == "__main__":
    main()
