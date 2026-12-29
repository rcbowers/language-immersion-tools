"""The record of what isn't logged yet, the drafts, the settings and writing to a folder of notes."""

import json
import os
from datetime import date, timedelta

import pytest

from immersion_app.core.immersion_log import vault as vault_module
from immersion_app.core.immersion_log.activity import SCREEN, VIDEO, ImmersionRecord, Material
from immersion_app.core.immersion_log.draft import Cell, guess_cell
from immersion_app.core.immersion_log.notes import CHOOSE_FOLDER, LogError
from immersion_app.core.immersion_log.open_log import OpenLog
from immersion_app.core.immersion_log.tables import NoteTable
from immersion_app.core.immersion_log.target import (
    NOTE, TABLE, VIDEO_TABLE, LogTarget, TableTarget, log_preferences, target_for,
)
from immersion_app.core.immersion_log.vault import Vault, find_vaults, write_log

TODAY = date(2026, 12, 28)
BOOK = Material("/b.epub", "Cien años de soledad")
FILM = Material("/f.mkv", "Roma", VIDEO)
GAME = Material("screen:Zelda", "Zelda", SCREEN)


@pytest.fixture
def record(qtbot, tmp_path):
    return ImmersionRecord(tmp_path / "log.json", today=lambda: TODAY)


def _text(record, target=LogTarget()):
    log = OpenLog(record.close(), lambda _language: target, {"es": "Spanish", "ja": "Japanese"}.get)
    return log, {(draft.day, draft.language): {box.part: box.text for box in draft.boxes} for draft in log.drafts}


def test_a_day_with_a_book_a_film_and_a_game(record):
    record.add_time(TODAY, "es", BOOK, 1200, [3, 4])
    record.add_time(TODAY, "es", BOOK, 300, [5])
    record.add_time(TODAY, "es", FILM, 1500)
    record.add_time(TODAY, "es", GAME, 600)
    record.add_card("es", GAME, "espada")
    record.add_translated("es", BOOK, "Hielo")
    record.add_translated("es", FILM, "hielo")
    record.add_translated("es", Material("lookup", ""), "imán")  # looked up without a source
    _log, texts = _text(record)
    assert texts[TODAY, "es"][NOTE] == (
        "## 2026-12-28 Spanish\nTime: 60 min\n"
        "Material: Cien años de soledad, pages 3-5 (3 pages, 25 min)\nMaterial: Roma (25 min)\nMaterial: Zelda (10 min)\n"
        "Anki words added (1): espada\nWords translated (2): Hielo, imán")


def test_the_record_survives_a_restart_and_forgets_old_days(record, tmp_path):
    record.add_time(TODAY - timedelta(days=6), "es", BOOK, 600, [1])
    record.add_time(TODAY - timedelta(days=7), "es", BOOK, 600)
    record.add_card("ja", FILM, "氷")
    assert record.flush()
    again = ImmersionRecord(tmp_path / "log.json", today=lambda: TODAY)
    assert [(item.day, item.language) for item in again.items] == [(TODAY - timedelta(days=6), "es"), (TODAY, "ja")]
    assert again.items[0].materials[BOOK.id].pages == {1} and again.items[1].materials[FILM.id].kind == VIDEO


def test_a_damaged_record_is_set_aside(qtbot, tmp_path):
    path = tmp_path / "log.json"
    path.write_text("{broken", encoding="utf-8")
    record = ImmersionRecord(path, today=lambda: TODAY)
    assert record.items == [] and list(tmp_path.glob("log.damaged-*.json"))


def test_what_happens_while_a_draft_is_open_waits_for_the_next_one(record):
    record.add_time(TODAY, "es", BOOK, 600)
    log, _ = _text(record)
    record.add_time(TODAY, "es", FILM, 300)
    record.mark_done(log.ids(log.drafts[0]), NOTE, {NOTE})
    assert [list(item.materials) for item in record.items] == [[FILM.id]]


def test_a_part_that_failed_is_offered_again_without_the_others(record):
    target = LogTarget(to_table=True, table=TableTarget.of("t.md", NoteTable("", ("Title", "Minutes"))))
    record.add_time(TODAY, "es", BOOK, 600)
    log, _ = _text(record, target)
    record.mark_done(log.ids(log.drafts[0]), NOTE, {NOTE, TABLE})
    record.add_time(TODAY, "es", BOOK, 300)
    _log, texts = _text(record, target)
    assert texts[TODAY, "es"][TABLE] == "| Cien años de soledad | 15 |"
    assert "Time: 5 min" in texts[TODAY, "es"][NOTE]


def test_an_undone_card_leaves_the_record(record):
    for word in ("hielo", "imán", "hielo"):
        record.add_card("es", BOOK, word)
    record.remove_card("es", "hielo")
    record.remove_card("es", "nunca")
    assert record.items[0].materials[BOOK.id].added == ["hielo", "imán"]


def test_changed_settings_keep_what_was_typed(record):
    record.add_time(TODAY, "es", BOOK, 600)
    record.add_time(TODAY - timedelta(days=1), "es", BOOK, 600)
    targets = [LogTarget()]
    log = OpenLog(record.close(), lambda _language: targets[0], lambda _code: "Spanish")
    log.drafts[0].boxes[0].text = "mine"
    targets[0] = LogTarget(note="Daily/{date}.md", template="{minutes}")
    log.refresh()
    assert [(draft.boxes[0].text, draft.boxes[0].goes_to) for draft in log.drafts] == [
        ("mine", "Daily/2026-12-28.md"), ("10", "Daily/2026-12-27.md")]


def test_videos_can_have_a_table_of_their_own(record):
    table = TableTarget("t.md", NoteTable("", ("a", "b")), (Cell("title"), Cell("text", "watching")))
    target = LogTarget(to_table=True, table=table, video_apart=True, video_table=table)
    for material in (BOOK, FILM, GAME):
        record.add_time(TODAY, "es", material, 600)
    _log, texts = _text(record, target)
    assert texts[TODAY, "es"][VIDEO_TABLE] == "| Roma | watching |"
    assert texts[TODAY, "es"][TABLE].count("\n") == 1 and "Roma" not in texts[TODAY, "es"][TABLE]
    assert LogTarget(to_table=True, video_apart=True, video_table=table).parts() == (NOTE,)


def test_settings_are_cleaned_up():
    target = LogTarget("a.md", "heading", "## Log", "{time}\n\"x\"", True,
                       TableTarget("b.md", NoteTable("L", ("Date", "")), (Cell("date"), Cell("text", "x")), True), True)
    saved = json.loads(json.dumps(target.to_dict()))
    assert LogTarget.from_dict(saved) == target
    assert LogTarget.from_dict({"place": "nowhere", "note": 3, "table": {"columns": 1}}) == LogTarget.from_dict(None) == LogTarget()
    prefs = log_preferences({"log_targets": {"es": saved, "xx": saved}, "screen_idle_minutes": 7, "log_enabled": "yes"})
    assert list(prefs["log_targets"]) == ["es"] and prefs["screen_idle_minutes"] == 10 and prefs["log_enabled"] is False
    assert target_for(prefs, "es") == target and target_for(prefs, "ja") == LogTarget()


def test_columns_are_guessed_from_their_names():
    names = ["Date", "Content", "Type", "Amount", "Minutes", "Notes", "Words added", "# words"]
    assert [guess_cell(name).value for name in names] == [
        "date", "title", "kind", "page_count", "minutes", "blank", "added", "added_count"]


# ---- the folder ------------------------------------------------------------------
@pytest.fixture
def notes(tmp_path):
    folder = tmp_path / "vault"
    folder.mkdir()
    return folder


def _write(notes, tmp_path, target, text="NEW", part=NOTE):
    return write_log(Vault(str(notes)), target, part, text, TODAY, tmp_path / "copies")


def test_a_note_is_made_with_its_folders_and_then_added_to(notes, tmp_path):
    target = LogTarget(note="Daily/{date:yyyy}/{date}")
    assert _write(notes, tmp_path, target) == "Daily/2026/2026-12-28.md"
    assert not (tmp_path / "copies").exists()
    _write(notes, tmp_path, target, "MORE")
    assert (notes / "Daily/2026/2026-12-28.md").read_bytes() == b"NEW\n\nMORE\n"
    assert [copy.read_bytes() for copy in (tmp_path / "copies").iterdir()] == [b"NEW\n"]
    assert [path.name for path in (notes / "Daily/2026").iterdir()] == ["2026-12-28.md"]  # nothing left behind


def test_only_the_last_copies_are_kept(notes, tmp_path, monkeypatch):
    monkeypatch.setattr(vault_module, "COPIES_KEPT", 2)
    for text in "abcd":
        _write(notes, tmp_path, LogTarget(note="a"), text)
    assert sorted(copy.read_bytes() for copy in (tmp_path / "copies").iterdir()) == [b"a\n\nb\n", b"a\n\nb\n\nc\n"]


def test_problems_change_nothing(notes, tmp_path):
    note = notes / "a.md"
    note.write_bytes(b"\xff\xfeA")
    (notes / "folder.md").mkdir()
    for target, problem in (
        (LogTarget(note="a"), "isn't a text note"),
        (LogTarget(note="folder"), "is a folder"),
        (LogTarget(note="{date:nope}"), "isn't written in a way"),
        (LogTarget(note=""), "Choose a note"),
    ):
        with pytest.raises(LogError, match=problem):
            _write(notes, tmp_path, target)
    table = TableTarget.of("missing.md", NoteTable("", ("a",)))
    with pytest.raises(LogError, match="isn't in the vault any more"):
        _write(notes, tmp_path, LogTarget(to_table=True, table=table), "| 1 |", TABLE)
    assert note.read_bytes() == b"\xff\xfeA" and not (tmp_path / "copies").exists()
    for folder in ("", str(tmp_path / "gone")):
        with pytest.raises(LogError) as error:
            write_log(Vault(folder), LogTarget(), NOTE, "x", TODAY, tmp_path / "copies")
        assert error.value.fix == CHOOSE_FOLDER
    assert not (tmp_path / "gone").exists()


def test_a_note_that_changes_meanwhile_is_not_overwritten(notes):
    (notes / "a.md").write_text("theirs", encoding="utf-8")
    with pytest.raises(LogError, match="changed at the same moment"):
        Vault(str(notes)).replace(["a.md"], b"old", b"mine")
    assert (notes / "a.md").read_text(encoding="utf-8") == "theirs"
    assert os.listdir(notes) == ["a.md"]


def test_a_picked_note_has_to_be_in_the_vault(notes, tmp_path):
    vault = Vault(str(notes))
    assert vault.relative(str(notes / "Logs" / "es.md")) == "Logs/es.md"
    with pytest.raises(LogError, match="inside the vault"):
        vault.relative(str(tmp_path / "other.md"))


def test_vaults_known_to_obsidian(notes, tmp_path):
    settings = tmp_path / "obsidian.json"
    other = tmp_path / "other"
    other.mkdir()
    settings.write_text(json.dumps({"vaults": {"1": {"path": str(notes), "ts": 1}, "2": {"path": str(other), "ts": 2},
                                               "3": {"path": str(tmp_path / "gone")}}}), encoding="utf-8")
    assert find_vaults([tmp_path / "none.json", settings]) == [str(other), str(notes)]
    settings.write_text("[]", encoding="utf-8")
    assert find_vaults([settings]) == []
