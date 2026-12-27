"""``immerse`` arguments and the workspace they open."""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from immersion_app.app import parse_args
from immersion_app.core.mode import WorkspaceMode
from immersion_app.gui.controllers.startup import open_again, open_start_mode


def test_parse_modes_and_files(tmp_path):
    book, film = tmp_path / "libro.epub", tmp_path / "peli.mp4"
    book.touch()
    film.touch()
    assert parse_args([]) == (None, None)
    assert parse_args(["screen"]) == ("screen", None)
    assert parse_args(["watch"]) == ("video", None)
    assert parse_args(["read", str(book)]) == ("read", str(book))
    assert parse_args([str(film)]) == ("video", str(film))


@pytest.mark.parametrize("argv", [["nope"], ["screen", "x.pdf"], ["read", "missing.pdf"]])
def test_bad_arguments_exit(argv):
    with pytest.raises(SystemExit):
        parse_args(argv)


@pytest.mark.parametrize("argv", [["help"], ["--help"]])
def test_help_lists_the_commands(argv, capsys):
    with pytest.raises(SystemExit) as exit_info:
        parse_args(argv)
    assert exit_info.value.code == 0
    assert "immerse screen" in capsys.readouterr().out


def test_read_resumes_the_latest_document_or_asks(tmp_path):
    book, film = tmp_path / "libro.pdf", tmp_path / "peli.mp4"
    book.touch()
    film.touch()
    window = SimpleNamespace(
        user_data={"recent_files": [{"path": str(film), "type": "video"}, {"path": str(book), "type": "pdf"}]},
        workspace_controller=MagicMock(),
    )
    open_start_mode(window, "read")
    window.workspace_controller.on_recent_file_selected.assert_called_once_with(str(book), "pdf")
    window.user_data["recent_files"] = []
    open_start_mode(window, "video")
    window.workspace_controller.open_content_dialog.assert_called_once_with("video")


def test_second_start_resumes_the_mode_or_opens_the_file():
    window = MagicMock()
    open_again(window, None)
    window.mode_switch_controller.switch_to.assert_not_called()
    open_again(window, "read")
    window.mode_switch_controller.switch_to.assert_called_once_with(WorkspaceMode.PDF)
    open_again(window, "video", "/peli.mp4")
    window.workspace_controller.on_recent_file_selected.assert_called_once_with("/peli.mp4", "video")
    assert window.bring_forward.call_count == 3
