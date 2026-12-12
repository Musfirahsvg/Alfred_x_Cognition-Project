import type { Demo, Gap, Question, Reply, Source } from "./types.ts";

export function liveSource(apiUrl: string, apiKey = ""): Source {
  async function call<T>(path: string, options: RequestInit = {}): Promise<T> {
    const headers = new Headers(options.headers);
    if (options.body) headers.set("Content-Type", "application/json");
    if (apiKey) headers.set("X-API-Key", apiKey);
    const res = await fetch(`${apiUrl}${path}`, { ...options, headers });
    const body = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(typeof body.detail === "string" ? body.detail : `${res.status} ${res.statusText}`);
    return body as T;
  }
  return {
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

const AGENT_ACTORS = new Set(["", "agent", "alfred", "callback", "ai", "bot", "system", "llm", "auto", "n8n"]);

export function replaySource(demo: Demo): Source {
  const state: { ingested: boolean; questions: Question[]; replies: Reply[]; gaps: Gap[] } =
    { ingested: false, questions: [], replies: [], gaps: [] };
  const setGap = (txnId: string, status: Gap["status"]) => {
    const g = state.gaps.find((g) => g.transaction.id === txnId);
    if (g) g.status = status;
  };
  // Recorded replies are keyed by the original question id; follow-ups (q_x_2) reuse them in order.
  const nextRecorded = (questionId: string): Reply | null => {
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
  const requireHuman = (actor: string) => {
    if (AGENT_ACTORS.has((actor || "").trim().toLowerCase())) throw new Error("Only a human accountant can approve");
  };
  return {
    async ingest() {
      Object.assign(state, { ingested: true, questions: [], replies: [], gaps: structuredClone(demo.gaps) });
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
        const q = { ...recorded };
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
      return [...state.questions];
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
      if (!r || r.status !== "held" || r.resolution) throw new Error("Reply is not awaiting review");
      Object.assign(r, { resolution: decision, resolved_by: by.trim() });
      setGap(r.transaction_id, decision === "accepted" ? "cleared" : "open");
      return r;
    },
    async simulateReply(questionId) {
      const recorded = nextRecorded(questionId);
      const q = state.questions.find((q) => q.id === questionId);
      if (!recorded || !q || q.status === "draft") throw new Error("No recorded reply for an approved question");
      q.status = "answered";
      const reply = { ...recorded, id: `r_${String(state.replies.length + 1).padStart(4, "0")}`, question_id: q.id };
      state.replies.push(reply);
      setGap(q.transaction_id, reply.status);
      return reply;
    },
    scriptedReply: (questionId) => nextRecorded(questionId),
  };
}
