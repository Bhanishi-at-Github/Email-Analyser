# AI Email Intelligence Prototype

Internal prototype that syncs a Zoho company mailbox over IMAP, stores mail in PostgreSQL, and prepares for AI classification / dashboard review.

## Assumptions
- Company mailbox such as `bhanishi.sharma@certaintyinfotech.com` (Zoho)
- Local macOS development (no Docker)
- Historical backfill from **2026-09-01**
- Email sending disabled

## Prerequisites (macOS)
```bash
brew install python@3.14 postgresql@16
brew services start postgresql@16
export PATH="/opt/homebrew/opt/postgresql@16/bin:$PATH"

createuser -s emailapp 2>/dev/null || true
psql postgres -c "ALTER USER emailapp WITH PASSWORD 'emailapp_local_password';"
createdb -O emailapp email_intelligence 2>/dev/null || true
```

## Setup
```bash
cp .env.example .env
# set IMAP_PASSWORD and confirm IMAP_* values

cd backend
python3.14 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Migrations
```bash
cd backend
source .venv/bin/activate
export PATH="/opt/homebrew/opt/postgresql@16/bin:$PATH"
export DATABASE_URL=postgresql+psycopg://emailapp:emailapp_local_password@localhost:5432/email_intelligence
alembic upgrade head
```

## Start API
```bash
cd backend
source .venv/bin/activate
export DATABASE_URL=postgresql+psycopg://emailapp:emailapp_local_password@localhost:5432/email_intelligence
uvicorn app.main:app --reload --port 8000
```

## Phase 2: Zoho backfill + sync

1. Create organization + mailbox (note returned IDs):
```bash
curl -s -X POST http://localhost:8000/api/v1/organizations \
  -H 'Content-Type: application/json' \
  -d '{"name":"Certainty Infotech"}'

curl -s -X POST http://localhost:8000/api/v1/mailboxes \
  -H 'Content-Type: application/json' \
  -H "X-Organization-Id: ORG_ID" \
  -d '{"mailbox_address":"bhanishi.sharma@certaintyinfotech.com","display_name":"Zoho Inbox","mailbox_type":"user"}'
```

2. Start historical backfill (INBOX, SINCE 2026-09-01, UIDs < initial UIDNEXT, batch 50):
```bash
curl -s -X POST http://localhost:8000/api/integrations/zoho/backfill \
  -H 'Content-Type: application/json' \
  -H "X-Organization-Id: ORG_ID" \
  -d '{"mailbox_id":"MAILBOX_ID"}'
```

3. Check status:
```bash
curl -s "http://localhost:8000/api/integrations/zoho/backfill/status?mailbox_id=MAILBOX_ID" \
  -H "X-Organization-Id: ORG_ID"
```

4. After `backfill_completed=true`, run incremental sync (batch 20):
```bash
curl -s -X POST http://localhost:8000/api/integrations/zoho/sync \
  -H 'Content-Type: application/json' \
  -H "X-Organization-Id: ORG_ID" \
  -d '{"mailbox_id":"MAILBOX_ID"}'
```

5. Browse imported mail:
```bash
curl -s "http://localhost:8000/api/emails" -H "X-Organization-Id: ORG_ID"
curl -s "http://localhost:8000/api/emails/EMAIL_ID" -H "X-Organization-Id: ORG_ID"
curl -s "http://localhost:8000/api/threads/THREAD_ID" -H "X-Organization-Id: ORG_ID"
```

Backfill is resumable: re-posting `/backfill` continues from `last_backfill_uid`. Concurrent duplicate jobs are rejected.

## Tests
```bash
cd backend
source .venv/bin/activate
pytest -q
```

## Phase 3: AI classification

Uses a pluggable AI provider (`AI_PROVIDER=mock|groq|openai`). Missing API keys fall back to the deterministic mock provider.

### Configure Groq (recommended)
```bash
pip install -r requirements.txt   # includes groq==1.7.0

# merge keys from .env.groq.example into .env (do not commit the key)
AI_PROVIDER=groq
GROQ_API_KEY=gsk_...
GROQ_BASE_URL=https://api.groq.com
GROQ_MODEL=openai/gpt-oss-20b
AI_TIMEOUT=45
AI_MAX_RETRIES=3
AI_TEMPERATURE=0.1
```

Health checks (no email content, no API key in response):
```bash
curl -s http://localhost:8000/health
curl -s http://localhost:8000/health/ai
```

### Configure OpenAI (optional)
```bash
AI_PROVIDER=openai
OPENAI_API_KEY=sk-...
OPENAI_MODEL=gpt-4o-mini
```

Restart the API after changing env vars.

### Batch classify imported emails (safe defaults)
Defaults: **unclassified only**, `limit` = `AI_BATCH_SIZE` (25), sequential with delay. Does **not** auto-run all 177.

```bash
ORG_ID=fa027c0d-9b3a-493d-a2d1-57340d1d6693
MAILBOX_ID=ab752074-4695-4cfc-bd9c-566ae482f05d

# start a small batch
curl -s -X POST http://localhost:8000/api/ai/classify/batch \
  -H "Content-Type: application/json" \
  -H "X-Organization-Id: $ORG_ID" \
  -d "{\"mailbox_id\":\"$MAILBOX_ID\",\"force\":false,\"only_unclassified\":true,\"limit\":25,\"extract_action_items\":true,\"analyze_threads\":true}"

# status / summary / resume / retry failed
curl -s "http://localhost:8000/api/ai/classify/batch/BATCH_ID" -H "X-Organization-Id: $ORG_ID"
curl -s "http://localhost:8000/api/ai/classify/batch/BATCH_ID/summary" -H "X-Organization-Id: $ORG_ID"
curl -s -X POST "http://localhost:8000/api/ai/classify/batch/BATCH_ID/resume" -H "X-Organization-Id: $ORG_ID"
curl -s -X POST "http://localhost:8000/api/ai/classify/batch/BATCH_ID/retry-failed" \
  -H "Content-Type: application/json" -H "X-Organization-Id: $ORG_ID" -d '{}'
```


### Other AI endpoints
```bash
# single email
curl -s -X POST http://localhost:8000/api/ai/classify/EMAIL_ID \
  -H "Content-Type: application/json" \
  -H "X-Organization-Id: $ORG_ID" \
  -d '{"force":false}'

# generate thread intelligence (creates record if missing; force regenerates)
curl -s -X POST http://localhost:8000/api/ai/classify/thread/THREAD_ID \
  -H "Content-Type: application/json" \
  -H "X-Organization-Id: $ORG_ID" \
  -d '{"force":false}'

# fetch existing thread intelligence (does not classify; 409 if not generated yet)
curl -s "http://localhost:8000/api/ai/threads/THREAD_ID" -H "X-Organization-Id: $ORG_ID"

# list classifications / action items
curl -s "http://localhost:8000/api/ai/classifications?limit=25" -H "X-Organization-Id: $ORG_ID"
curl -s "http://localhost:8000/api/ai/action-items?status=open" -H "X-Organization-Id: $ORG_ID"
```


Re-running batch with `force=false` skips emails that already have a current classification for the same provider/model/prompt version.

## Notes
- IMAP uses `BODY.PEEK[]` and readonly SELECT — messages are never marked read/modified.
- Idempotency key: `(mailbox_id, folder_name, uid_validity, external_uid)`.
- UIDVALIDITY changes set sync status to `needs_reset` and refuse further UID-based sync.
- Scheduled 5-minute polling is not enabled yet (manual `/sync` only).
- Email sending remains disabled.
# Email-Analyser
