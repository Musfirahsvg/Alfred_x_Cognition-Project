# Alfred_x_Cognition-Project

Alfred finds bank transactions with no receipt, drafts a guess-first question for each one, and only sends it once the accountant (Fiona) approves it. It then sorts the client's reply into **cleared**, **waiting** or **held**.

| Path | What |
| --- | --- |
| [`api/`](api) | FastAPI backend: OCR, matching, gap ranking, LLM drafts, approvals, n8n webhooks |
| [`demo/`](demo) | Next.js UI. It has a **Replay** mode (recorded run in `public/demo.json`, no backend needed) and a **Live** mode (uses `NEXT_PUBLIC_API_URL`) |

## Hard rule: the agent never approves a money change

- Every approval (`/questions/{id}/approve`, `/review/{id}/resolve`) needs a human name. Agent names such as `agent`, `alfred`, `bot`, `system`, `n8n` or an empty name get **403**. See `api/app/guardrails.py`.
- A reply that mentions bank details (sort code, IBAN, new account, change of payee...) is **always `held`**, even when it also says "yes". Other money changes (refund, change the amount, transfer...) are held too.
- Accountant endpoints need `X-API-Key: $ACCOUNTANT_API_KEY`. n8n endpoints need `X-Webhook-Secret: $WEBHOOK_SECRET`. An accountant can also log a reply on `/webhook/reply` with their API key. When a variable is empty, its check is turned off, which is only meant for local dev.
- Drafts never appear in `/outbox`, so n8n cannot send them. Replies to questions that were never approved are rejected with 409.

The tests in `api/tests` check all of these rules.

## API

```bash
cd api
sudo apt-get install -y tesseract-ocr     # OCR engine used by pytesseract
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env                      # add OPENAI_API_KEY (optional)
uvicorn app.main:app --reload             # http://localhost:8000/docs
pytest
```

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/ingest` | Load `fixtures/transactions.csv` and OCR `fixtures/receipts/*`. A receipt matches a transaction when the amount is equal (±0.01), the date is within ±3 days and the merchant name is a fuzzy match (score ≥ 70). Calling it again resets all state. |
| GET | `/gaps` | Unmatched spend, ranked by `amount × VAT-risk weight`. Add `?include_cleared=true` to include cleared ones. |
| POST | `/questions/draft` | The LLM drafts a guess-first question for each open gap. If an accountant rejects a held reply, the next call drafts a follow-up question (`q_<txn>_2`). It uses an OpenAI-compatible client (`OPENAI_API_KEY`, `OPENAI_BASE_URL`, `LLM_MODEL`) and falls back to a template when no key is set. |
| GET | `/questions` | All questions. Filter with `?status=draft\|approved\|sent\|answered`. |
| POST | `/questions/{id}/approve` | Body `{"approved_by": "fiona"}`. Moves the question to the outbox. |
| GET | `/outbox` | Approved questions that n8n may send. |
| POST | `/questions/{id}/sent` | n8n confirms that it delivered the question. |
| POST | `/webhook/reply` | n8n posts a client reply here. It is classified as cleared / waiting / held. |
| GET | `/review` | Fiona's queue: drafts to approve, held replies, waiting replies and cleared replies. |
| POST | `/review/{reply_id}/resolve` | Body `{"resolved_by": "fiona", "decision": "accepted"\|"rejected"}`. |
| GET | `/health` | Liveness check. |

State is kept in memory, one process. It is a demo store, not a database.

## n8n webhook URLs

Replace `$API` with the deployed API URL (for example `https://alfred-api.onrender.com`). When `WEBHOOK_SECRET` is set, every n8n call below must send the header `X-Webhook-Secret: <WEBHOOK_SECRET>`.

| When | n8n node | Call |
| --- | --- | --- |
| Poll for approved questions to send (schedule trigger) | HTTP Request | `GET $API/outbox` |
| After sending a question by WhatsApp or email | HTTP Request | `POST $API/questions/{id}/sent` |
| A client reply arrives (text, or voice note transcribed by ElevenLabs) | HTTP Request | `POST $API/webhook/reply` |

`/webhook/reply` body:

```json
{ "question_id": "q_t007", "text": "Yes, it was the new MacBook. Receipt attached.", "channel": "voice", "sender": "+447700900000" }
```

Response: the stored reply with `status` (`cleared` / `waiting` / `held`), `reason` and `money_change`.

## Demo UI

```bash
cd demo
npm install
cp .env.example .env.local   # set NEXT_PUBLIC_API_URL, or leave it empty for replay mode only
npm run dev                  # http://localhost:3000  (?mode=replay or ?mode=live)
```

To regenerate `demo/public/demo.json` from the real API, run `cd api && python scripts/record_demo.py`.

## Deploy

- **API (Render):** `render.yaml` is a Blueprint for `api/Dockerfile`, which installs tesseract. Set `OPENAI_API_KEY` and `CORS_ORIGINS` (the Vercel URL). Render generates `WEBHOOK_SECRET` and `ACCOUNTANT_API_KEY`. Paste the API key into the demo's Live mode.
- **Web (Vercel):** set the project root to `demo` and set `NEXT_PUBLIC_API_URL` to the Render URL.

CI (`.github/workflows/ci.yml`) runs `pytest` (with tesseract installed) and `next build` on every PR.
