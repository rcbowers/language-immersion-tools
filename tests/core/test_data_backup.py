"""Rolling backups, recovery from a damaged state file, and export/restore."""

from __future__ import annotations

import json
import zipfile
from datetime import datetime, timedelta

import pytest

from immersion_app.core import data_backup as db
from immersion_app.core import queue_store, settings_store, user_data

NOW = datetime(2026, 12, 27, 15, 0, 0)


@pytest.fixture
def state(qapp, tmp_path, monkeypatch):
    user_data.flush_user_data()  # saves still pending from other tests go to their own file
    path = tmp_path / "state" / "user.json"
    path.parent.mkdir()
    for module in (user_data, settings_store):
        monkeypatch.setattr(module, "USER_STATE_PATH", path)
        monkeypatch.setattr(module, "LEGACY_USER_STATE_PATH", tmp_path / "missing.json")
    user_data.take_recovery()
    return path


def _names(path):
    return [backup.name for _, backup in db._backups(path)]


def test_backup_only_when_due_and_changed(state):
    state.write_text('{"a": 1}')
    hour = timedelta(hours=1)
    assert db.back_up(state, now=NOW, min_age=hour)
    state.write_text('{"a": 2}')
    assert db.back_up(state, now=NOW + timedelta(minutes=30), min_age=hour) is None
    assert db.back_up(state, now=NOW + hour, min_age=hour)
    assert db.back_up(state, now=NOW + 3 * hour, min_age=hour) is None  # nothing new
    assert len(_names(state)) == 2


@pytest.mark.parametrize("content", ["{broken", "[]", ""])
def test_a_bad_file_never_becomes_a_backup(state, content):
    state.write_text(content)
    assert db.back_up(state, now=NOW) is None and _names(state) == []


def test_old_backups_are_thinned_to_one_a_day(state):
    for step in range(20 * 4):  # every 6 hours for 20 days
        state.write_text(json.dumps({"step": step}))
        db.back_up(state, now=NOW + timedelta(hours=6 * step))
    times = [when for when, _ in db._backups(state)]
    assert len({when.date() for when in times}) == db.KEEP_DAYS
    assert db.KEEP_DAYS <= len(times) <= db.KEEP_DAYS + db.KEEP_NEWEST
    assert times[0] == NOW + timedelta(hours=6 * 79)


def test_damaged_state_file_is_set_aside_and_the_newest_good_copy_used(state):
    good = {"analytics": {"cards_added_total": 5}, "preferences": {"learning_language": "ja"}}
    state.write_text(json.dumps(good))
    db.back_up(state, now=NOW)
    (state.parent / "backups" / "user-20261228-000000.json").write_text("{also broken")
    state.write_text('{"analytics": {"cards_ad')

    data = user_data.load_user_data()
    assert data["analytics"]["cards_added_total"] == 5 and data["preferences"]["learning_language"] == "ja"
    recovery = user_data.take_recovery()
    assert recovery.restored_from == NOW
    assert recovery.damaged_copy.read_text() == '{"analytics": {"cards_ad'
    assert json.loads(state.read_text()) == good
    assert user_data.take_recovery() is None  # told once
    user_data.load_user_data()
    assert user_data.take_recovery() is None


def test_damaged_file_without_a_backup_is_still_kept(state):
    state.write_text("\x00\x00")
    assert user_data.load_user_data()["analytics"]["cards_added_total"] == 0
    recovery = user_data.take_recovery()
    assert recovery.restored_from is None and recovery.damaged_copy.exists() and not state.exists()


def test_saving_backs_up_the_previous_version(qapp, state):
    state.write_text('{"old": true}')
    user_data.flush_user_data({"new": True})
    assert json.loads(state.read_text()) == {"new": True}
    assert json.loads(db._backups(state)[0][1].read_text()) == {"old": True}


def test_settings_cli_does_not_replace_a_damaged_file_with_defaults(state):
    state.write_text(json.dumps({"analytics": {"cards_added_total": 9}}))
    db.back_up(state, now=NOW)
    state.write_text("{")
    settings_store.update_settings({"preferences": {"learning_language": "fr"}})
    saved = json.loads(state.read_text())
    assert saved["analytics"]["cards_added_total"] == 9 and saved["preferences"]["learning_language"] == "fr"


def test_damaged_queue_is_set_aside_before_the_next_card(tmp_path, monkeypatch):
    path = tmp_path / "queued_cards.json"
    monkeypatch.setattr(queue_store, "QUEUE_JSON_PATH", path)
    monkeypatch.setattr(queue_store, "LEGACY_QUEUE_PATH", tmp_path / "none.txt")
    path.write_text('[{"word": "gato"')
    queue_store.append_queue_entry({"word": "perro"})
    assert [entry["word"] for entry in queue_store.load_queue_entries()] == ["perro"]
    assert [kept.read_text() for kept in tmp_path.glob("*damaged*")] == ['[{"word": "gato"']


# --- export and restore --------------------------------------------------


def _fill(root, marker):
    (root / "state").mkdir(parents=True)
    (root / "queue").mkdir()
    (root / db._STATE_ENTRY).write_text(json.dumps({"marker": marker}))
    (root / "queue" / "queued_cards.json").write_text(json.dumps([marker]))


def test_backup_moves_to_another_data_folder(tmp_path):
    old, new = tmp_path / "old", tmp_path / "new"
    _fill(old, "old")
    _fill(new, "new")
    (old / "state" / "x.damaged-20261227-150000.json").write_text("{")
    (old / "state" / "miner.lock").write_text("")
    archive = tmp_path / "b.zip"
    assert db.export_backup(archive, old) == 2

    db.prepare_restore(archive, new)
    assert json.loads((new / db._STATE_ENTRY).read_text()) == {"marker": "new"}  # not while the app runs
    saved = db.apply_pending_restore(new, now=NOW)
    assert json.loads((new / db._STATE_ENTRY).read_text()) == {"marker": "old"}
    assert json.loads((new / "queue" / "queued_cards.json").read_text()) == ["old"]
    with zipfile.ZipFile(saved) as previous:
        assert json.loads(previous.read(db._STATE_ENTRY)) == {"marker": "new"}
    assert db.apply_pending_restore(new) is None  # once


@pytest.mark.parametrize("files, message", [
    (None, "can't be read"),
    ({"holiday.txt": "hi"}, "isn't a Language Immersion Tools backup"),
    ({db._STATE_ENTRY: "{broken"}, "damaged"),
    ({db._STATE_ENTRY: "[]"}, "damaged"),
])
def test_unusable_backups_are_refused(tmp_path, files, message):
    archive = tmp_path / "b.zip"
    if files is None:
        archive.write_text("not a zip")
    else:
        with zipfile.ZipFile(archive, "w") as handle:
            for name, content in files.items():
                handle.writestr(name, content)
    with pytest.raises(ValueError, match=message):
        db.prepare_restore(archive, tmp_path / "data")
    assert db.apply_pending_restore(tmp_path / "data") is None


def test_backup_cannot_write_outside_the_data_folder(tmp_path):
    archive = tmp_path / "b.zip"
    with zipfile.ZipFile(archive, "w") as handle:
        handle.writestr(db._STATE_ENTRY, "{}")
        handle.writestr("../evil.json", "{}")
        handle.writestr("state/../../evil.json", "{}")
        handle.writestr("models/evil.json", "{}")
    root = tmp_path / "data"
    db.prepare_restore(archive, root)
    db.apply_pending_restore(root)
    assert not list(tmp_path.rglob("evil.json"))
