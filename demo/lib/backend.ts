import demo from "../demo.json";
import type {
  Gap,
  IngestResult,
  Question,
  RecordedStep,
  ReplyIn,
  ReviewItem,
  ReviewQueue,
} from "./types";

export type Mode = "live" | "replay";

export const API_URL = (process.env.NEXT_PUBLIC_API_URL || "").replace(/\/$/, "");

export interface Backend {
  ingest(): Promise<IngestResult>;
  gaps(): Promise<Gap[]>;
  draft(): Promise<Question[]>;
  approve(questionId: string, approvedBy: string): Promise<Question>;
  reply(body: ReplyIn): Promise<ReviewItem>;
  review(): Promise<ReviewQueue>;
  recordedReplies(): ReplyIn[];
  /** Whether this mutation can run now (replay only allows the next recorded one). */
  canRun(path: string, body?: { question_id?: string }): boolean;
}

const steps = (demo as { steps: RecordedStep[] }).steps;

function recordedReplies(): ReplyIn[] {
  return steps.filter((s) => s.path === "/webhook/reply").map((s) => s.body as ReplyIn);
}

export function liveBackend(baseUrl: string = API_URL): Backend {
  async function call<T>(method: string, path: string, body?: unknown, base = baseUrl): Promise<T> {
    const res = await fetch(`${base}${path}`, {
      method,
      headers: body === undefined ? undefined : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
    if (!res.ok) {
      const detail = await res.json().catch(() => ({}));
      throw new Error(`${method} ${path} → ${res.status} ${detail.detail ?? ""}`.trim());
    }
    return res.json() as Promise<T>;
  }
  return {
    ingest: () => call("POST", "/ingest"),
    gaps: () => call("GET", "/gaps"),
    draft: () => call("POST", "/questions/draft"),
    approve: (id, approvedBy) =>
      call("POST", `/questions/${id}/approve`, { approved_by: approvedBy }),
    reply: (body) => call("POST", "/api/simulate-reply", body, ""),
    review: () => call("GET", "/review"),
    recordedReplies,
    canRun: () => true,
  };
}

/**
 * Replays responses recorded in demo.json; no network calls.
 * Only the next recorded mutation (POST) can run, so the UI can't diverge from
 * the recording; reads (GET) return the snapshot recorded after the last one.
 */
export function replayBackend(): Backend {
  let cursor = -1;

  const nextMutation = () => steps.findIndex((s, i) => i > cursor && s.method === "POST");

  function matches(step: RecordedStep | undefined, path: string, body?: { question_id?: string }) {
    if (!step || step.path !== path) return false;
    return !body?.question_id || (step.body as ReplyIn | null)?.question_id === body.question_id;
  }

  function mutate<T>(path: string, body?: { question_id?: string }): T {
    if (path === "/ingest") cursor = -1;
    const idx = nextMutation();
    if (!matches(steps[idx], path, body)) {
      throw new Error(`POST ${path} is not the next step in the recording`);
    }
    cursor = idx;
    return structuredClone(steps[idx].response) as T;
  }

  function read<T>(path: string): T {
    const next = nextMutation();
    const end = next === -1 ? steps.length : next;
    for (let i = end - 1; i > cursor; i--) {
      if (steps[i].method === "GET" && steps[i].path === path) {
        return structuredClone(steps[i].response) as T;
      }
    }
    throw new Error(`GET ${path} is not in the recording`);
  }

  const later = <T,>(fn: () => T) =>
    new Promise<T>((resolve, reject) =>
      setTimeout(() => {
        try {
          resolve(fn());
        } catch (e) {
          reject(e);
        }
      }, 250),
    );

  return {
    ingest: () => later(() => mutate("/ingest")),
    gaps: () => later(() => read("/gaps")),
    draft: () => later(() => mutate("/questions/draft")),
    approve: (id) => later(() => mutate(`/questions/${id}/approve`)),
    reply: (body) => later(() => mutate("/webhook/reply", body)),
    review: () => later(() => read("/review")),
    recordedReplies,
    canRun: (path, body) => path === "/ingest" || matches(steps[nextMutation()], path, body),
  };
}
