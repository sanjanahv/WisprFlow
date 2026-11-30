from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Literal

Action = Literal["search", "move", "duplicates", "confirm", "cancel", "undo", "open", "help", "unknown"]


@dataclass(frozen=True)
class Intent:
    action: Action
    topic: str = ""
    destination: str | None = None
    source: str | None = None
    extensions: set[str] = field(default_factory=set)
    exclusions: list[str] = field(default_factory=list)
    selection: int | None = None
    language_hint: str = "auto"
    uncertainties: list[str] = field(default_factory=list)


ACTION_PATTERNS = {
    "undo": r"\b(undo|restore|revert|wapas|vaapas)\b|वापस|पूर्ववत|ರದ್ದುಮಾಡು|ಹಿಂದಕ್ಕೆ|ವಾಪಸ್",
    "confirm": r"^(yes|confirm|do it|go ahead|okay|ok|haan|ha|sari|ಹೌದು|ಸರಿ|ಮಾಡು|हाँ|ठीक है)([, ]+(confirm|please|ಮಾಡು|करो))?[.! ]*$",
    "cancel": r"^(no|cancel|stop|never mind|nahi|ಬೇಡ|ರದ್ದು|ನಿಲ್ಲಿಸು|नहीं|रद्द करो)[.! ]*$",
    "move": r"\b(move|put|organize|shift|haaku|dalo|daal)\b|ಹಾಕು|ಸರಿಸು|ವರ್ಗಾಯಿಸು|रखो|डालो|स्थानांतरित|व्यवस्थित",
    "open": r"\b(open|preview)\b|ತೆರೆ|खोलो",
    "duplicates": r"\b(duplicate|duplicates|copies|same files)\b|डुप्लिकेट|प्रतियां|ನಕಲು",
}

ORDINALS = {
    "first": 0, "1st": 0, "one": 0,
    "second": 1, "2nd": 1, "two": 1,
    "third": 2, "3rd": 2, "three": 2,
    "ಮೊದಲ": 0, "ಎರಡನೇ": 1, "ಮೂರನೇ": 2,
    "पहला": 0, "दूसरा": 1, "तीसरा": 2,
}

QUERY_ALIASES = {
    "ಫ್ಲೈಟ್": "flight", "ಟಿಕೆಟ್": "ticket", "ದಾಖಲೆ": "documents", "ದಾಖಲೆಗಳನ್ನು": "documents",
    "ಇಂಟರ್ನ್‌ಶಿಪ್": "internship", "ರೆಸ್ಯೂಮ್": "resume", "ಸಂದರ್ಶನ": "interview",
    "फ्लाइट": "flight", "टिकट": "ticket", "रसीद": "receipt", "फीस": "fee",
    "पिछले": "last", "महीने": "month", "दिखाओ": "show",
    "खोजो": "find", "ढूंढो": "find", "फ़ाइलें": "files", "फाइलें": "files",
    "ಹುಡುಕಿ": "find", "ತೋರಿಸು": "show", "ಫೈಲ್‌ಗಳು": "files", "ಕಡತಗಳು": "files",
    "ರಸೀದಿ": "receipt", "ಟಿಪ್ಪಣಿಗಳು": "notes", "ನೋಟ್ಸ್": "notes",
}


def _destination(text: str) -> str | None:
    match = re.search(r"(?:into|to|in)\s+(?:a\s+)?(?:folder\s+)?([\w -]{2,60}?)(?:,|\s+but|\s+except|$)", text, re.I)
    if not match:
        match = re.search(r"(?:को\s+)?([\w\u0900-\u097f-]{2,60})\s+(?:फ़ोल्डर|फोल्डर)\s+में(?:\s+(?:डालो|रखो|स्थानांतरित))?", text, re.I)
    if not match:
        match = re.search(r"([\w\u0c80-\u0cff-]{2,60})\s+(?:ಫೋಲ್ಡರ್|ಕಡತಕೋಶ)[\u200c\u200d]*(?:ಗೆ|ಕ್ಕೆ)(?:\s+(?:ಹಾಕು|ಸರಿಸು|ವರ್ಗಾಯಿಸು))?", text, re.I)
    if not match:
        return None
    cleaned = re.sub(r"[^\w -]", "", match.group(1)).strip(" .")
    return cleaned[:60] or None


def _normalize_topic(text: str) -> str:
    normalized = text
    for source, target in QUERY_ALIASES.items():
        if source in normalized:
            normalized += " " + target
    normalized = re.sub(r"\b(find|show|move|put|organize|please|all|into|folder|open|preview|haaku|dalo|daal)\b", " ", normalized, flags=re.I)
    normalized = re.sub(r"(खोजो|ढूंढो|दिखाओ|डालो|रखो|स्थानांतरित|व्यवस्थित|ಹುಡುಕಿ|ತೋರಿಸು|ಹಾಕು|ಸರಿಸು|ವರ್ಗಾಯಿಸು)", " ", normalized, flags=re.I)
    normalized = re.sub(r"(?:except|leave out|exclude|छोड़कर|ಬಿಟ್ಟು).*", "", normalized, flags=re.I)
    return re.sub(r"\s+", " ", normalized).strip()


def parse_intent(text: str) -> Intent:
    value = text.strip().replace("-except", " except")
    low = value.casefold()
    for action in ("undo", "confirm", "cancel"):
        if re.search(ACTION_PATTERNS[action], low, re.I):
            return Intent(action=action)
    selection = next((ORDINALS[word] for word in sorted(ORDINALS, key=len, reverse=True) if re.search(rf"(?<!\w){re.escape(word)}(?!\w)", low)), None)
    if re.search(ACTION_PATTERNS["open"], low, re.I):
        return Intent(action="open", selection=selection, uncertainties=[] if selection is not None else ["selection"])
    if re.search(ACTION_PATTERNS["duplicates"], low, re.I):
        return Intent(action="duplicates", topic=_normalize_topic(value), language_hint="kn" if re.search(r"[\u0c80-\u0cff]", value) else "hi" if re.search(r"[\u0900-\u097f]", value) else "en")
    action: Action = "move" if re.search(ACTION_PATTERNS["move"], low, re.I) else "search"
    exclusions = []
    if re.search(r"(except|leave out|exclude|ಬಿಟ್ಟು|छोड़).*(survey|review|ಸಮೀಕ್ಷೆ|सर्वे)", value, re.I):
        exclusions = ["survey", "review"]
    before_exclusion = re.search(r"([\w\u0900-\u097f\u0c80-\u0cff-]+)\s+(?:छोड़कर|ಬಿಟ್ಟು)", value, re.I)
    if before_exclusion:
        exclusions.append(before_exclusion.group(1).casefold())
    extensions = {ext.lower() for ext in re.findall(r"\b(pdf|docx|txt|png|jpe?g)s?\b", low)}
    source_match = re.search(r"\b(downloads|screenshots|receipts|academics|internship)\b", low)
    destination = _destination(value) if action == "move" else None
    topic = _normalize_topic(value)
    uncertainties = []
    if action == "move" and len(re.findall(r"\w+", topic, re.UNICODE)) < 2:
        uncertainties.append("which files")
    return Intent(
        action=action,
        topic=topic,
        destination=destination or ("Organized" if action == "move" else None),
        source=source_match.group(1).title() if source_match else None,
        extensions=extensions,
        exclusions=exclusions,
        selection=selection,
        language_hint="kn" if re.search(r"[\u0c80-\u0cff]", value) else "hi" if re.search(r"[\u0900-\u097f]", value) else "en",
        uncertainties=uncertainties,
    )
