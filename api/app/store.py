from dataclasses import dataclass, field

from .models import Gap, Match, Question, Receipt, ReviewItem, Transaction


@dataclass
class Store:
    transactions: dict[str, Transaction] = field(default_factory=dict)
    receipts: dict[str, Receipt] = field(default_factory=dict)
    matches: list[Match] = field(default_factory=list)
    gaps: dict[str, Gap] = field(default_factory=dict)
    questions: dict[str, Question] = field(default_factory=dict)
    replies: dict[str, ReviewItem] = field(default_factory=dict)

    def reset(self) -> None:
        self.__init__()

    def next_id(self, prefix: str, existing: dict) -> str:
        return f"{prefix}{len(existing) + 1:03d}"


store = Store()
