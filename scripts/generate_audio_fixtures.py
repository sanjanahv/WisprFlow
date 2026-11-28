"""Generate fixed, non-personal speech fixtures. Test support only; not a runtime provider."""
from pathlib import Path

from gtts import gTTS


TARGET = Path("data/audio")
TARGET.mkdir(parents=True, exist_ok=True)
CASES = {
    "english_find.mp3": ("Find my notes about attention mechanisms", "en"),
    "hindi_ticket.mp3": ("मेरी बेंगलुरु से दिल्ली की फ्लाइट टिकट दिखाओ", "hi"),
    "kannada_internship.mp3": ("ಇಂಟರ್ನ್‌ಶಿಪ್ ದಾಖಲೆಗಳನ್ನು ಹುಡುಕು", "kn"),
    "english_move.mp3": ("Move my transformer papers into Research except surveys", "en"),
    "english_yes.mp3": ("Yes confirm", "en"),
    "english_undo.mp3": ("Undo that", "en"),
}
for filename, (text, language) in CASES.items():
    gTTS(text=text, lang=language, slow=False).save(TARGET / filename)
