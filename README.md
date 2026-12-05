# Alfred_x_Cognition-Project

Receipt reconciliation with an accountant in the loop.

- `api/` — FastAPI backend: ingests bank transactions + receipt images, OCRs receipts, matches them,
  ranks the gaps, drafts guess-first questions for the client, and classifies client replies from n8n.
- `demo/` — Next.js frontend. **Live mode** calls the API at `NEXT_PUBLIC_API_URL`; **replay mode**
  replays recorded responses from `demo/demo.json` with no backend.

**Hard rule:** the agent never approves a money change itself. Question approval and resolving held
replies require a named accountant (`approved_by` / `resolved_by`); agent identities (`agent`,
`alfred`, `system`, `llm`, `n8n`, …) or empty values get `403`. Any reply about bank details is
always `held`, regardless of what the LLM says.

## API

```bash
cd api
sudo apt-get install tesseract-ocr     # OCR binary used by pytesseract
python -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
cp .env.example .env                    # optional: OPENAI_API_KEY etc.
.venv/bin/uvicorn app.main:app --reload # http://localhost:8000/docs
.venv/bin/python -m pytest -q
```

| Method | Path | What it does |
| --- | --- | --- |
| `POST` | `/ingest` | Loads `fixtures/transactions.csv` and OCRs `fixtures/receipts/*`. A receipt matches a transaction on amount (±£0.01), date (±3 days) and a fuzzy merchant name match (RapidFuzz, ≥80). |
| `GET` | `/gaps` | Unmatched transactions ranked by `amount × (1 + VAT-risk weight)`. VAT risk: `high` = VAT-rated and ≥ £250 (needs a full VAT invoice), `medium` = VAT-rated, `low` = zero-rated. |
| `POST` | `/questions/draft` | Drafts a guess-first question per gap (optional body `{"transaction_ids": [...]}`). Uses the OpenAI-compatible LLM if `OPENAI_API_KEY` is set, otherwise a template. Drafts are never sent. |
| `GET` | `/questions` | Lists questions (`?status=draft\|approved\|sent`). |
| `POST` | `/questions/{id}/approve` | Body `{"approved_by": "fiona"}`. Only now is the question sent (POSTed to `N8N_OUTBOUND_WEBHOOK_URL` if set). |
| `POST` | `/webhook/reply` | n8n posts client replies here. Classified `cleared` / `waiting` / `held`. |
| `GET` | `/review` | Fiona's queue: drafts awaiting approval, `held`, `waiting`, `cleared`. |
| `POST` | `/review/{id}/resolve` | Body `{"resolved_by": "fiona", "decision": "approve\|reject"}`. Human only. |
| `GET` | `/health` | Health check. |

Environment variables are documented in [`api/.env.example`](api/.env.example).

## n8n webhooks

Replace `https://<api-host>` with the deployed API URL (e.g. `https://alfred-api.onrender.com`).

| Direction | URL | Payload |
| --- | --- | --- |
| n8n → API: client reply (WhatsApp/email text, or a voice note already transcribed by ElevenLabs) | `POST https://<api-host>/webhook/reply` | `{"question_id": "Q001", "channel": "voice", "text": "<transcript>", "from": "+447…"}` (`transaction_id` may be sent instead of `question_id`) |
| n8n → API: start a run | `POST https://<api-host>/ingest`, then `POST https://<api-host>/questions/draft` | none |
| API → n8n: approved question to deliver | your n8n Webhook node URL, set as `N8N_OUTBOUND_WEBHOOK_URL` | the approved question JSON (`id`, `transaction_id`, `text`, `approved_by`, …) |

If `N8N_WEBHOOK_SECRET` is set, n8n must send it as the `X-Webhook-Secret` header on
`/webhook/reply`.

## Demo

```bash
cd demo
npm ci
NEXT_PUBLIC_API_URL=http://localhost:8000 npm run dev   # live mode
npm run dev                                             # replay mode only
```

Replay mode only allows the next recorded step, so the UI always matches the recording.
Regenerate `demo/demo.json` from the current API behaviour with `cd api && .venv/bin/python scripts/record_demo.py`.

## Deploy

- **API (Render):** `render.yaml` defines a Docker web service rooted at `api/` (the image installs
  tesseract). Create it via *New → Blueprint* and fill in the secret env vars. The same
  `api/Dockerfile` also works on Railway (set the service root to `api`).
- **Demo (Vercel):** set the project root to `demo` and add `NEXT_PUBLIC_API_URL=https://<api-host>`.
  The demo's *Simulate reply* form is off by default because anyone reaching it could forge client
  replies. To enable it, set `ENABLE_REPLY_SIMULATION=true` and, if the API has `N8N_WEBHOOK_SECRET`
  set (the Render blueprint generates one), the same `N8N_WEBHOOK_SECRET` on Vercel (server-side only).
