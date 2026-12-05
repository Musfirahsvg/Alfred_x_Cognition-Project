export type Transaction = {
  id: string;
  date: string;
  description: string;
  amount: number;
  vat_rate: number;
  category: string;
};

export type Receipt = {
  id: string;
  file: string;
  merchant: string | null;
  date: string | null;
  amount: number | null;
};

export type Match = {
  transaction_id: string;
  receipt_id: string;
  merchant_score: number;
  days_apart: number;
};

export type IngestResult = {
  transactions: number;
  receipts: Receipt[];
  matches: Match[];
  gaps: number;
};

export type Gap = {
  transaction: Transaction;
  vat_risk: "high" | "medium" | "low";
  vat_at_risk: number;
  priority: number;
  status: string;
  question_id: string | null;
};

export type Question = {
  id: string;
  transaction_id: string;
  guess: string;
  text: string;
  status: "draft" | "approved" | "sent";
  approved_by: string | null;
};

export type ReplyIn = {
  question_id?: string;
  transaction_id?: string;
  channel: string;
  text: string;
};

export type ReviewItem = {
  id: string;
  question_id: string | null;
  transaction_id: string | null;
  channel: string;
  text: string;
  label: "cleared" | "waiting" | "held";
  reason: string;
  money_change: boolean;
  status: string;
};

export type ReviewQueue = {
  awaiting_approval: Question[];
  held: ReviewItem[];
  waiting: ReviewItem[];
  cleared: ReviewItem[];
};

export type RecordedStep = {
  label: string;
  method: string;
  path: string;
  body: unknown;
  response: unknown;
};
