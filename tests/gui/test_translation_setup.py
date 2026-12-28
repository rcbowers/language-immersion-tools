"""The pack row in Settings and the one-time note about Google, in the real window."""

from __future__ import annotations

import pytest

from immersion_app.core import deepl_key
from immersion_app.gui.controllers import translation_setup_controller as tsc
from immersion_app.integrations.language_packs import PackError
from tests.gui.test_main_window_smoke import window  # noqa: F401 (fixture)


class _Pool:
    def __init__(self):
        self.tasks = []

    def start(self, task):
        self.tasks.append(task)


@pytest.fixture
def setup(window, monkeypatch, tmp_path):  # noqa: F811
    monkeypatch.setattr(deepl_key, "DEEPL_KEY_PATH", tmp_path / "deepl_key.txt")
    installed = set()
    monkeypatch.setattr(tsc, "is_installed", lambda *pair: pair in installed)
    controller = window.translation_setup_controller
    controller._thread_pool, controller.installed = _Pool(), installed
    window.show()
    return controller


def _translated_by_google(controller):
    controller.service._on_backend_result(controller.service._translation_context_version, "online")


def test_google_is_explained_once_before_anything_is_sent_ahead(setup):
    prefetcher = setup.service.online_prefetcher
    assert prefetcher._allowed is False
    _translated_by_google(setup)
    notice = setup._notice
    assert notice.isVisible() and "sent to Google" in notice.text()
    notice.done(0)
    assert prefetcher._allowed is True and setup._preferences["google_notice_shown"] is True
    setup.service.clear_cache()
    _translated_by_google(setup)
    assert setup._notice is None


def test_the_note_also_comes_when_google_refuses(setup):
    setup.service.translation_failed.emit(1, "hola", 'Unexpected status code "429"', False)
    assert setup._notice is None  # nobody asked for that translation
    setup.service.translation_failed.emit(1, "hola", 'Unexpected status code "429"', True)
    download = [b for b in setup._notice.buttons() if "Download" in b.text()][0]
    download.click()
    assert setup.packs.pair == ("es", "en") and setup._notice is None


def test_no_note_for_deepl_or_for_only_choosing_a_mode(setup):
    setup.set_mode("online")
    assert setup._notice is None
    setup.set_deepl_key("k:fx")
    _translated_by_google(setup)
    assert setup._notice is None
    assert setup.window.pdf_status_bar.translation_mode_label.text() == "Translation: Online (DeepL)"


def test_pack_is_downloaded_from_settings(setup, monkeypatch):
    def download(pack, on_progress, is_cancelled):
        on_progress(0.5)
        assert "50%" in dialog.pack_label.text() and dialog.pack_button.text() == "Cancel"
        setup.installed.add(("fr", "en"))

    monkeypatch.setattr(tsc, "download_pack", download)
    setup.window.settings_controller.show_dialog()
    dialog = setup.window.settings_controller._dialog
    assert "Spanish → English: not downloaded" in dialog.pack_label.text()
    dialog.learning_combo.setCurrentIndex(dialog.learning_combo.findData("fr"))  # not saved yet
    assert "French → English" in dialog.pack_label.text()
    version = setup.service._translation_context_version
    dialog.pack_button.click()
    setup._thread_pool.tasks.pop().run()
    assert "ready" in dialog.pack_label.text() and dialog.pack_button.isHidden()
    assert setup.service._translation_context_version > version  # tries offline again
    dialog.reject()
    assert setup._dialogs == []


def test_a_failed_download_can_be_repeated(setup, monkeypatch):
    def fail(*_args):
        raise PackError("The download was damaged. Try again.")

    monkeypatch.setattr(tsc, "download_pack", fail)
    setup.download("es", "en")
    setup._thread_pool.tasks.pop().run()
    text, action = setup.pack_status("es", "en")
    assert "damaged" in text and action == "download"
    assert "damaged" not in setup.pack_status("it", "en")[0]
    assert setup.pack_status("fr", "ja")[1] == "" and setup.pack_status("es", "es")[1] == ""
