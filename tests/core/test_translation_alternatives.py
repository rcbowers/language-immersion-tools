"""Heading casing and alternative translations. No models are loaded."""

from __future__ import annotations

import pytest

from immersion_app.core.selection_state import SelectionState
from immersion_app.core.translation_service import TranslationService, distinct_translations, wants_alternatives
from immersion_app.integrations import translation_backends as tb


@pytest.mark.parametrize("text, expected", [
    ("Conducción De Calor", "conducción de calor"),
    ("Conducción de Calor", "conducción de calor"),
    ("CONDUCCIÓN DE CALOR", "conducción de calor"),
    ("CONDUCCIÓN", "conducción"),
    ("ONU", "ONU"),
    ("Conducción", "Conducción"),
    ("La conducción del calor", "La conducción del calor"),
])
def test_only_headings_are_lowercased(text, expected):
    assert tb._normalize_casing(text, "es") == expected


def test_german_title_case_is_kept():
    assert tb._normalize_casing("Das Haus", "de") == "Das Haus"


def test_casing_is_restored_and_untranslated_names_are_kept():
    assert tb._restore_casing("Conducción De Calor", "conducción de calor", "heat conduction") == "Heat conduction"
    assert tb._restore_casing("Marie Curie", "marie curie", "marie curie") == "Marie Curie"


@pytest.mark.parametrize("text, expected", [
    ("conducción", True),
    ("conducción del calor", True),
    ("la conducción del calor", False),
    ("熱伝導", True),
    ("これは長い日本語の文章ですから対象外です", False),
    ("", False),
])
def test_alternatives_are_only_for_short_selections(text, expected):
    assert wants_alternatives(text) is expected


def test_near_duplicate_candidates_are_dropped():
    candidates = ["driving", "Driving", "driving.", "the driving", "conduction", "steering", "handling", "drive"]
    assert distinct_translations(candidates) == ["driving", "conduction", "steering", "handling"]


class _Backend:
    def translate(self, text, src, dest):
        return "driving"

    def alternatives(self, text, src, dest):
        return ["driving", "Driving", "conduction"]


def test_service_emits_alternatives_and_selection_holds_them(qtbot):
    service = TranslationService("es", "en", mode="offline")
    service._offline_backend = _Backend()
    with qtbot.waitSignal(service.alternatives_ready, timeout=2000) as blocker:
        service.alternatives_async("conducción")
    assert blocker.args == ["conducción", ["driving", "conduction"]]

    selection = SelectionState()
    selection.set_alternatives(blocker.args[1])
    selection.set_translation("conduction")
    assert selection.alternatives == ["driving", "conduction"]
    selection.set_manual_word("calor")
    assert selection.alternatives == []


def test_online_mode_requests_no_alternatives():
    service = TranslationService("es", "en", mode="online")
    service.alternatives_async("conducción")
    assert service._online_backend is None and service._offline_backend is None
