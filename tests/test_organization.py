from app.intent import parse_intent
from app.organization import extract_evidence


def test_extracts_business_document_evidence():
    evidence = extract_evidence(
        "Tax invoice\nVendor: Acme Supplies\nInvoice No: INV-42\n"
        "Date: 12 Nov 2026\nGrand Total: INR 1,250"
    )
    assert evidence.category == "invoice"
    assert evidence.vendor == "Acme Supplies"
    assert evidence.invoice_number == "INV-42"
    assert evidence.date == "2026-11"
    assert evidence.amount == "1250"


def test_duplicate_command_is_structured():
    assert parse_intent("Find duplicate bills").action == "duplicates"
