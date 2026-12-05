"use client";

import { useEffect, useMemo, useState } from "react";
import { API_URL, liveBackend, replayBackend, type Backend, type Mode } from "@/lib/backend";
import type { Gap, IngestResult, Question, ReplyIn, ReviewQueue } from "@/lib/types";

const gbp = (n: number) => `£${n.toLocaleString("en-GB", { minimumFractionDigits: 2 })}`;

export default function Home() {
  const [mode, setMode] = useState<Mode>(API_URL ? "live" : "replay");
  const [run, setRun] = useState(0);
  const backend = useMemo<Backend>(
    () => (mode === "live" ? liveBackend() : replayBackend()),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [mode, run],
  );

  const [ingest, setIngest] = useState<IngestResult | null>(null);
  const [gaps, setGaps] = useState<Gap[]>([]);
  const [questions, setQuestions] = useState<Question[]>([]);
  const [review, setReview] = useState<ReviewQueue | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [reply, setReply] = useState<ReplyIn>({ question_id: "", channel: "whatsapp", text: "" });
  const [simulationEnabled, setSimulationEnabled] = useState(false);
  useEffect(() => {
    if (mode !== "live") return;
    fetch("/api/simulate-reply")
      .then((r) => r.json())
      .then((d) => setSimulationEnabled(d.enabled === true))
      .catch(() => setSimulationEnabled(false));
  }, [mode]);

  function reset(next: Mode) {
    setMode(next);
    setRun((r) => r + 1);
    setIngest(null);
    setGaps([]);
    setQuestions([]);
    setReview(null);
    setError(null);
  }

  async function act(fn: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await fn();
      const [g, r] = await Promise.all([backend.gaps(), backend.review()]);
      setGaps(g);
      setReview(r);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  const doIngest = async () => {
    setIngest(await backend.ingest());
    setQuestions([]);
  };
  const doDraft = async () => setQuestions(await backend.draft());
  const doApprove = (id: string) => async () => {
    const q = await backend.approve(id, "fiona");
    setQuestions((qs) => qs.map((x) => (x.id === q.id ? q : x)));
  };
  const doReply = (body: ReplyIn) => async () => {
    await backend.reply(body);
  };
  const nextRecordedReply = backend
    .recordedReplies()
    .find((r) => backend.canRun("/webhook/reply", r));

  const approvedQuestions = questions.filter((q) => q.status !== "draft");
  const receiptFor = (tid: string) => {
    const m = ingest?.matches.find((x) => x.transaction_id === tid);
    return m ? ingest?.receipts.find((r) => r.id === m.receipt_id) : undefined;
  };

  return (
    <main>
      <header>
        <div>
          <h1>Alfred × Cognition</h1>
          <p className="muted">Receipt reconciliation with an accountant in the loop.</p>
        </div>
        <div className="mode">
          <button
            className={mode === "live" ? "on" : ""}
            disabled={!API_URL}
            title={API_URL ? API_URL : "Set NEXT_PUBLIC_API_URL to enable live mode"}
            onClick={() => reset("live")}
          >
            Live API
          </button>
          <button className={mode === "replay" ? "on" : ""} onClick={() => reset("replay")}>
            Replay (demo.json)
          </button>
        </div>
      </header>
      <p className="muted small">
        {mode === "live" ? `Calling ${API_URL}` : "Replaying recorded API responses from demo.json — no network calls."}
      </p>
      {error && <p className="error">{error}</p>}

      <section>
        <h2>1. Ingest</h2>
        <button disabled={busy} onClick={() => act(doIngest)}>
          POST /ingest
        </button>
        {ingest && (
          <p>
            {ingest.transactions} transactions, {ingest.receipts.length} receipts OCR&apos;d,{" "}
            {ingest.matches.length} matched, <b>{ingest.gaps} gaps</b>.
          </p>
        )}
      </section>

      {ingest && (
        <section>
          <h2>2. Gaps (ranked by amount × VAT risk)</h2>
          <table>
            <thead>
              <tr>
                <th>Txn</th>
                <th>Date</th>
                <th>Merchant</th>
                <th className="num">Amount</th>
                <th>VAT risk</th>
                <th className="num">VAT at risk</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {gaps.map((g) => (
                <tr key={g.transaction.id}>
                  <td>{g.transaction.id}</td>
                  <td>{g.transaction.date}</td>
                  <td>{g.transaction.description}</td>
                  <td className="num">{gbp(g.transaction.amount)}</td>
                  <td>
                    <span className={`pill ${g.vat_risk}`}>{g.vat_risk}</span>
                  </td>
                  <td className="num">{gbp(g.vat_at_risk)}</td>
                  <td>{g.status}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <details>
            <summary>Matched receipts ({ingest.matches.length})</summary>
            <ul>
              {ingest.matches.map((m) => {
                const r = receiptFor(m.transaction_id);
                return (
                  <li key={m.transaction_id}>
                    {m.transaction_id} ↔ {r?.file} ({r?.merchant}, {m.days_apart}d apart, name score{" "}
                    {Math.round(m.merchant_score)})
                  </li>
                );
              })}
            </ul>
          </details>
        </section>
      )}

      {ingest && (
        <section>
          <h2>3. Guess-first questions</h2>
          <button disabled={busy || !backend.canRun("/questions/draft")} onClick={() => act(doDraft)}>
            POST /questions/draft
          </button>
          <p className="muted small">Nothing is sent until Fiona approves it.</p>
          {questions.map((q) => (
            <div className="card" key={q.id}>
              <div className="row">
                <b>
                  {q.id} · {q.transaction_id}
                </b>
                <span className={`pill ${q.status}`}>{q.status}</span>
              </div>
              <p>{q.text}</p>
              {q.status === "draft" ? (
                <button
                  disabled={busy || !backend.canRun(`/questions/${q.id}/approve`)}
                  title={mode === "replay" ? "Replay only allows the next recorded step" : undefined}
                  onClick={() => act(doApprove(q.id))}
                >
                  Approve as Fiona
                </button>
              ) : (
                <p className="muted small">
                  Approved by {q.approved_by}
                  {gaps.find((g) => g.transaction.id === q.transaction_id)?.status === "send_failed" && (
                    <>
                      {" · delivery to n8n failed "}
                      <button disabled={busy} onClick={() => act(doApprove(q.id))}>
                        Retry delivery
                      </button>
                    </>
                  )}
                </p>
              )}
            </div>
          ))}
        </section>
      )}

      {approvedQuestions.length > 0 && (
        <section>
          <h2>4. Client replies (n8n → POST /webhook/reply)</h2>
          {mode === "replay" ? (
            <button
              disabled={busy || !nextRecordedReply}
              onClick={() => nextRecordedReply && act(doReply(nextRecordedReply))}
            >
              {nextRecordedReply
                ? `Play next recorded reply (${nextRecordedReply.question_id})`
                : "No recorded reply is next"}
            </button>
          ) : !simulationEnabled ? (
            <p className="muted small">
              Replies arrive from n8n. The Simulate reply form is off; set ENABLE_REPLY_SIMULATION=true on the demo to
              enable it.
            </p>
          ) : (
            <form
              onSubmit={(e) => {
                e.preventDefault();
                act(doReply(reply));
              }}
            >
              <select
                value={reply.question_id}
                onChange={(e) => setReply({ ...reply, question_id: e.target.value })}
                required
              >
                <option value="">Question…</option>
                {approvedQuestions.map((q) => (
                  <option key={q.id} value={q.id}>
                    {q.id} · {q.transaction_id}
                  </option>
                ))}
              </select>
              <select value={reply.channel} onChange={(e) => setReply({ ...reply, channel: e.target.value })}>
                <option value="whatsapp">WhatsApp</option>
                <option value="voice">Voice note (ElevenLabs transcript)</option>
                <option value="email">Email</option>
              </select>
              <input
                placeholder="Client reply text"
                value={reply.text}
                onChange={(e) => setReply({ ...reply, text: e.target.value })}
                required
              />
              <button disabled={busy}>Simulate reply</button>
            </form>
          )}
        </section>
      )}

      {review && (
        <section>
          <h2>5. Fiona&apos;s review queue (GET /review)</h2>
          <div className="grid">
            {(["held", "waiting", "cleared"] as const).map((k) => (
              <div key={k}>
                <h3>
                  <span className={`pill ${k}`}>{k}</span> {review[k].length}
                </h3>
                {review[k].map((r) => (
                  <div className="card" key={r.id}>
                    <div className="row">
                      <b>{r.transaction_id}</b>
                      <span className="muted small">{r.channel}</span>
                    </div>
                    <p>&ldquo;{r.text}&rdquo;</p>
                    <p className="muted small">
                      {r.reason}
                      {r.money_change && " · money change — only a human can approve"}
                    </p>
                  </div>
                ))}
              </div>
            ))}
          </div>
          <p className="muted small">{review.awaiting_approval.length} drafted question(s) awaiting approval.</p>
        </section>
      )}
    </main>
  );
}
