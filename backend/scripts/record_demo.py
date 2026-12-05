"""Record a replay of the fixture-backed API flow without external services."""

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

OUT = Path(__file__).resolve().parents[2] / "frontend" / "lib" / "replay.json"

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
    for key in ("OPENAI_API_KEY", "WEBHOOK_SECRET", "ACCOUNTANT_API_KEY", "FIXTURES_DIR"):
        os.environ.pop(key, None)
    c = TestClient(app)
    ingest = c.post("/ingest").raise_for_status().json()
    gaps = c.get("/gaps").raise_for_status().json()
    questions = c.post("/questions/draft").raise_for_status().json()
    replies = []
    for qid, script in SCRIPTED_REPLIES.items():
        c.post(f"/questions/{qid}/approve", json={"approved_by": "tom"}).raise_for_status()
        for channel, text in script:
            replies.append(
                c.post("/webhook/reply", json={"question_id": qid, "text": text, "channel": channel})
                .raise_for_status()
                .json()
            )
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"ingest": ingest, "gaps": gaps, "questions": questions, "replies": replies}, indent=2))
    print("wrote", OUT)


if __name__ == "__main__":
    main()
