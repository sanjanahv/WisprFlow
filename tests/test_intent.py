from app.intent import parse_intent


def test_multilingual_structured_intents():
    english = parse_intent("Move transformer PDFs into Research, except surveys")
    assert english.action == "move"
    assert english.destination == "Research"
    assert english.extensions == {"pdf"}
    assert english.exclusions == ["survey", "review"]

    hindi = parse_intent("मेरी फ्लाइट टिकट दिखाओ")
    assert hindi.action == "search"
    assert "flight" in hindi.topic and "ticket" in hindi.topic

    kannada = parse_intent("ಇಂಟರ್ನ್‌ಶಿಪ್ ರೆಸ್ಯೂಮ್ ಮತ್ತು ಸಂದರ್ಶನ ದಾಖಲೆಗಳನ್ನು ಹುಡುಕು")
    assert kannada.action == "search"
    assert all(term in kannada.topic for term in ("internship", "resume", "interview"))


def test_context_actions_are_bounded():
    assert parse_intent("Yes, confirm.").action == "confirm"
    assert parse_intent("ಬೇಡ").action == "cancel"
    assert parse_intent("Undo that").action == "undo"
    selected = parse_intent("Open the second one")
    assert selected.action == "open" and selected.selection == 1


def test_native_hindi_and_kannada_commands_preserve_task_details():
    hindi = parse_intent("transformer research papers को Research फ़ोल्डर में डालो, survey छोड़कर")
    assert hindi.action == "move"
    assert hindi.language_hint == "hi"
    assert hindi.destination == "Research"
    assert "survey" in hindi.exclusions
    assert "transformer" in hindi.topic

    kannada = parse_intent("transformer research papers Research ಫೋಲ್ಡರ್‌ಗೆ ಸರಿಸು, survey ಬಿಟ್ಟು")
    assert kannada.action == "move"
    assert kannada.language_hint == "kn"
    assert kannada.destination == "Research"
    assert "survey" in kannada.exclusions


def test_code_mixed_search_and_incomplete_move():
    hinglish = parse_intent("पिछले महीने की flight ticket दिखाओ PDF")
    assert hinglish.action == "search"
    assert hinglish.extensions == {"pdf"}
    assert "flight" in hinglish.topic and "ticket" in hinglish.topic
    assert parse_intent("move files").uncertainties == ["which files"]
