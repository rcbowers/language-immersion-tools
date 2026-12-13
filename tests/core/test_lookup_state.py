"""LookupState: single source of truth for the Lookup screen."""

from __future__ import annotations

from immersion_app.core.auto_mining import MiningCandidate
from immersion_app.core.lookup_service import LookupResult, SourceInfo
from immersion_app.core.lookup_state import LookupState, LookupStatus


def _candidate(location):
    return MiningCandidate("gato", "gato", "El gato.", "b.pdf", location, 3, 7)


def _result(n=2, duplicate=False):
    return LookupResult("gato", tuple(_candidate(f"Page {i}") for i in range(n)), "cat", duplicate)


def _capture(state):
    count = []
    state.changed.connect(lambda: count.append(1))
    return count


def test_initial_state_is_idle_and_empty():
    state = LookupState()
    assert state.status == LookupStatus.IDLE
    assert state.source is None and not state.has_word
    assert state.selected_candidate is None and state.selected_bounds is None


def test_source_load_lifecycle_emits_changes():
    state = LookupState()
    count = _capture(state)
    state.begin_source_load()
    assert state.status == LookupStatus.LOADING_SOURCE and state.message
    info = SourceInfo("b.pdf", "b.pdf", "pdf", 5)
    state.set_source(info)
    assert state.source is info and state.status == LookupStatus.IDLE
    assert len(count) == 2


def test_set_result_selects_first_candidate_with_initial_bounds():
    state = LookupState()
    state.begin_lookup("gato")
    assert state.status == LookupStatus.TRANSLATING
    state.set_result(_result(), lambda candidate: (0, 2))
    assert state.status == LookupStatus.READY
    assert state.word == "gato" and state.translation == "cat"
    assert state.selected_index == 0
    assert state.selected_candidate.location == "Page 0"
    assert state.selected_bounds == (0, 2)


def test_step_candidate_wraps_and_keeps_per_candidate_bounds():
    state = LookupState()
    state.set_result(_result(3), lambda candidate: (0, 2))
    state.set_bounds((0, 1))
    state.step_candidate(1)
    assert state.selected_index == 1 and state.selected_bounds == (0, 2)
    state.step_candidate(-2)
    assert state.selected_index == 2
    state.step_candidate(1)
    assert state.selected_index == 0 and state.selected_bounds == (0, 1)


def test_no_candidates_ignores_navigation_and_bounds():
    state = LookupState()
    state.set_result(_result(0), lambda candidate: (0, 0))
    count = _capture(state)
    state.step_candidate(1)
    state.set_bounds((1, 2))
    assert count == [] and state.selected_bounds is None


def test_duplicate_flag_and_translation_edit():
    state = LookupState()
    state.set_result(_result(duplicate=True), lambda candidate: (0, 1))
    assert state.duplicate
    state.set_translation("kitty")
    assert state.translation == "kitty"


def test_clear_lookup_resets_word_but_keeps_source():
    state = LookupState()
    info = SourceInfo("b.pdf", "b.pdf", "pdf", 5)
    state.set_source(info)
    state.set_result(_result(), lambda candidate: (0, 1))
    state.clear_lookup()
    assert not state.has_word and state.candidates == () and state.translation == ""
    assert state.source is info and state.status == LookupStatus.IDLE


def test_error_status():
    state = LookupState()
    state.set_error("boom")
    assert state.status == LookupStatus.ERROR and state.message == "boom"
    state.clear_lookup()
    assert state.status == LookupStatus.IDLE
