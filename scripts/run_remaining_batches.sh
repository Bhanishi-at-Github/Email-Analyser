#!/usr/bin/env bash
# Process remaining unclassified emails in small batches with cooldown.
set -euo pipefail

ORG="${ORG_ID:-fa027c0d-9b3a-493d-a2d1-57340d1d6693}"
MAILBOX="${MAILBOX_ID:-ab752074-4695-4cfc-bd9c-566ae482f05d}"
API="${API_BASE:-http://127.0.0.1:8000}"
LOG="${BATCH_LOG:-/tmp/ai_batch_remaining.log}"
LIMIT="${BATCH_LIMIT:-10}"
COOLDOWN="${BATCH_COOLDOWN_SECONDS:-45}"
MAX_ROUNDS="${BATCH_MAX_ROUNDS:-20}"

echo "start $(date -u +%Y-%m-%dT%H:%M:%SZ)" | tee "$LOG"

for i in $(seq 1 "$MAX_ROUNDS"); do
  echo "=== round $i $(date -u +%Y-%m-%dT%H:%M:%SZ) ===" | tee -a "$LOG"
  RESP=$(curl -s -X POST "$API/api/ai/classify/batch" \
    -H "Content-Type: application/json" \
    -H "X-Organization-Id: $ORG" \
    -d "{\"mailbox_id\":\"$MAILBOX\",\"limit\":$LIMIT,\"only_unclassified\":true,\"extract_action_items\":false,\"analyze_threads\":false}")

  echo "$RESP" | python3 -c '
import json,sys
d=json.load(sys.stdin)
print({k:d.get(k) for k in ["id","status","completed_count","failed_count","skipped_count","pending_count"]})
print("targets", len(d.get("target_email_ids") or []))
' | tee -a "$LOG"

  BID=$(echo "$RESP" | python3 -c 'import json,sys; print(json.load(sys.stdin).get("id") or "")')
  TARGETS=$(echo "$RESP" | python3 -c 'import json,sys; print(len(json.load(sys.stdin).get("target_email_ids") or []))')

  if [[ -z "$BID" ]]; then
    echo "no batch id; stopping" | tee -a "$LOG"
    break
  fi
  if [[ "$TARGETS" == "0" ]]; then
    echo "no targets left" | tee -a "$LOG"
    break
  fi

  for _ in $(seq 1 120); do
    sleep 10
    ST=$(curl -s "$API/api/ai/classify/batch/$BID" -H "X-Organization-Id: $ORG")
    echo "$ST" | python3 -c '
import json,sys
d=json.load(sys.stdin)
print("poll", d.get("status"), "done", d.get("completed_count"), "fail", d.get("failed_count"), "pend", d.get("pending_count"), "proc", d.get("processing_count"))
sys.exit(0 if d.get("status") in ("completed","failed","cancelled") else 1)
' | tee -a "$LOG" && break
  done

  sleep "$COOLDOWN"
done

echo "finished $(date -u +%Y-%m-%dT%H:%M:%SZ)" | tee -a "$LOG"
