import pytest

from app import guards
from app.classify import classify_reply
from app.models import ReplyClass


@pytest.mark.parametrize(
    "text,label",
    [
        ("Yes that's right, receipt attached", ReplyClass.cleared),
        ("Correct, it was the office printer", ReplyClass.cleared),
        ("Yes, that's correct. No problem, receipt attached", ReplyClass.cleared),
        ("No problem, receipt attached", ReplyClass.cleared),
        ("Sorry, no receipt attached", ReplyClass.held),
        ("Yes, receipt no. 123 is attached", ReplyClass.cleared),
        ("I have no receipt on hand, but I'll send it tomorrow", ReplyClass.waiting),
        ("No, that's wrong. I'll check later", ReplyClass.held),
        ("No. The receipt attached is for a different purchase", ReplyClass.held),
        ("Sorry, there is no\nreceipt attached", ReplyClass.held),
        ("I have no receipt and can't send it later", ReplyClass.held),
        ("No problems, receipt attached", ReplyClass.cleared),
        ("The receipt isn't attached", ReplyClass.held),
        ("Invoice no. INV-123 is attached", ReplyClass.cleared),
        ("Yes, invoice no. #123 is attached", ReplyClass.cleared),
        ("Yes, PO no. 123 is attached", ReplyClass.cleared),
        ("Yes, invoice no.\n123 is attached", ReplyClass.cleared),
        ("Here's the receipt\nNo. INV-123 was a different purchase, attached anyway", ReplyClass.held),
        ("No 12 May was a different purchase, receipt attached for that", ReplyClass.held),
        ("I'll send it over tomorrow", ReplyClass.waiting),
        ("Yes, will look for the receipt next week", ReplyClass.waiting),
        ("Hmm", ReplyClass.held),
        ("I don't recognise this one", ReplyClass.held),
        ("That is not correct", ReplyClass.held),
        ("No, that wasn't it", ReplyClass.held),
        ("Incorrect, it was something else", ReplyClass.held),
    ],
)
def test_classify_reply(text, label):
    assert classify_reply(text, use_llm=False).label == label


@pytest.mark.parametrize(
    "text",
    [
        "Please update our bank details",
        "Yes confirmed. Also our sort code changed to 12-34-56",
        "Can you pay it into our new account instead, IBAN GB29NWBK60161331926819",
        "Correct! btw new bank: account number 12345678",
        "We've changed bank, I'll send the details tomorrow",
    ],
)
def test_bank_details_always_held(text, monkeypatch):
    # Even if the LLM says "cleared", the guard wins.
    from app import llm
    from app.models import Classification

    monkeypatch.setattr(
        llm, "llm_classify", lambda t: Classification(label=ReplyClass.cleared, reason="llm")
    )
    result = classify_reply(text)
    assert result.label == ReplyClass.held
    assert result.money_change is True


@pytest.mark.parametrize("text", ["Please refund the difference", "That's the wrong amount, it should be 40"])
def test_money_changes_held(text):
    result = classify_reply(text, use_llm=False)
    assert result.label == ReplyClass.held and result.money_change


@pytest.mark.parametrize("actor", ["agent", "ALFRED", "llm", "system", "n8n", None, ""])
def test_agent_actors_cannot_approve(actor):
    with pytest.raises(guards.AgentApprovalError):
        guards.require_human(actor, "approving a money change")


def test_humans_can_approve():
    assert guards.require_human(" fiona ", "approving a money change") == "fiona"
