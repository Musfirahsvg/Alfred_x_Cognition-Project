import datetime as dt
from enum import Enum

from pydantic import BaseModel, Field


class Transaction(BaseModel):
    id: str
    date: dt.date
    description: str
    amount: float
    vat_rate: float = 0.0
    category: str = ""


class Receipt(BaseModel):
    id: str
    file: str
    merchant: str | None = None
    date: dt.date | None = None
    amount: float | None = None
    raw_text: str = ""


class Match(BaseModel):
    transaction_id: str
    receipt_id: str
    merchant_score: float
    days_apart: int


class VatRisk(str, Enum):
    high = "high"
    medium = "medium"
    low = "low"


class Gap(BaseModel):
    transaction: Transaction
    vat_risk: VatRisk
    vat_at_risk: float
    priority: float
    status: str = "open"
    question_id: str | None = None


class QuestionStatus(str, Enum):
    draft = "draft"
    approved = "approved"
    sent = "sent"


class Question(BaseModel):
    id: str
    transaction_id: str
    guess: str
    text: str
    status: QuestionStatus = QuestionStatus.draft
    drafted_by: str = "agent"
    approved_by: str | None = None
    approved_at: dt.datetime | None = None
    sent_at: dt.datetime | None = None
    created_at: dt.datetime


class ReplyClass(str, Enum):
    cleared = "cleared"
    waiting = "waiting"
    held = "held"


class Classification(BaseModel):
    label: ReplyClass
    reason: str
    money_change: bool = False


class ReplyIn(BaseModel):
    question_id: str | None = None
    transaction_id: str | None = None
    sender: str | None = Field(default=None, alias="from")
    channel: str = "text"
    text: str

    model_config = {"populate_by_name": True}


class ReviewItem(BaseModel):
    id: str
    question_id: str | None
    transaction_id: str | None
    channel: str
    text: str
    label: ReplyClass
    reason: str
    money_change: bool
    status: str = "open"
    resolved_by: str | None = None
    decision: str | None = None
    received_at: dt.datetime


class ApproveIn(BaseModel):
    approved_by: str


class ResolveIn(BaseModel):
    resolved_by: str
    decision: str = Field(pattern="^(approve|reject)$")


class DraftIn(BaseModel):
    transaction_ids: list[str] | None = None
