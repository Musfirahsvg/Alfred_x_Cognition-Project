"""Record a replay of the API flow into demo/public/demo.json for the web demo's replay mode.

Run from /api:  python scripts/record_demo.py
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

OUT = Path(__file__).resolve().parents[2] / "demo" / "public" / "demo.json"

SCRIPTED_REPLIES = {
    "q_t007": [("voice", "Yes that's right, it was the new MacBook for the office. Receipt attached.")],
    "q_t010": [
        ("text", "Correct, that's the WeWork desk. I'll forward the invoice tomorrow."),
        ("text", "Here's the WeWork invoice, attached."),
    ],
    "q_t011": [("voice", "Yes. By the way Screwfix changed their bank details, can you update the sort code?")],
    "q_t006": [("text", "No, that one was personal fuel.")],
}


def main() -> None:
    c = TestClient(app)
    ingest = c.post("/ingest").json()
    gaps = c.get("/gaps").json()
    questions = c.post("/questions/draft").json()
    replies = []
    for qid, script in SCRIPTED_REPLIES.items():
        assert c.post(f"/questions/{qid}/approve", json={"approved_by": "fiona"}).status_code == 200
        for channel, text in script:
            replies.append(c.post("/webhook/reply", json={"question_id": qid, "text": text, "channel": channel}).json())
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"ingest": ingest, "gaps": gaps, "questions": questions, "replies": replies}, indent=2))
    print("wrote", OUT)


if __name__ == "__main__":
    main()
