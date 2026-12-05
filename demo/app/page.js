"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { API_URL, liveSource, replaySource } from "@/lib/source";
import { Alert, Check, Clock, Message, Mic, Play, Radio, Receipt, Send, Shield, Sparkles, Upload, X } from "./icons";

const money = (n) => `£${Math.abs(n).toLocaleString("en-GB", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
const shortDate = (iso) => new Date(`${iso}T00:00:00`).toLocaleDateString("en-GB", { day: "numeric", month: "short" });
const initials = (s) =>
  s
    .replace(/[^A-Za-z ]/g, " ")
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((w) => w[0])
    .join("")
    .toUpperCase();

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
  const [apiKey, setApiKey] = useState("");
  const [data, setData] = useState({ gaps: [], questions: [], review: null, ingest: null });
  const [drafts, setDrafts] = useState({});
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    setMode(initialMode());
    setApiKey(sessionStorage.getItem("alfred_api_key") || "");
  }, []);
  const saveKey = (value) => {
    setApiKey(value);
    sessionStorage.setItem("alfred_api_key", value);
  };
  useEffect(() => {
    fetch("/demo.json").then((r) => r.json()).then(setDemo).catch(() => setError("Could not load demo.json"));
  }, []);

  const source = useMemo(() => {
    if (mode === "live") return liveSource(apiKey);
    if (mode === "replay" && demo) return replaySource(demo);
    return null;
  }, [mode, demo, apiKey]);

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
  const review = data.review || { questions_to_approve: [], held: [], waiting: [], cleared: [] };
  const atRisk = data.gaps.reduce((sum, g) => sum + Math.abs(g.transaction.amount), 0);
  const maxScore = Math.max(1, ...data.gaps.map((g) => g.risk_score));
  const steps = [
    { n: 1, title: "Ingest", text: "Bank feed + receipt OCR", done: !!data.ingest || data.gaps.length > 0 },
    { n: 2, title: "Draft", text: "Guess-first questions", done: data.questions.length > 0 },
    { n: 3, title: "Approve", text: "Fiona signs off", done: data.questions.some((q) => q.status !== "draft") },
    { n: 4, title: "Review", text: "Replies triaged", done: review.held.length + review.waiting.length + review.cleared.length > 0 },
  ];

  return (
    <>
      <nav className="nav">
        <div className="brand">
          <span className="logo">A</span>
          <span>
            <strong>Alfred</strong>
            <span className="brand-sub">× Cognition</span>
          </span>
        </div>
        <div className="nav-right">
          <div className="segmented" role="group" aria-label="Data source">
            <button className={mode === "replay" ? "on" : ""} onClick={() => setMode("replay")}>
              <Play size={13} /> Replay
            </button>
            <button
              className={mode === "live" ? "on" : ""}
              onClick={() => setMode("live")}
              disabled={!API_URL}
              title={API_URL || "Set NEXT_PUBLIC_API_URL to enable live mode"}
            >
              <Radio size={13} /> Live
            </button>
          </div>
          {mode === "live" && (
            <input
              className="key-input"
              type="password"
              placeholder="Accountant API key"
              value={apiKey}
              onChange={(e) => saveKey(e.target.value)}
              aria-label="Accountant API key"
            />
          )}
          <label className="approver" title="Name recorded on approvals">
            <span className="avatar">{initials(approver || "?") || "?"}</span>
            <input value={approver} onChange={(e) => setApprover(e.target.value)} aria-label="Approver" />
          </label>
        </div>
      </nav>

      <main>
        <section className="hero">
          <div>
            <span className="eyebrow">{mode === "live" ? `Live · ${API_URL}` : "Replay · recorded run, no backend"}</span>
            <h1>Missing receipts, chased politely.</h1>
            <p>
              Alfred matches receipts to the bank feed, ranks what’s missing by VAT risk and drafts a friendly
              guess-first question for each gap. Nothing goes out until an accountant approves it.
            </p>
          </div>
          <div className="guardrail">
            <Shield size={22} />
            <div>
              <strong>Human in the loop</strong>
              <span>The agent never approves a money change. Bank-detail changes are always held.</span>
            </div>
          </div>
        </section>

        {error && (
          <div className="toast" role="alert">
            <Alert /> <span>{error}</span>
            <button className="icon-btn" onClick={() => setError("")} aria-label="Dismiss">
              <X size={14} />
            </button>
          </div>
        )}

        <ol className="stepper">
          {steps.map((s) => (
            <li key={s.n} className={s.done ? "done" : ""}>
              <span className="step-dot">{s.done ? <Check size={14} /> : s.n}</span>
              <span>
                <strong>{s.title}</strong>
                <small>{s.text}</small>
              </span>
            </li>
          ))}
        </ol>

        <div className="actions">
          <button className="btn primary" disabled={busy || !source} onClick={ingest}>
            <Upload /> Ingest bank feed & receipts
          </button>
          <button className="btn" disabled={busy || !source || !data.gaps.length} onClick={() => run(() => source.draft())}>
            <Sparkles /> Draft questions
          </button>
          {busy && <span className="spinner" aria-label="Loading" />}
        </div>

        <section className="kpis">
          <Kpi label="Transactions" value={data.ingest?.transactions ?? "—"} />
          <Kpi
            label="Receipts matched"
            value={data.ingest ? `${data.ingest.matched}/${data.ingest.receipts}` : "—"}
            hint={data.ingest ? "amount · ±3 days · fuzzy merchant" : null}
          />
          <Kpi label="Open gaps" value={data.gaps.length} tone={data.gaps.length ? "warn" : ""} />
          <Kpi label="Unreceipted spend" value={data.gaps.length ? money(atRisk) : "—"} />
          <Kpi label="Needs Fiona" value={review.questions_to_approve.length + review.held.length} tone={review.held.length ? "danger" : ""} />
        </section>

        <section className="panel">
          <header className="panel-head">
            <h2>Gaps</h2>
            <span className="muted">Ranked by amount × VAT risk</span>
          </header>
          {data.gaps.length ? (
            <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Merchant</th>
                  <th>Date</th>
                  <th className="num">Amount</th>
                  <th>VAT risk</th>
                  <th>Priority</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {data.gaps.map((g) => (
                  <tr key={g.transaction.id}>
                    <td>
                      <div className="merchant">
                        <span className="m-avatar">{initials(g.transaction.description)}</span>
                        <span>
                          <strong>{g.transaction.description}</strong>
                          <small>{g.transaction.category || "uncategorised"}</small>
                        </span>
                      </div>
                    </td>
                    <td className="muted">{shortDate(g.transaction.date)}</td>
                    <td className="num strong">{money(g.transaction.amount)}</td>
                    <td>
                      <span className={`pill risk-${g.vat_risk}`}>
                        <i /> {g.vat_risk}
                      </span>
                    </td>
                    <td>
                      <div className="bar">
                        <span style={{ width: `${(g.risk_score / maxScore) * 100}%` }} />
                      </div>
                    </td>
                    <td>
                      <span className={`status s-${g.status}`}>{g.status}</span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            </div>
          ) : (
            <Empty icon={<Receipt size={22} />} text="Run ingest to match receipts and surface gaps." />
          )}
        </section>

        <section className="panel">
          <header className="panel-head">
            <h2>Questions</h2>
            <span className="muted">
              {review.questions_to_approve.length} awaiting approval · {data.questions.filter((q) => q.status !== "draft").length} approved
            </span>
          </header>
          {data.questions.length ? (
            <div className="q-grid">
              {data.questions.map((q, i) => {
                const superseded = data.questions.slice(i + 1).some((later) => later.transaction_id === q.transaction_id);
                const gap = data.gaps.find((g) => g.transaction.id === q.transaction_id);
                const channel = source?.scriptedReply(q.id)?.channel;
                return (
                  <article key={q.id} className={`q-card q-${q.status}`}>
                    <div className="q-top">
                      <span className="q-id">{q.id}</span>
                      {gap && <span className="muted">{money(gap.transaction.amount)}</span>}
                      <span className={`status s-${q.status}`}>{q.status}</span>
                    </div>
                    <span className="guess">
                      <Sparkles size={13} /> Our guess: {q.guess}
                    </span>
                    <p className="bubble">{q.text}</p>
                    {q.status === "draft" && (
                      <button className="btn primary block" disabled={busy} onClick={() => run(() => source.approve(q.id, approver))}>
                        <Check /> Approve & queue for sending
                      </button>
                    )}
                    {(q.status === "approved" || q.status === "sent" || (q.status === "answered" && gap?.status === "waiting" && !superseded)) && (
                      <div className="reply">
                        <span className="muted small">
                          {q.status === "answered" ? "Client said they’ll follow up" : `Approved by ${q.approved_by} · in n8n outbox`}
                        </span>
                        <div className="reply-row">
                          <span className="chan">{channel === "voice" ? <Mic size={14} /> : <Message size={14} />}</span>
                          <input
                            placeholder={mode === "replay" ? "No recorded reply" : "Client reply, as n8n would post it"}
                            value={replyText(q)}
                            readOnly={mode === "replay"}
                            onChange={(e) => setDrafts({ ...drafts, [q.id]: e.target.value })}
                          />
                          <button
                            className="btn"
                            disabled={busy || !replyText(q)}
                            onClick={() => run(() => source.simulateReply(q.id, replyText(q), channel))}
                          >
                            <Send /> Reply
                          </button>
                        </div>
                      </div>
                    )}
                    {q.status === "answered" && gap?.status !== "waiting" && (
                      <span className="muted small">Client replied · see review board</span>
                    )}
                  </article>
                );
              })}
            </div>
          ) : (
            <Empty icon={<Sparkles size={22} />} text="Draft questions once gaps are found." />
          )}
        </section>

        <section className="panel">
          <header className="panel-head">
            <h2>Fiona’s review queue</h2>
            <span className="muted">Client replies sorted by Alfred</span>
          </header>
          <div className="board">
            <Column tone="held" icon={<Alert size={15} />} title="Held — needs you" items={review.held}>
              {(r) => (
                <div className="row">
                  <button className="btn success" disabled={busy} onClick={() => run(() => source.resolve(r.id, approver, "accepted"))}>
                    <Check /> Accept
                  </button>
                  <button className="btn ghost" disabled={busy} onClick={() => run(() => source.resolve(r.id, approver, "rejected"))}>
                    <X /> Reject
                  </button>
                </div>
              )}
            </Column>
            <Column tone="waiting" icon={<Clock size={15} />} title="Waiting on client" items={review.waiting} />
            <Column tone="cleared" icon={<Check size={15} />} title="Cleared" items={review.cleared} />
          </div>
        </section>

        <footer className="foot">Alfred × Cognition · demo data only</footer>
      </main>
    </>
  );
}

function Kpi({ label, value, hint, tone = "" }) {
  return (
    <div className={`kpi ${tone}`}>
      <span className="kpi-label">{label}</span>
      <span className="kpi-value">{value}</span>
      {hint && <span className="kpi-hint">{hint}</span>}
    </div>
  );
}

function Empty({ icon, text }) {
  return (
    <div className="empty">
      <span>{icon}</span>
      <p>{text}</p>
    </div>
  );
}

function Column({ tone, icon, title, items, children }) {
  return (
    <div className={`col col-${tone}`}>
      <h3>
        {icon} {title} <span className="count">{items.length}</span>
      </h3>
      {items.map((r) => (
        <div key={r.id} className={`r-card ${r.money_change ? "money" : ""}`}>
          {r.money_change && (
            <div className="money-banner">
              <Shield size={14} /> Money change: human approval required
            </div>
          )}
          <div className="r-top">
            <span className="q-id">{r.question_id}</span>
            <span className="chan-tag">
              {r.channel === "voice" ? <Mic size={12} /> : <Message size={12} />} {r.channel}
            </span>
          </div>
          <p className="quote">“{r.text}”</p>
          <p className="muted small">{r.reason}</p>
          {children?.(r)}
        </div>
      ))}
      {!items.length && <p className="col-empty">Nothing here</p>}
    </div>
  );
}
