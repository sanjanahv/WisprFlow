from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class Evidence:
    category: str | None = None
    vendor: str | None = None
    date: str | None = None
    invoice_number: str | None = None
    amount: str | None = None


def extract_evidence(text: str) -> Evidence:
    value = text.strip()
    low = value.casefold()
    category = next((label for terms, label in [
        (("invoice", "tax invoice", "bill"), "invoice"),
        (("receipt", "payment receipt"), "receipt"),
        (("purchase order", "po number"), "purchase_order"),
        (("quotation", "quote"), "quotation"),
    ] if any(term in low for term in terms)), None)
    vendor = None
    match = re.search(r"(?:vendor|supplier|seller|from)\s*[:#-]?\s*([A-Za-z][A-Za-z0-9 &.'-]{2,60})", value, re.I)
    if match:
        vendor = match.group(1).strip(" .,-")
    invoice = re.search(r"(?:invoice\s*(?:no|number)|inv\s*(?:no|number)|bill\s*(?:no|number)|(?:purchase\s+order|po|quote|quotation)\s*(?:no|number))\s*[:#-]?\s*([A-Z0-9][A-Z0-9./_-]{2,40})", value, re.I)
    date = re.search(r"\b(\d{1,4}[-/]\d{1,2}[-/]\d{1,4}|\d{1,2}\s+(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+\d{2,4})\b", value, re.I)
    amount = re.search(r"(?:grand\s+total|total|amount|paid)\s*[:#-]?\s*(?:INR\s*)?([₹$€£]?\s?[\d,]+(?:\.\d{1,2})?)", value, re.I)
    normalized_date = None
    if date:
        raw = date.group(1)
        for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d %B %Y", "%d %b %Y"):
            try:
                normalized_date = datetime.strptime(raw, fmt).strftime("%Y-%m")
                break
            except ValueError:
                pass
        normalized_date = normalized_date or raw.replace("/", "-")
    normalized_amount = amount.group(1).replace(" ", "").replace(",", "") if amount else None
    return Evidence(category, vendor, normalized_date, invoice.group(1) if invoice else None, normalized_amount)


def safe_name(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9._ -]+", "", value).strip(" .")[:100] or "document"
