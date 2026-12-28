"""Starting the app without a terminal."""

import logging
import os
import subprocess
import sys

import pytest

from immersion_app import app as app_module
from immersion_app.core import detach, logging_config, paths


@pytest.fixture
def launched(monkeypatch, tmp_path):
    """Record what would be started; logs go to a temporary folder."""
    calls = []
    monkeypatch.setattr(paths, "LOG_DIR", tmp_path / "logs")
    monkeypatch.setattr(detach.subprocess, "Popen", lambda command, **options: calls.append((command, options)))
    monkeypatch.setattr(detach, "_has_terminal", lambda: True)
    monkeypatch.delenv(detach.DETACH_ENV_VAR, raising=False)
    return calls


def test_stays_attached_unless_asked(launched):
    assert detach.detach_if_requested(["screen"]) is False
    assert launched == []


def test_restarts_in_its_own_session_with_the_same_arguments(launched, monkeypatch):
    monkeypatch.setenv(detach.DETACH_ENV_VAR, "1")
    assert detach.detach_if_requested(["read", "libro.epub"]) is True
    (command, options), = launched
    assert command == [sys.executable, "-m", "immersion_app.app", "read", "libro.epub"]
    assert options["start_new_session"] is True
    assert options["stdin"] == subprocess.DEVNULL
    assert options["stderr"].name == str(paths.LOG_DIR / "launcher.log")
    assert detach.DETACH_ENV_VAR not in os.environ  # or the copy would detach again


def test_main_exits_after_detaching(launched, monkeypatch):
    monkeypatch.setenv(detach.DETACH_ENV_VAR, "1")
    monkeypatch.setattr(app_module, "QApplication", lambda argv: pytest.fail("the first process opened the app"))
    assert app_module.main(["screen"]) == 0
    assert len(launched) == 1


@pytest.mark.parametrize("argv", [["nope"], ["read", "missing.pdf"], ["help"]])
def test_mistakes_and_help_never_detach(launched, monkeypatch, argv):
    monkeypatch.setenv(detach.DETACH_ENV_VAR, "1")
    with pytest.raises(SystemExit):
        app_module.main(argv)
    assert launched == []


@pytest.mark.skipif(sys.platform == "win32", reason="only run_immersion.sh detaches, and Windows calls NUL a terminal")
def test_without_a_terminal_output_goes_to_the_launcher_log(tmp_path):
    code = (
        "import os; from immersion_app.core.detach import detach_if_requested\n"
        "assert detach_if_requested([]) is False\n"
        "os.write(2, b'native message'); raise RuntimeError('crash')"
    )
    env = {**os.environ, "IMMERSION_DATA_DIR": str(tmp_path), "IMMERSION_DETACH": "1",
           "PYTHONPATH": str(paths.SRC_ROOT)}
    done = subprocess.run([sys.executable, "-c", code], env=env, stdin=subprocess.DEVNULL, capture_output=True)
    log = (tmp_path / "logs" / "launcher.log").read_text(encoding="utf-8")
    assert "native message" in log and "RuntimeError: crash" in log
    assert done.stderr == b""


def test_logging_works_without_a_console(monkeypatch, tmp_path):
    monkeypatch.setattr(paths, "LOG_DIR", tmp_path)
    monkeypatch.setattr(logging_config, "LOG_DIR", tmp_path)
    monkeypatch.setattr(sys, "stdout", None)
    monkeypatch.setattr(sys, "stderr", None)
    root = logging.getLogger()
    handlers, level = root.handlers[:], root.level
    try:
        detach.ensure_output_streams()
        logging_config.setup_logging()
        logging.getLogger("test").warning("hello")
        print("printed")
    finally:
        for handler in root.handlers:
            if handler not in handlers:
                handler.close()
        root.handlers[:] = handlers
        root.setLevel(level)
        sys.stderr.close()
    log = (tmp_path / "launcher.log").read_text(encoding="utf-8")
    assert "hello" in log and "printed" in log


def test_a_large_launcher_log_starts_over(monkeypatch, tmp_path):
    monkeypatch.setattr(paths, "LOG_DIR", tmp_path)
    log = tmp_path / "launcher.log"
    log.write_text("earlier crash\n")
    detach._open_launcher_log().close()
    assert log.read_text() == "earlier crash\n"
    log.write_bytes(b"x" * (detach.MAX_LAUNCHER_LOG_BYTES + 1))
    detach._open_launcher_log().close()
    assert log.read_text() == ""
