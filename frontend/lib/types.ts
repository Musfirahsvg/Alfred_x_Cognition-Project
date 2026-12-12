export type Mode = "live" | "replay";
export type Decision = "accepted" | "rejected";
export type ReplyStatus = "held" | "waiting" | "cleared";

export interface Gap {
  transaction: { id: string; date: string; description: string; amount: number; currency: string; category: string };
  vat_risk: "high" | "medium" | "low" | "none";
  risk_score: number;
  status: "open" | "asked" | ReplyStatus;
  reason: string;
}

export interface Question {
  id: string;
  transaction_id: string;
  guess: string;
  text: string;
  status: "draft" | "approved" | "sent" | "answered";
  drafted_by: string;
  approved_by: string | null;
}

export interface Reply {
  id: string;
  question_id: string;
  transaction_id: string;
  text: string;
  channel: string;
  status: ReplyStatus;
  reason: string;
  money_change: boolean;
  resolved_by: string | null;
  resolution: Decision | null;
}

export interface Ingest {
  transactions: number;
  receipts: number;
  matched: number;
  gaps: number;
}

export interface Review {
  questions_to_approve: Question[];
  held: Reply[];
  waiting: Reply[];
  cleared: Reply[];
}

export interface Demo {
  ingest: Ingest;
  gaps: Gap[];
  questions: Question[];
  replies: Reply[];
}

export interface Source {
  ingest(): Promise<Ingest>;
  gaps(): Promise<Gap[]>;
  draft(): Promise<Question[]>;
  questions(): Promise<Question[]>;
  approve(id: string, by: string): Promise<Question>;
  review(): Promise<Review>;
  resolve(id: string, by: string, decision: Decision): Promise<Reply>;
  simulateReply(id: string, text?: string, channel?: string): Promise<Reply>;
  scriptedReply(id: string): Reply | null;
}
