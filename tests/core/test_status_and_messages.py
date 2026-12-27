"""Status message state and plain-language error texts."""

import pytest

from immersion_app.core.selection_state import SelectionState
from immersion_app.core.status_state import StatusState
from immersion_app.core.user_messages import card_summary, explain_card_problem, explain_translation_error


def test_status_replaces_and_clears(qtbot):
    status = StatusState()
    seen = []
    status.changed.connect(lambda *args: seen.append(args))
    status.show("Loading", timeout_ms=0)
    status.show("Broken", "error")
    status.clear()
    status.clear()  # nothing to clear: no signal
    assert seen == [("Loading", "info"), ("Broken", "error"), ("", "info")]


def test_status_disappears_after_its_timeout(qtbot):
    status = StatusState()
    status.show("Hello", timeout_ms=10)
    with qtbot.waitSignal(status.changed, timeout=1000):
        pass
    assert status.message == ""


def test_a_message_without_timeout_outlives_the_previous_timer(qtbot):
    status = StatusState()
    status.show("Short", timeout_ms=10)
    status.show("Stays", timeout_ms=0)
    qtbot.wait(40)
    assert status.message == "Stays"


def test_status_rejects_unknown_levels(qtbot):
    with pytest.raises(ValueError):
        StatusState().show("x", "loud")


def _auto(online):
    return f"Offline translation failed (Failed to load model Helsinki-NLP/x (timeout)); online fallback failed ({online})"


@pytest.mark.parametrize("message, expected", [
    (_auto("[Errno -2] Name or service not known"), "offline translation isn't available"),
    (_auto(""), "offline translation isn't available"),  # a googletrans timeout has no text
    ("[Errno 11001] getaddrinfo failed", "Check your internet"),
    (_auto('Unexpected status code "429" from ...'), "language pack in Settings"),
    (_auto("list index out of range"), "press Edit"),
    ("", "press Edit"),
])
def test_translation_errors_are_explained(message, expected):
    text = explain_translation_error(message)
    assert expected in text and "Errno" not in text and "Helsinki" not in text


def test_same_language_error_is_passed_on():
    message = "\"I'm learning\" and \"Translate into\" are both English. Change one in Settings."
    assert explain_translation_error(message) == message


def test_card_summary_is_short():
    payload = {"word": "gato", "translation": "cat ", "sentence": "El gato duerme.", "note_id": 7}
    assert card_summary(payload, deck="Spanish") == "gato → cat\nDeck: Spanish"
    assert card_summary({**payload, "word": ""}) == "Whole sentence → cat"
    assert card_summary(payload, reason="Failed to connect to AnkiConnect at http://x") == (
        "gato → cat\nAnki isn't reachable"
    )


def test_card_problem_keeps_unknown_reasons():
    assert explain_card_problem("AnkiConnect error: deck was not found: X") == "The deck doesn't exist in Anki"
    assert explain_card_problem("AnkiConnect error: something new") == "something new"
    assert explain_card_problem("cannot create note because it is a duplicate") == "Anki already has this card"


def test_selection_reports_pending_and_failed_translations(qtbot):
    selection = SelectionState()
    assert selection.translation_error is None and not selection.translation_pending
    selection.set_translation_pending()
    assert selection.translation_pending
    selection.set_translation_error("boom")
    assert selection.translation_error == "boom" and not selection.translation_pending
