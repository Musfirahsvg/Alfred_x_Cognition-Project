"""Run the full flow against the API in-process and write ../demo/demo.json for replay mode.

    cd api && python scripts/record_demo.py
"""

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.pop("OPENAI_API_KEY", None)
os.environ.pop("N8N_OUTBOUND_WEBHOOK_URL", None)

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

OUT = Path(__file__).resolve().parents[2] / "demo" / "demo.json"

REPLIES = {
    "T005": ("voice", "Yes, that's the new Dell laptop for the studio. I'll forward the invoice now, it's attached."),
    "T007": ("whatsapp", "That's the WeWork desk. I'll dig the invoice out tomorrow."),
    "T010": ("voice", "Yes it's Adobe. Also, we've switched banks, please update our bank details to the new account."),
}


def main() -> None:
    c = TestClient(app)
    steps = []

    def call(method: str, path: str, body=None, label: str = ""):
        r = c.request(method, path, json=body)
        r.raise_for_status()
        steps.append({"label": label, "method": method, "path": path, "body": body, "response": r.json()})
        return r.json()

    def snapshot(when: str):
        call("GET", "/gaps", label=f"Gaps {when}")
        call("GET", "/review", label=f"Fiona's review queue {when}")

    call("POST", "/ingest", label="Ingest transactions + OCR receipts")
    snapshot("after ingest")
    drafts = call("POST", "/questions/draft", label="Draft guess-first questions")
    snapshot("after drafting")
    by_tx = {q["transaction_id"]: q for q in drafts}
    for tid in REPLIES:
        call("POST", f"/questions/{by_tx[tid]['id']}/approve", {"approved_by": "fiona"},
             label=f"Fiona approves question for {tid}")
        snapshot(f"after approving {tid}")
    for tid, (channel, text) in REPLIES.items():
        call("POST", "/webhook/reply", {"question_id": by_tx[tid]["id"], "channel": channel, "text": text},
             label=f"n8n posts client reply for {tid}")
        snapshot(f"after reply for {tid}")

    OUT.write_text(json.dumps({"steps": steps}, indent=2) + "\n")
    print(f"wrote {OUT} ({len(steps)} steps)")


if __name__ == "__main__":
    main()
