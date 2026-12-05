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
}

const steps = (demo as { steps: RecordedStep[] }).steps;

function recordedReplies(): ReplyIn[] {
  return steps.filter((s) => s.path === "/webhook/reply").map((s) => s.body as ReplyIn);
}

export function liveBackend(baseUrl: string = API_URL): Backend {
  async function call<T>(method: string, path: string, body?: unknown): Promise<T> {
    const res = await fetch(`${baseUrl}${path}`, {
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
    reply: (body) => call("POST", "/webhook/reply", body),
    review: () => call("GET", "/review"),
    recordedReplies,
  };
}

/**
 * Replays responses recorded in demo.json; no network calls.
 * Mutations (POST) advance a cursor; reads (GET) return the latest recorded
 * snapshot before the next unplayed mutation.
 */
export function replayBackend(): Backend {
  let cursor = -1;

  function mutate<T>(path: string, match?: (s: RecordedStep) => boolean): T {
    const idx = steps.findIndex(
      (s) => s.method === "POST" && s.path === path && (!match || match(s)),
    );
    if (idx === -1) throw new Error(`POST ${path} is not in the recording`);
    cursor = Math.max(cursor, idx);
    return structuredClone(steps[idx].response) as T;
  }

  function read<T>(path: string): T {
    const next = steps.findIndex((s, i) => i > cursor && s.method === "POST");
    const end = next === -1 ? steps.length : next;
    for (let i = end - 1; i >= 0; i--) {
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
    reply: (body) =>
      later(() =>
        mutate("/webhook/reply", (s) => (s.body as ReplyIn).question_id === body.question_id),
      ),
    review: () => later(() => read("/review")),
    recordedReplies,
  };
}
