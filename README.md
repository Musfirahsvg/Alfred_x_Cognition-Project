# Callback

Callback is an **Agents in the Middle · Chase** hackathon prototype for chasing missing receipts. It matches the fictional practice’s receipts to bank transactions, has Tom approve guess-first questions, and holds risky or unclear client replies for Fiona. It does not move money or change payment details.

| Path | Contents |
| --- | --- |
| `frontend/` | React, TypeScript and Vite; Live and offline Replay demo modes |
| `backend/` | FastAPI, OCR, receipt matching, drafting, approval and review |
| `data/` | Fictional bank/card CSV and synthetic receipt images with OCR fallback text |

## Run locally

Python 3.10+ and Node.js 24 are required. Install Tesseract (e.g. `sudo apt-get install tesseract-ocr` on Ubuntu) to run OCR on images; when it is unavailable, the bundled fixture receipts fall back to their text files.

```sh
# From the repo root; leave uvicorn running in this terminal
cd backend
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
cp .env.example .env
uvicorn app.main:app --reload --port 8000
```

```sh
# From the repo root, in another terminal
cd frontend
npm ci
cp .env.example .env.local
npm run dev
```

Open http://localhost:5173. **Replay demo** is the default: ingest the fixtures, draft questions, approve as Tom, play the scripted client replies, then review them as Fiona. Replay ships with the app and works without the API, an LLM key, or external fonts. Select **Live** (or open `?mode=live`) to use FastAPI, and type the accountant key into the UI if configured. Use **Refresh review queue** after n8n sends a reply.

### Environment variables

| Scope | Variable | Purpose |
| --- | --- | --- |
| Backend | `OPENAI_API_KEY` | Optional OpenAI-compatible key. Without one, or on provider error, drafts use a deterministic guess-first template. |
| Backend | `OPENAI_BASE_URL`, `LLM_MODEL` | Optional OpenAI-compatible base URL and model (default `gpt-4o-mini`). |
| Backend | `ACCOUNTANT_API_KEY` | Required for any shared deployment. Enter at runtime in Live mode; do not bake it into the bundle. |
| Backend | `WEBHOOK_SECRET` | Required for any shared deployment. Sent only by trusted n8n workflows. |
| Backend | `CORS_ORIGINS` | Comma-separated frontend origins; use the exact deployed frontend origin on shared deployments. |
| Backend | `FIXTURES_DIR` | Optional override for the repo-root `data/` directory. |
| Backend | `MATCH_DATE_WINDOW_DAYS`, `MATCH_AMOUNT_TOLERANCE`, `MATCH_MERCHANT_MIN_SCORE` | Defaults: ±3 days, £0.01 and 70/100. |
| Frontend | `VITE_API_URL` | Public API base URL, e.g. `http://localhost:8000`. Omit it for a static, replay-only build. |

The FastAPI docs are at http://localhost:8000/docs. Live ingest starts a new run and resets the demo’s in-memory state; run one backend worker. This prototype uses a shared accountant credential rather than separate Tom/Fiona accounts. Never use real customer records or enable unprotected network access.

### n8n integration

Use the backend as `$API` and send `X-Webhook-Secret: $WEBHOOK_SECRET` on every n8n request. Keep the accountant key out of n8n. Drafts are never returned by the outbox.

| When | n8n HTTP request |
| --- | --- |
| Poll for Tom-approved questions | `GET $API/outbox` |
| Confirm successful delivery through your own n8n email/WhatsApp workflow | `POST $API/questions/{id}/sent` |
| A client message arrives (transcribe voice notes first) | `POST $API/webhook/reply` |

Keep the exact question ID returned by the API with the outbound message so replies can be correlated. IDs are scoped to the current ingest run; old IDs are invalid after re-ingest. Use one outbox consumer, and deduplicate deliveries in n8n by that ID.

```json
{
  "question_id": "<question ID returned by the API>",
  "text": "Yes, that was the laptop. Receipt attached.",
  "channel": "voice"
}
```

The reply webhook requires an approved question and returns `cleared`, `waiting` or `held` with a reason. It classifies text (including statements that proof was provided); it does not receive or verify attachments. Bank-detail changes, other money changes, and likely scams are held for Fiona. Marking a held item as reviewed does not perform any financial action.

## Tests, build and preview

- Backend: `cd backend && python -m pytest -q` in the activated environment.
- Frontend: `cd frontend && npm test && npm run build`. The production site is in `frontend/dist/`; run `npm run preview` in `frontend/` to serve it locally.
- Vercel or Netlify: use `frontend/` as the project root, `npm run build` as the build command and `dist` as the output directory (Node.js 24). Do not set `VITE_API_URL` for a replay-only preview.
- To regenerate the bundled replay from `data/`, run `python backend/scripts/record_demo.py` from the repo root with the backend environment activated.