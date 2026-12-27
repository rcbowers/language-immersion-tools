"""The help lists, readable keys and moving through words."""

import pytest

from immersion_app.core import shortcut_specs, word_steps
from immersion_app.core.help_topics import MODE_NAMES, help_sections, matching
from immersion_app.core.mode import WorkspaceMode


@pytest.fixture(autouse=True)
def usual_keys():
    yield
    shortcut_specs.set_current({})


@pytest.mark.parametrize("mode", list(WorkspaceMode))
def test_every_mode_has_help_with_no_empty_rows(mode):
    sections = help_sections(mode, hotkey="Ctrl+Shift+Space")
    assert mode in MODE_NAMES and sections
    assert all(how and what and "{" not in how + what for _title, rows in sections for how, what in rows)


def test_help_shows_changed_keys_and_leaves_out_unused_ones():
    shortcut_specs.set_current({"bookmark": "Ctrl+Shift+Left", "find": ""})
    rows = [row for _title, rows in help_sections(WorkspaceMode.PDF) for row in rows]
    assert ("Ctrl+Shift+←", "Bookmark this page") in rows
    assert not any(what == "Find in the book" for _how, what in rows)


def test_search_needs_every_word():
    found = matching(help_sections(WorkspaceMode.PDF), "select BELOW")
    assert [rows for _title, rows in found] == [(("Alt+↓", "Select the word below"),)]
    assert matching(help_sections(WorkspaceMode.PDF), "zebra") == []


def test_tips_name_the_keys_in_use():
    assert shortcut_specs.fill_keys("Next page ({next-page})") == "Next page (→)"
    shortcut_specs.set_current({"next-page": "", "queue-card": ""})
    assert shortcut_specs.fill_keys("Next page ({next-page})") == "Next page"
    assert shortcut_specs.fill_keys("Add ({add-card})\nKeep it for later: {queue-card}") == "Add (Ctrl+Enter)"


def test_the_usual_keys_do_not_clash():
    assert shortcut_specs.conflicts({}) == []


def test_the_caret_is_the_end_away_from_the_anchor():
    assert word_steps.caret([], None) is None
    assert word_steps.caret([4], 4) == 4
    assert word_steps.caret([2, 3, 4], 2) == 4
    assert word_steps.caret([2, 3, 4], 4) == 2


def test_stepping_skips_punctuation_and_stops_at_the_end():
    words = ["uno", "—", "dos"]
    usable = lambda index: words[index].isalpha()  # noqa: E731
    assert word_steps.step(0, 1, 3, usable) == 2
    assert word_steps.step(2, 1, 3, usable) is None
    assert word_steps.step(2, -1, 3, usable) == 0


def test_the_word_below_is_the_nearest_in_the_next_line():
    words = [(x, 10 * line, x + 8, 10 * line + 8, "w", 0, line, 0) for line in range(3) for x in (0, 10, 20)]
    assert word_steps.step_line(words, 1, 1, lambda _i: True) == 4
    assert word_steps.step_line(words, 8, -1, lambda _i: True) == 5
    assert word_steps.step_line(words, 0, -1, lambda _i: True) is None
