import threading
from uuid import uuid4

from .models import Gap, Match, Question, Receipt, Reply, Transaction


class Store:
    """In-memory state. Single process; reset on every /ingest."""

    def __init__(self) -> None:
        self.lock = threading.RLock()
        self.reset()

    def reset(self) -> None:
        self.run_id = uuid4().hex
        self.transactions: dict[str, Transaction] = {}
        self.receipts: list[Receipt] = []
        self.matches: list[Match] = []
        self.gaps: dict[str, Gap] = {}
        self.questions: dict[str, Question] = {}
        self.replies: dict[str, Reply] = {}


store = Store()
