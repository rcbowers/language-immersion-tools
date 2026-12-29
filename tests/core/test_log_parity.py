"""The Android app (``android/core``) runs the same fixture: both must write the same notes."""

import json
from datetime import date
from pathlib import Path

import pytest

from immersion_app.core.immersion_log.activity import MaterialTally
from immersion_app.core.immersion_log.draft import Cell, fill_date, fill_template, page_ranges, summarize, table_rows
from immersion_app.core.immersion_log.notes import LogError, add_to_note, new_note, note_path
from immersion_app.core.immersion_log.tables import NoteTable, add_rows, tables_in

FIXTURE = json.loads((Path(__file__).parents[1] / "fixtures" / "log_parity.json").read_text(encoding="utf-8"))


def _check(case, work):
    if "error" not in case:
        assert work() == case["result"]
        return
    with pytest.raises(LogError) as problem:
        work()
    if case["error"] is not True:
        assert case["error"] in str(problem.value)


@pytest.mark.parametrize("case", FIXTURE["add_to_note"], ids=lambda case: f"{case['place']}-{case['note'][:12]!r}")
def test_text_goes_to_the_same_place_in_a_note(case):
    _check(case, lambda: add_to_note(case["note"], case["text"], case["place"].lower(), case["heading"]))


def test_new_notes_and_paths():
    for case in FIXTURE["new_note"]:
        _check(case, lambda: new_note(case["text"], case["place"].lower(), case["heading"]))
    for case in FIXTURE["paths"]:
        _check(case, lambda: note_path(case["path"]))


def test_the_same_tables_are_found_and_get_the_same_rows():
    def table(data):
        return NoteTable(data["label"], tuple(data["columns"]))

    for case in FIXTURE["tables"]:
        assert tables_in(case["note"]) == [table(data) for data in case["tables"]]
    for case in FIXTURE["add_rows"]:
        _check(case, lambda: add_rows(case["note"], table(case), case["rows"], case["top"]))


def test_dates_templates_and_rows_are_filled_in_alike():
    for text, expected in FIXTURE["dates"]["texts"]:
        assert fill_date(text, date.fromisoformat(FIXTURE["dates"]["day"])) == expected
    for pages, expected in FIXTURE["page_ranges"]:
        assert page_ranges(pages) == expected
    for case in FIXTURE["drafts"]:
        materials = {it["title"]: MaterialTally(it["title"], "reading", it["seconds"], set(it["pages"]), it["added"], it["translated"])
                     for it in case["materials"]}
        summary = summarize(date.fromisoformat(case["day"]), case["language"], materials)
        for template, expected in case["templates"]:
            assert fill_template(template, summary) == expected
        assert table_rows(summary.items, summary, [Cell(name.lower()) for name in case["cells"]]) == case["rows"]
