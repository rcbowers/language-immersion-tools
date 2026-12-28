"""Reporting a problem and the notice about a new version, on the real window."""

import sys

from PySide6.QtGui import QDesktopServices, QGuiApplication

from immersion_app import picture_tour, self_test
from tests.gui.test_main_window_smoke import window  # noqa: F401 (fixture)


def test_a_report_is_shown_first_and_copied_when_asked(window, monkeypatch):  # noqa: F811
    opened = []
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda url: opened.append(url.toString()))
    window.command_bar.tools_button.report_action.trigger()
    dialog = window.support_controller.dialog
    assert "Language Immersion Tools" in dialog.report_edit.toPlainText() and not opened
    dialog.report_edit.setPlainText("edited")
    dialog.send_button.click()
    assert QGuiApplication.clipboard().text() == "edited"
    assert len(opened) == 1 and "/issues/new" in opened[0] and "edited" not in opened[0]
    dialog.reject()


def test_updates_are_checked_only_in_the_installed_app_and_when_allowed(window, monkeypatch):  # noqa: F811
    started = []
    monkeypatch.setattr(window.support_controller.window.thread_pool, "start", started.append)
    window.support_controller.check_for_update()
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    window.user_data["preferences"]["check_updates"] = False
    window.support_controller.check_for_update()
    assert started == []
    window.user_data["preferences"]["check_updates"] = True
    window.support_controller.check_for_update()
    assert len(started) == 1


def test_a_new_version_shows_up_in_the_tools_menu(window):  # noqa: F811
    action = window.command_bar.tools_button.update_action
    assert not action.isVisible()
    window.support_controller._on_update_found("1.2.3")
    assert action.isVisible() and "1.2.3" in action.text()


def test_the_self_test_reports_a_failure(tmp_path, monkeypatch, qapp):
    def _broken():
        raise RuntimeError("missing part")

    monkeypatch.setattr(self_test, "CHECKS", (self_test._icons, _broken))
    report = tmp_path / "report.txt"
    assert self_test.run(str(report)) == 1
    text = report.read_text(encoding="utf-8")
    assert "ok      icons" in text and "FAILED  broken" in text and "missing part" in text


def test_the_picture_tour_refuses_to_run_on_real_data(tmp_path, monkeypatch):
    monkeypatch.delenv("IMMERSION_DATA_DIR", raising=False)
    assert picture_tour.run(str(tmp_path)) == 2
    assert "empty folder" in (tmp_path / "pictures.txt").read_text(encoding="utf-8")
