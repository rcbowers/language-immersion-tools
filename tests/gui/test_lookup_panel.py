"""LookupPanel: presentation of LookupState and signal emission (pytest-qt)."""

from __future__ import annotations

import pytest

from immersion_app.core.auto_mining import MiningCandidate
from immersion_app.core.lookup_service import LookupResult, SourceInfo
from immersion_app.core.lookup_state import LookupState
from immersion_app.gui.widgets.lookup_panel import LookupPanel


def _candidates(n=2):
    return tuple(MiningCandidate("gato", "gato", "El gato duerme.", "b.pdf", f"Page {i + 1}", 3, 7) for i in range(n))


@pytest.fixture
def panel(qtbot):
    state = LookupState()
    widget = LookupPanel(state)
    qtbot.addWidget(widget)
    return widget


def _ready(panel, n=2, duplicate=False, translation="cat"):
    panel.state.set_source(SourceInfo("b.pdf", "b.pdf", "pdf", 9))
    panel.state.set_result(LookupResult("gato", _candidates(n), translation, duplicate), lambda c: (0, 3))


def test_idle_panel_disables_add(panel):
    assert not panel.add_button.isEnabled()
    assert "no example sentence" in panel.source_status_label.text()


def test_enter_in_word_box_emits_word_submitted(panel, qtbot):
    panel.word_edit.setText("gato")
    with qtbot.waitSignal(panel.word_submitted) as blocker:
        panel.word_edit.returnPressed.emit()
    assert blocker.args == ["gato"]


def test_source_path_entry_emits_source_submitted(panel, qtbot):
    panel.source_edit.setText("C:/b/book.pdf")
    with qtbot.waitSignal(panel.source_submitted) as blocker:
        panel.source_edit.returnPressed.emit()
    assert blocker.args == ["C:/b/book.pdf"]


def test_recent_combo_selection_submits_source(panel, qtbot):
    panel.set_recent_sources(["C:/b/one.pdf", "C:/b/two.pdf"])
    with qtbot.waitSignal(panel.source_submitted) as blocker:
        panel.recent_combo.activated.emit(2)
    assert blocker.args == ["C:/b/two.pdf"]
    assert panel.source_edit.text() == "C:/b/two.pdf"


def test_ready_state_shows_translation_context_and_enables_add(panel):
    _ready(panel)
    assert panel.translation_edit.text() == "cat"
    assert "[gato]" in panel.context_label.text()
    assert "1 of 2" in panel.occurrence_label.text()
    assert panel.add_button.isEnabled()
    assert panel.next_button.isEnabled() and panel.prev_button.isEnabled()
    assert panel.sentence_edit.toPlainText() == "El gato duerme."


def test_single_match_disables_navigation(panel):
    _ready(panel, n=1)
    assert not panel.next_button.isEnabled()


def test_no_match_warns_but_allows_add(panel):
    _ready(panel, n=0)
    assert "isn't in b.pdf" in panel.status_label.text()
    assert panel.add_button.isEnabled()
    assert panel.context_box.isHidden()


def test_duplicate_warning_is_shown_and_non_blocking(panel):
    _ready(panel, duplicate=True)
    assert "already in your deck" in panel.duplicate_label.text()
    assert panel.add_button.isEnabled()


def test_add_emits_edited_translation_and_untouched_sentence_is_not_an_override(panel, qtbot):
    _ready(panel)
    panel.translation_edit.setText("kitty")
    panel.translation_edit.textEdited.emit("kitty")
    with qtbot.waitSignal(panel.add_requested) as blocker:
        panel.request_add()
    assert blocker.args == ["kitty", ""]


def test_edited_sentence_becomes_override_and_survives_refresh(panel, qtbot):
    _ready(panel)
    panel.sentence_edit.setPlainText("Mi propia frase gato.")
    panel.state.step_candidate(1)  # triggers a refresh
    assert panel.sentence_edit.toPlainText() == "Mi propia frase gato."
    with qtbot.waitSignal(panel.add_requested) as blocker:
        panel.request_add()
    assert blocker.args == ["cat", "Mi propia frase gato."]


def test_nav_and_window_buttons_emit_signals(panel, qtbot):
    _ready(panel)
    with qtbot.waitSignal(panel.step_requested) as step:
        panel.next_button.click()
    assert step.args == [1]
    with qtbot.waitSignal(panel.window_adjust_requested) as adjust:
        panel.window_buttons["start_backward"].click()
    assert adjust.args == ["start_backward"]


def test_reset_for_next_word_clears_inputs_but_keeps_source(panel):
    _ready(panel)
    panel.word_edit.setText("gato")
    panel.reset_for_next_word()
    assert panel.word_edit.text() == ""
    assert panel.translation_edit.text() == "" and panel.sentence_edit.toPlainText() == ""
    assert panel.state.source is not None
    assert not panel.add_button.isEnabled()


def test_new_lookup_discards_previous_manual_edits(panel):
    _ready(panel)
    panel.translation_edit.setText("kitty")
    panel.translation_edit.textEdited.emit("kitty")
    panel.state.begin_lookup("perro")
    panel.state.set_result(LookupResult("perro", _candidates(1), "dog", False), lambda c: (0, 3))
    assert panel.translation_edit.text() == "dog"


def test_it_starts_as_one_box(panel):
    assert not panel.word_edit.isHidden()
    assert panel.source_box.isHidden() and panel.result_box.isHidden() and panel.context_box.isHidden()
    panel.source_button.click()
    assert not panel.source_box.isHidden()
    _ready(panel)
    assert not panel.result_box.isHidden() and not panel.context_box.isHidden()
