import datetime as dt
from typing import Literal

from pydantic import BaseModel, Field

ReplyStatus = Literal["cleared", "waiting", "held"]
QuestionStatus = Literal["draft", "approved", "sent", "answered"]
VatRisk = Literal["high", "medium", "low", "none"]


class Transaction(BaseModel):
    id: str
    date: dt.date
    description: str
    amount: float
    currency: str = "GBP"
    category: str = ""


class Receipt(BaseModel):
    file: str
    text: str
    merchant: str | None = None
    date: dt.date | None = None
    total: float | None = None
    vat: float | None = None


class Match(BaseModel):
    transaction_id: str
    receipt_file: str
    merchant_score: float
    date_delta_days: int


class Gap(BaseModel):
    transaction: Transaction
    vat_risk: VatRisk
    risk_score: float
    status: Literal["open", "asked", "waiting", "held", "cleared"] = "open"
    reason: str


class Question(BaseModel):
    id: str
    transaction_id: str
    guess: str
    text: str
    status: QuestionStatus = "draft"
    drafted_by: str = "agent"
    approved_by: str | None = None


class Reply(BaseModel):
    id: str
    question_id: str
    transaction_id: str
    text: str
    channel: str = "text"
    status: ReplyStatus
    reason: str
    money_change: bool = False
    resolved_by: str | None = None
    resolution: Literal["accepted", "rejected"] | None = None


class ApproveRequest(BaseModel):
    approved_by: str = Field(..., description="Name of the accountant approving, e.g. 'fiona'")


class ReplyWebhook(BaseModel):
    question_id: str
    text: str = Field(..., description="Reply text; voice notes arrive pre-transcribed by ElevenLabs")
    channel: str = "text"
    sender: str | None = None


class ResolveRequest(BaseModel):
    resolved_by: str
    decision: Literal["accepted", "rejected"]
