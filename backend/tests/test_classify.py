import pytest

from app.classify import classify_reply


@pytest.mark.parametrize(
    "text, status",
    [
        ("Yes that's right, receipt attached", "cleared"),
        ("yep, spot on", "cleared"),
        ("I'll dig it out tomorrow", "waiting"),
        ("Let me check with my partner", "waiting"),
        ("No, that was a personal purchase", "held"),
        ("hmm", "held"),
        ("Sorry, no, that was personal fuel. Receipt attached", "held"),
        ("Yes, it was for work, not personal. Receipt attached", "cleared"),
        ("Correct, it wasn't personal, receipt attached", "cleared"),
        ("It wasn't personally approved, but receipt attached", "held"),
        ("Receipt attached but it wasn't for the business", "held"),
        ("Yes, that's not a problem, receipt attached", "held"),
        ("Yes, it's the monitor. Receipt attached", "cleared"),
        ("Yes, receipt no. INV-2024 is attached", "cleared"),
        ("Receipt no. INV-2024 is attached, but no, it's for a different order", "held"),
        ("Yes, but to be clear no, it was a different payment", "held"),
        ("Receipt attached, but this looks like fraud", "held"),
        ("No receipt yet, I'll send it tomorrow", "waiting"),
        ("Yes, but the receipt isn't attached", "held"),
        ("Yes, but I did not attach the receipt", "held"),
        ("Yes, the invoice hasn't been sent; I'll send it tomorrow", "waiting"),
        ("Haven't sent the original but a copy is attached", "cleared"),
        ("I haven't sent the original, and the copy isn't attached", "held"),
        ("I haven't sent the original but a copy is attached. Update the sort code.", "held"),
        ("Invoice no. 4831 not attached", "held"),
        ("Yes, it isn't uploaded", "held"),
        ("Yes, it wasn’t sent", "held"),
        ("Correct, reference no. 4831; not included", "held"),
        ("Invoice no. 4831 not attached; I'll send it tomorrow", "waiting"),
        ("The copy is attached. Actually it isn't attached.", "held"),
    ],
)
def test_classify(text, status):
    assert classify_reply(text)[0] == status


@pytest.mark.parametrize(
    "text, status",
    [
        ("Receipt attached. Oops, forgot to attach it, will send later", "held"),
        ("Attached - actually scratch that, wrong file", "held"),
        ("Receipt attached. Oops, forgot to attach it.", "held"),
        ("Receipt attached; I forgot to send it.", "held"),
        ("Receipt attached. Scratch that.", "held"),
        ("Receipt attached. Ignore that.", "held"),
        ("Receipt attached. Wrong receipt; I’ll send the right one tomorrow.", "held"),
        ("Receipt attached. Wrong file; I’ll send it tomorrow. This may be fraud.", "held"),
        ("Wrong receipt total, I'll check and get back to you", "held"),
        ("Scratch that, wrong file - it was the one from Monday", "held"),
        ("Forgot to attach earlier, here it is attached", "held"),
    ],
)
def test_retracted_proof_is_not_cleared(text, status):
    assert classify_reply(text) == (status, "Client retracted or disputed proof: accountant to review", False)


@pytest.mark.parametrize(
    "text",
    [
        "Yes correct! Also we've changed bank details, new sort code 12-34-56",
        "Confirmed. Please use our new account number 12345678 from now on",
        "yes - IBAN GB33BUKB20201555555555 for the refund",
        "Spot on. Can you update payment details for the supplier?",
        "Yes, and please change the payee to my other company",
        "Yes, update the payee",
        "Correct, please use a new payee",
        "Yes, change our bank details",
        "Confirmed, update your sort-code",
        "Correct, please use our new account number",
        "Yes, receipt attached. Please use our new banking details for future invoices.",
        "Yes, receipt attached. Please use our new bank details for future invoices.",
    ],
)
def test_bank_details_always_held(text):
    status, _, money_change = classify_reply(text)
    assert status == "held" and money_change


@pytest.mark.parametrize("text", ["Yes, but please refund the £20", "Correct, but change the amount to £400"])
def test_money_changes_held(text):
    status, _, money_change = classify_reply(text)
    assert status == "held" and money_change
