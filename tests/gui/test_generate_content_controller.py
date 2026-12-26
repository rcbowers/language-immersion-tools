"""The launcher's "Space out sentences" flow."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from PySide6.QtCore import QThreadPool
from PySide6.QtWidgets import QPushButton, QWidget

from epub_fixtures import make_epub  # noqa: F401

from immersion_app.gui.controllers import generate_content_controller as module
from immersion_app.gui.widgets.immersion_launcher import ImmersionLauncher


@pytest.fixture
def setup(qtbot, monkeypatch):
    window = QWidget()
    qtbot.addWidget(window)
    pdf, warning = MagicMock(), MagicMock()
    pool = QThreadPool()
    controller = module.GenerateContentController(window, pdf, pool)
    monkeypatch.setattr(module.QMessageBox, "warning", warning)

    def choose(source, *targets):
        remaining = list(targets)
        monkeypatch.setattr(module.QFileDialog, "getOpenFileName", lambda *a: (str(source), ""))
        monkeypatch.setattr(module.QFileDialog, "getSaveFileName", lambda *a: (str(remaining.pop(0)), ""))

    yield controller, pdf, warning, choose
    controller.cancel()
    pool.waitForDone(5000)


def test_launcher_button(qtbot):
    launcher = ImmersionLauncher()
    qtbot.addWidget(launcher)
    assert "Generate content" in [heading.text() for heading in launcher.headings]
    with qtbot.waitSignal(launcher.space_sentences_requested):
        launcher.space_sentences_button.click()


def test_copy_opens_in_the_reader(qtbot, setup, tmp_path, make_epub):
    controller, pdf, warning, choose = setup
    choose(make_epub(), tmp_path / "copia")  # the suffix is added
    controller.space_out_sentences()
    qtbot.waitUntil(lambda: pdf.load_pdf.called)
    pdf.load_pdf.assert_called_once_with(str(tmp_path / "copia.epub"))
    warning.assert_not_called()
    assert controller._task is None and controller._progress is None


def test_added_suffix_never_overwrites_silently(setup, tmp_path):
    controller, _, _, choose = setup
    (tmp_path / "copia.epub").write_bytes(b"other book")
    choose("", tmp_path / "copia", "")
    assert controller._ask_target(str(tmp_path / "libro.pdf")) == ""


@pytest.mark.parametrize("source, target", [("", "x.epub"), ("a.pdf", "")])
def test_closing_a_dialog_does_nothing(setup, source, target):
    controller, pdf, _, choose = setup
    choose(source, target)
    controller.space_out_sentences()
    assert controller._task is None
    pdf.load_pdf.assert_not_called()


def test_failure_is_explained(qtbot, setup, tmp_path):
    controller, pdf, warning, choose = setup
    (tmp_path / "bad.epub").write_bytes(b"nope")
    choose(tmp_path / "bad.epub", tmp_path / "out.epub")
    controller.space_out_sentences()
    qtbot.waitUntil(lambda: warning.called)
    assert "valid EPUB" in warning.call_args.args[2]
    pdf.load_pdf.assert_not_called()


def test_cancel_button(qtbot, setup, tmp_path, make_epub):
    controller, pdf, warning, choose = setup
    controller.thread_pool = MagicMock()  # start it by hand, after cancelling
    choose(make_epub(), tmp_path / "out.epub")
    controller.space_out_sentences()
    task = controller._task
    controller._progress.findChild(QPushButton).click()
    task.run()
    qtbot.waitUntil(lambda: controller._task is None)
    assert not (tmp_path / "out.epub").exists()
    pdf.load_pdf.assert_not_called()
    warning.assert_not_called()
