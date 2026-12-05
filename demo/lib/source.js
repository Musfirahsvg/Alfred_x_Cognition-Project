// Data sources for the demo UI. "live" talks to the FastAPI backend at NEXT_PUBLIC_API_URL;
// "replay" plays back the recorded flow in /demo.json with no backend.

export const API_URL = (process.env.NEXT_PUBLIC_API_URL || "").replace(/\/$/, "");

async function request(path, options = {}, apiKey = "") {
  const res = await fetch(`${API_URL}${path}`, {
    ...options,
    headers: { "Content-Type": "application/json", ...(apiKey ? { "X-API-Key": apiKey } : {}), ...(options.headers || {}) },
  });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(body.detail || `${res.status} ${res.statusText}`);
  return body;
}

// The accountant API key is typed in by the user and kept in sessionStorage; it is never baked into the build.
export function liveSource(apiKey = "") {
  const call = (path, options) => request(path, options, apiKey);
  return {
    mode: "live",
    ingest: () => call("/ingest", { method: "POST" }),
    gaps: () => call("/gaps"),
    draft: () => call("/questions/draft", { method: "POST" }),
    questions: () => call("/questions"),
    approve: (id, by) => call(`/questions/${id}/approve`, { method: "POST", body: JSON.stringify({ approved_by: by }) }),
    review: () => call("/review"),
    resolve: (id, by, decision) =>
      call(`/review/${id}/resolve`, { method: "POST", body: JSON.stringify({ resolved_by: by, decision }) }),
    simulateReply: (questionId, text, channel = "text") =>
      call("/webhook/reply", { method: "POST", body: JSON.stringify({ question_id: questionId, text, channel }) }),
    scriptedReply: () => null,
  };
}

const AGENT_ACTORS = new Set(["", "agent", "alfred", "ai", "bot", "system", "llm", "auto", "n8n"]);

export function replaySource(demo) {
  const state = { ingested: false, questions: [], replies: [], gaps: [] };
  const clone = (x) => JSON.parse(JSON.stringify(x));
  const gapStatus = { cleared: "cleared", waiting: "waiting", held: "held" };
  const setGap = (txnId, status) => {
    const g = state.gaps.find((g) => g.transaction.id === txnId);
    if (g) g.status = status;
  };
  // Recorded replies are keyed by the original question id; follow-ups (q_x_2) reuse them in order.
  const nextRecorded = (questionId) => {
    const baseId = questionId.replace(/_\d+$/, "");
    const q = state.questions.find((q) => q.id === questionId);
    const played = state.replies.filter((r) => r.transaction_id === q?.transaction_id).length;
    const recorded = demo.replies.filter((r) => r.question_id === baseId);
    if (recorded[played]) return recorded[played];
    // Follow-ups after a rejected reply have no recording; the client simply sends the receipt.
    if (q && q.id !== baseId && recorded.length)
      return { ...recorded[0], status: "cleared", money_change: false, channel: "text",
        text: "Sorry for the confusion, here's the receipt, attached.", reason: "Client confirmed / sent receipt" };
    return null;
  };
  const requireHuman = (actor) => {
    if (AGENT_ACTORS.has((actor || "").trim().toLowerCase())) throw new Error("Only a human accountant can approve");
  };
  return {
    mode: "replay",
    async ingest() {
      Object.assign(state, { ingested: true, questions: [], replies: [], gaps: clone(demo.gaps) });
      return demo.ingest;
    },
    async gaps() {
      return state.gaps.filter((g) => g.status !== "cleared");
    },
    async draft() {
      if (!state.ingested) return [];
      const drafted = [];
      for (const gap of state.gaps) {
        const txnId = gap.transaction.id;
        const previous = state.questions.filter((q) => q.transaction_id === txnId);
        const recorded = demo.questions.find((q) => q.transaction_id === txnId);
        if (gap.status !== "open" || !recorded || previous.some((q) => q.status !== "answered")) continue;
        const q = clone(recorded);
        if (previous.length) {
          q.id = `${recorded.id}_${previous.length + 1}`;
          q.text = `Thanks, just to double-check: ${recorded.text}`;
        }
        state.questions.push(q);
        drafted.push(q);
      }
      return drafted;
    },
    async questions() {
      return state.questions;
    },
    async approve(id, by) {
      requireHuman(by);
      const q = state.questions.find((q) => q.id === id);
      if (!q || q.status !== "draft") throw new Error(`Question ${id} is not a draft`);
      Object.assign(q, { status: "approved", approved_by: by.trim() });
      setGap(q.transaction_id, "asked");
      return q;
    },
    async review() {
      const latest = Object.values(Object.fromEntries(state.replies.map((r) => [r.question_id, r])));
      return {
        questions_to_approve: state.questions.filter((q) => q.status === "draft"),
        held: state.replies.filter((r) => r.status === "held" && !r.resolution),
        waiting: latest.filter((r) => r.status === "waiting"),
        cleared: latest.filter((r) => r.status === "cleared"),
      };
    },
    async resolve(id, by, decision) {
      requireHuman(by);
      const r = state.replies.find((r) => r.id === id);
      Object.assign(r, { resolution: decision, resolved_by: by.trim() });
      setGap(r.transaction_id, decision === "accepted" ? "cleared" : "open");
      return r;
    },
    async simulateReply(questionId) {
      const recorded = nextRecorded(questionId);
      const q = state.questions.find((q) => q.id === questionId);
      if (!recorded || !q || q.status === "draft") throw new Error("No recorded reply for an approved question");
      q.status = "answered";
      const reply = { ...clone(recorded), id: `r_${String(state.replies.length + 1).padStart(4, "0")}`, question_id: q.id };
      state.replies.push(reply);
      setGap(q.transaction_id, gapStatus[reply.status]);
      return reply;
    },
    scriptedReply: (questionId) => nextRecorded(questionId),
  };
}
