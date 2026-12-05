"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { API_URL, liveSource, replaySource } from "@/lib/source";

const money = (n) => `£${Math.abs(n).toLocaleString("en-GB", { minimumFractionDigits: 2 })}`;

function initialMode() {
  if (typeof window !== "undefined") {
    const param = new URLSearchParams(window.location.search).get("mode");
    if (param === "replay" || (param === "live" && API_URL)) return param;
  }
  return API_URL ? "live" : "replay";
}

export default function Home() {
  const [mode, setMode] = useState(null);
  const [demo, setDemo] = useState(null);
  const [approver, setApprover] = useState("fiona");
  const [data, setData] = useState({ gaps: [], questions: [], review: null, ingest: null });
  const [drafts, setDrafts] = useState({});
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => setMode(initialMode()), []);
  useEffect(() => {
    fetch("/demo.json").then((r) => r.json()).then(setDemo).catch(() => setError("Could not load demo.json"));
  }, []);

  const source = useMemo(() => {
    if (mode === "live") return liveSource();
    if (mode === "replay" && demo) return replaySource(demo);
    return null;
  }, [mode, demo]);

  const refresh = useCallback(async () => {
    if (!source) return;
    const [gaps, questions, review] = await Promise.all([source.gaps(), source.questions(), source.review()]);
    setData((d) => ({ ...d, gaps, questions, review }));
  }, [source]);

  const run = useCallback(
    async (fn) => {
      setBusy(true);
      setError("");
      try {
        await fn();
        await refresh();
      } catch (e) {
        setError(e.message);
      } finally {
        setBusy(false);
      }
    },
    [refresh],
  );

  useEffect(() => {
    setData({ gaps: [], questions: [], review: null, ingest: null });
    if (source) run(refresh);
  }, [source]); // eslint-disable-line react-hooks/exhaustive-deps

  const ingest = () =>
    run(async () => {
      const result = await source.ingest();
      setData((d) => ({ ...d, ingest: result }));
    });

  const replyText = (q) => drafts[q.id] ?? source?.scriptedReply(q.id)?.text ?? "";

  return (
    <main>
      <header>
        <div>
          <h1>Alfred — missing receipts</h1>
          <p className="muted">Nothing reaches a client until an accountant approves it. Money changes always wait for a human.</p>
        </div>
        <div className="controls">
          <div className="toggle" role="group" aria-label="Data source">
            <button className={mode === "replay" ? "on" : ""} onClick={() => setMode("replay")}>Replay</button>
            <button
              className={mode === "live" ? "on" : ""}
              onClick={() => setMode("live")}
              disabled={!API_URL}
              title={API_URL ? API_URL : "Set NEXT_PUBLIC_API_URL to enable live mode"}
            >
              Live
            </button>
          </div>
          <label>
            Approver <input value={approver} onChange={(e) => setApprover(e.target.value)} />
          </label>
        </div>
      </header>

      <p className="muted small">
        {mode === "live" ? `Live: ${API_URL}` : "Replay: recorded run from demo.json (no backend)"}
      </p>
      {error && <p className="error">{error}</p>}

      <section className="actions">
        <button disabled={busy || !source} onClick={ingest}>1. Ingest bank feed + receipts</button>
        <button disabled={busy || !source || !data.gaps.length} onClick={() => run(() => source.draft())}>
          2. Draft questions
        </button>
      </section>

      {data.ingest && (
        <p className="muted">
          {data.ingest.transactions} transactions, {data.ingest.receipts} receipts OCR’d, {data.ingest.matched} matched,{" "}
          {data.ingest.gaps} gaps.
        </p>
      )}

      <section>
        <h2>Gaps <span className="muted small">ranked by amount × VAT risk</span></h2>
        <table>
          <thead>
            <tr><th>Date</th><th>Transaction</th><th>Amount</th><th>VAT risk</th><th>Status</th></tr>
          </thead>
          <tbody>
            {data.gaps.map((g) => (
              <tr key={g.transaction.id}>
                <td>{g.transaction.date}</td>
                <td>{g.transaction.description}</td>
                <td>{money(g.transaction.amount)}</td>
                <td><span className={`pill ${g.vat_risk}`}>{g.vat_risk}</span></td>
                <td>{g.status}</td>
              </tr>
            ))}
            {!data.gaps.length && <tr><td colSpan={5} className="muted">Run ingest to find gaps.</td></tr>}
          </tbody>
        </table>
      </section>

      <section>
        <h2>Questions</h2>
        {data.questions.map((q) => (
          <div key={q.id} className="card">
            <div className="row">
              <strong>{q.id}</strong>
              <span className={`pill ${q.status}`}>{q.status}</span>
              {q.approved_by && <span className="muted small">approved by {q.approved_by}</span>}
            </div>
            <p>{q.text}</p>
            {q.status === "draft" && (
              <button disabled={busy} onClick={() => run(() => source.approve(q.id, approver))}>Approve & queue</button>
            )}
            {(q.status === "approved" || q.status === "sent") && (
              <div className="row">
                <input
                  className="grow"
                  placeholder={mode === "replay" ? "No recorded reply for this question" : "Client reply (as n8n would post it)"}
                  value={replyText(q)}
                  readOnly={mode === "replay"}
                  onChange={(e) => setDrafts({ ...drafts, [q.id]: e.target.value })}
                />
                <button
                  disabled={busy || !replyText(q)}
                  onClick={() => run(() => source.simulateReply(q.id, replyText(q), source.scriptedReply(q.id)?.channel))}
                >
                  Simulate client reply
                </button>
              </div>
            )}
          </div>
        ))}
        {!data.questions.length && <p className="muted">No questions drafted yet.</p>}
      </section>

      <section>
        <h2>Fiona’s review queue</h2>
        {data.review && (
          <div className="grid">
            <Column title="Held — needs you" items={data.review.held}>
              {(r) => (
                <div className="row">
                  <button disabled={busy} onClick={() => run(() => source.resolve(r.id, approver, "accepted"))}>Accept</button>
                  <button disabled={busy} onClick={() => run(() => source.resolve(r.id, approver, "rejected"))}>Reject</button>
                </div>
              )}
            </Column>
            <Column title="Waiting on client" items={data.review.waiting} />
            <Column title="Cleared" items={data.review.cleared} />
          </div>
        )}
      </section>
    </main>
  );
}

function Column({ title, items, children }) {
  return (
    <div>
      <h3>{title} <span className="muted small">({items.length})</span></h3>
      {items.map((r) => (
        <div key={r.id} className={`card ${r.money_change ? "danger" : ""}`}>
          <div className="row">
            <strong>{r.question_id}</strong>
            <span className="muted small">{r.channel}</span>
            {r.money_change && <span className="pill high">money change</span>}
          </div>
          <p>“{r.text}”</p>
          <p className="muted small">{r.reason}</p>
          {children?.(r)}
        </div>
      ))}
    </div>
  );
}
