// Data sources for the demo UI. "live" talks to the FastAPI backend at NEXT_PUBLIC_API_URL;
// "replay" plays back the recorded flow in /demo.json with no backend.

export const API_URL = (process.env.NEXT_PUBLIC_API_URL || "").replace(/\/$/, "");

async function call(path, options = {}) {
  const res = await fetch(`${API_URL}${path}`, {
    ...options,
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
  });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(body.detail || `${res.status} ${res.statusText}`);
  return body;
}

export function liveSource() {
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
  const state = { ingested: false, drafted: false, questions: [], replies: [], gaps: [] };
  const clone = (x) => JSON.parse(JSON.stringify(x));
  const gapStatus = { cleared: "cleared", waiting: "waiting", held: "held" };
  const setGap = (txnId, status) => {
    const g = state.gaps.find((g) => g.transaction.id === txnId);
    if (g) g.status = status;
  };
  const requireHuman = (actor) => {
    if (AGENT_ACTORS.has((actor || "").trim().toLowerCase())) throw new Error("Only a human accountant can approve");
  };
  return {
    mode: "replay",
    async ingest() {
      Object.assign(state, { ingested: true, drafted: false, questions: [], replies: [], gaps: clone(demo.gaps) });
      return demo.ingest;
    },
    async gaps() {
      return state.gaps.filter((g) => g.status !== "cleared");
    },
    async draft() {
      if (!state.ingested || state.drafted) return [];
      state.drafted = true;
      state.questions = clone(demo.questions);
      return state.questions;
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
      return {
        questions_to_approve: state.questions.filter((q) => q.status === "draft"),
        held: state.replies.filter((r) => r.status === "held" && !r.resolution),
        waiting: state.replies.filter((r) => r.status === "waiting"),
        cleared: state.replies.filter((r) => r.status === "cleared"),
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
      const recorded = demo.replies.find((r) => r.question_id === questionId);
      const q = state.questions.find((q) => q.id === questionId);
      if (!recorded || !q || q.status === "draft") throw new Error("No recorded reply for an approved question");
      q.status = "answered";
      const reply = clone(recorded);
      state.replies.push(reply);
      setGap(q.transaction_id, gapStatus[reply.status]);
      return reply;
    },
    scriptedReply: (questionId) => demo.replies.find((r) => r.question_id === questionId) || null,
  };
}
