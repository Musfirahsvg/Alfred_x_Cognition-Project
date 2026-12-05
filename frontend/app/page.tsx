import { useCallback, useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";
import { liveSource, replaySource } from "../lib/source";
import replay from "../lib/replay.json";
import type { Demo, Gap, Ingest, Mode, Question, Reply, Review } from "../lib/types";
import { Alert, Check, Clock, Message, Mic, Play, Radio, Receipt, Send, Shield, Sparkles, Upload, X } from "./icons";

const API_URL = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");
const money = (n: number) => `£${Math.abs(n).toLocaleString("en-GB", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
const shortDate = (iso: string) => new Date(`${iso}T00:00:00`).toLocaleDateString("en-GB", { day: "numeric", month: "short" });
const initials = (s: string) =>
  s
    .replace(/[^A-Za-z ]/g, " ")
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((w) => w[0])
    .join("")
    .toUpperCase();

function initialMode(): Mode {
  return API_URL && new URLSearchParams(window.location.search).get("mode") === "live" ? "live" : "replay";
}

interface Data {
  gaps: Gap[];
  questions: Question[];
  review: Review | null;
  ingest: Ingest | null;
}

const EMPTY_DATA: Data = { gaps: [], questions: [], review: null, ingest: null };
const errorMessage = (error: unknown) => error instanceof Error ? error.message : String(error);

export default function Home() {
  const [mode, setMode] = useState(initialMode);
  const [apiKey, setApiKey] = useState(() => sessionStorage.getItem("callback_api_key") || "");
  const [data, setData] = useState<Data>(EMPTY_DATA);
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [reviewed, setReviewed] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const saveKey = (value: string) => {
    setApiKey(value);
    sessionStorage.setItem("callback_api_key", value);
  };
  const playback = useMemo(() => replaySource(replay as Demo), []);
  const source = useMemo(() => mode === "live" ? liveSource(API_URL, apiKey) : playback, [mode, apiKey, playback]);
  const read = useCallback(async () => {
    const [gaps, questions, review] = await Promise.all([source.gaps(), source.questions(), source.review()]);
    return { gaps, questions, review };
  }, [source]);

  const run = async (fn?: () => Promise<unknown>, markReviewed = false) => {
    setBusy(true);
    setError("");
    try {
      await fn?.();
      const snapshot = await read();
      setData((d) => ({ ...d, ...snapshot }));
      if (markReviewed) setReviewed(true);
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  };

  useEffect(() => {
    let active = true;
    setData(EMPTY_DATA);
    setDrafts({});
    setReviewed(false);
    setError("");
    read().then((snapshot) => {
      if (active) setData({ ...EMPTY_DATA, ...snapshot });
    }).catch((error) => {
      if (active) setError(errorMessage(error));
    });
    return () => { active = false; };
  }, [read]);

  const ingest = () =>
    run(async () => {
      const result = await source.ingest();
      setData((d) => ({ ...d, ingest: result }));
      setDrafts({});
      setReviewed(false);
    });

  const replyText = (q: Question) => drafts[q.id] ?? source.scriptedReply(q.id)?.text ?? "";
  const review = data.review || { questions_to_approve: [], held: [], waiting: [], cleared: [] };
  const eligibleDraftIds = new Set(review.questions_to_approve.map((q) => q.id));
  const visibleQuestions = data.questions.filter((q) => q.status !== "draft" || eligibleDraftIds.has(q.id));
  const atRisk = data.gaps.reduce((sum, g) => sum + Math.abs(g.transaction.amount), 0);
  const maxScore = Math.max(1, ...data.gaps.map((g) => g.risk_score));
  const replied = data.questions.some((q) => q.status === "answered");
  const steps = [
    { title: "Ingest", text: "Bank feed + receipt OCR", href: "#ingest", done: !!data.ingest || data.gaps.length > 0 || data.questions.length > 0 },
    { title: "Draft", text: "Guess-first questions", href: "#ingest", done: data.questions.length > 0 },
    { title: "Approve", text: "Tom signs off", href: "#questions", done: data.questions.some((q) => q.status !== "draft") },
    { title: "Reply", text: "Client replies are triaged", href: "#questions", done: replied },
    { title: "Review", text: "Fiona checks the queue", href: "#review", done: replied && reviewed && !review.held.length },
  ];
  const currentStep = steps.findIndex((step) => !step.done);

  return (
    <>
      <nav className="nav">
        <div className="brand">
          <span className="logo">C</span>
          <span>
            <strong>Callback</strong>
            <span className="brand-sub">× Cognition</span>
          </span>
        </div>
        <div className="nav-right">
          <div className="segmented" role="group" aria-label="Data source">
            <button className={mode === "replay" ? "on" : ""} aria-pressed={mode === "replay"} disabled={busy} onClick={() => setMode("replay")}>
              <Play size={13} /> Replay demo
            </button>
            <button
              className={mode === "live" ? "on" : ""}
              onClick={() => setMode("live")}
              aria-pressed={mode === "live"}
              disabled={busy || !API_URL}
              title={API_URL || "Set VITE_API_URL to enable live mode"}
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
              disabled={busy}
              onChange={(e) => saveKey(e.target.value)}
              aria-label="Accountant API key"
            />
          )}
        </div>
      </nav>

      <main>
        <section className="hero">
          <div>
            <span className="eyebrow">{mode === "live" ? `Live · ${API_URL}` : "Replay · recorded run, no backend"}</span>
            <h1>Missing receipts, chased politely.</h1>
            <p>
              Callback matches receipts to the bank feed, ranks what’s missing by VAT risk and drafts a friendly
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

        <ul className="cast" aria-label="Cast of characters">
          <li><span className="avatar">C</span><span><strong>Callback</strong> · Receipt-chasing agent</span></li>
          <li><span className="avatar">T</span><span><strong>Tom</strong> · Accountant</span></li>
          <li><span className="avatar">CL</span><span><strong>Client</strong> · Sends receipts</span></li>
          <li><span className="avatar">F</span><span><strong>Fiona</strong> · Senior reviewer</span></li>
        </ul>

        {error && (
          <div className="toast" role="alert">
            <Alert /> <span>{error}</span>
            <button className="icon-btn" onClick={() => setError("")} aria-label="Dismiss">
              <X size={14} />
            </button>
          </div>
        )}

        <ol className="stepper">
          {steps.map((s, i) => (
            <li key={s.title} className={s.done ? "done" : ""}>
              <a href={s.href} aria-current={i === currentStep ? "step" : undefined}>
                <span className="step-dot">{s.done ? <Check size={14} /> : i + 1}</span>
                <span>
                  <strong>{s.title}</strong>
                  <small>{s.text}</small>
                </span>
              </a>
            </li>
          ))}
        </ol>

        <div className="actions" id="ingest">
          <button className="btn primary" disabled={busy} onClick={ingest}>
            <Upload /> Ingest bank feed & receipts
          </button>
          <button className="btn" disabled={busy || !data.gaps.length} onClick={() => run(() => source.draft())}>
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
          <Kpi label="Needs Fiona" value={review.held.length} tone={review.held.length ? "danger" : ""} />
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
                      <div className="bar" role="meter" aria-label="Priority score"
                        aria-valuemin={0} aria-valuemax={maxScore} aria-valuenow={g.risk_score}>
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

        <section className="panel" id="questions">
          <header className="panel-head">
            <h2>Questions</h2>
            <span className="muted">
              {review.questions_to_approve.length} awaiting approval · {data.questions.filter((q) => q.status !== "draft").length} approved
            </span>
          </header>
          {visibleQuestions.length ? (
            <div className="q-grid">
              {visibleQuestions.map((q, i) => {
                const superseded = visibleQuestions.slice(i + 1).some((later) => later.transaction_id === q.transaction_id);
                const gap = data.gaps.find((g) => g.transaction.id === q.transaction_id);
                const channel = source.scriptedReply(q.id)?.channel;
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
                      <button className="btn primary block" disabled={busy} onClick={() => run(() => source.approve(q.id, "Tom"))}>
                        <Check /> Approve as Tom & queue for sending
                      </button>
                    )}
                    {(q.status === "approved" || q.status === "sent" || (q.status === "answered" && gap?.status === "waiting" && !superseded)) && (
                      <div className="reply">
                        <span className="muted small">
                          {q.status === "answered" ? "Client said they’ll follow up" :
                            `Approved by ${q.approved_by} · ${q.status === "sent" ? "sent by n8n" : "queued for sending"}`}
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
                            onClick={() => run(async () => {
                              await source.simulateReply(q.id, replyText(q), channel);
                              if (mode === "live") setDrafts((previous) => ({ ...previous, [q.id]: "" }));
                              setReviewed(false);
                            })}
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

        <section className="panel" id="review">
          <header className="panel-head">
            <h2>Fiona’s review queue</h2>
            <button className="btn" disabled={busy} onClick={() => run(undefined, true)}>Refresh review queue</button>
          </header>
          <div className="board">
            <Column tone="held" icon={<Alert size={15} />} title="Held — needs you" items={review.held}>
              {(r) => (
                <div className="row">
                  <button className="btn success" disabled={busy} onClick={() => run(
                    () => source.resolve(r.id, "Fiona", "accepted"), true,
                  )}>
                    <Check /> Accept as Fiona
                  </button>
                  <button className="btn ghost" disabled={busy} onClick={() => run(
                    () => source.resolve(r.id, "Fiona", "rejected"), true,
                  )}>
                    <X /> Reject
                  </button>
                </div>
              )}
            </Column>
            <Column tone="waiting" icon={<Clock size={15} />} title="Waiting on client" items={review.waiting} />
            <Column tone="cleared" icon={<Check size={15} />} title="Cleared" items={review.cleared} />
          </div>
        </section>

        <footer className="foot">Callback × Cognition · fictional practice data only</footer>
      </main>
    </>
  );
}

function Kpi({ label, value, hint, tone = "" }: { label: string; value: string | number; hint?: string | null; tone?: string }) {
  return (
    <div className={`kpi ${tone}`}>
      <span className="kpi-label">{label}</span>
      <span className="kpi-value">{value}</span>
      {hint && <span className="kpi-hint">{hint}</span>}
    </div>
  );
}

function Empty({ icon, text }: { icon: ReactNode; text: string }) {
  return (
    <div className="empty">
      <span>{icon}</span>
      <p>{text}</p>
    </div>
  );
}

function Column({ tone, icon, title, items, children }: {
  tone: string; icon: ReactNode; title: string; items: Reply[]; children?: (reply: Reply) => ReactNode;
}) {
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
