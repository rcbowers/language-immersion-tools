"""Problem reports must never contain reading text; version comparison."""

import pytest

from immersion_app.core import problem_report
from immersion_app.core.update_check import UpdateCheckTask, is_newer

LOG = """\
[2026-12-01 10:00:00] [INFO    ] [immersion_app.core.anki:add_card:395] Adding Anki card: word='secreto'
[2026-12-01 10:00:01] [WARNING ] [immersion_app.core.translation_service:run:56] Prefetch translation failed for 'secreto': timeout
[2026-12-01 10:00:02] [ERROR   ] [immersion_app.core.anki:add_card:412] Failed to add card for word 'secreto': boom
Traceback (most recent call last):
  File "/home/maria/app/src/immersion_app/core/anki.py", line 405, in add_card
    raise ValueError("secreto")
  File "C:\\Users\\maria\\Lib\\site-packages\\requests\\api.py", line 59, in get
    return secreto
requests.exceptions.ConnectionError: could not send secreto
secreto on a line of its own
[2026-12-01 10:00:03] [DEBUG   ] [immersion_app.core.pdf_service:open:10] secreto.pdf
  File "/home/maria/secreto.py", line 1, in secreto
"""


def test_a_report_says_where_but_not_what(tmp_path):
    (tmp_path / "session_2026-12-01_100000.log").write_text(LOG, encoding="utf-8")
    report = problem_report.build_report({"Mode": "Reading"}, tmp_path)
    assert "secreto" not in report and "maria" not in report
    assert "Mode: Reading" in report
    assert "2026-12-01 10:00:01 WARNING immersion_app.core.translation_service:run:56" in report
    assert "immersion_app/core/anki.py:405 add_card" in report
    assert "site-packages/requests/api.py:59 get" in report
    assert "requests.exceptions.ConnectionError\n" in report + "\n"


def test_only_the_last_sessions_are_read(tmp_path):
    for day in range(1, 6):
        (tmp_path / f"session_2026-12-0{day}_100000.log").write_text(
            f"[2026-12-0{day} 10:00:00] [ERROR   ] [a.b:c:1] x\n", encoding="utf-8")
    assert [problem[:10] for problem in problem_report.recent_problems(tmp_path)] == ["2026-12-03", "2026-12-04", "2026-12-05"]


def test_no_logs(tmp_path):
    assert "No problems" in problem_report.build_report({}, tmp_path)


@pytest.mark.parametrize("tag, current, newer", [
    ("v0.10.0", "0.9.0", True), ("v0.10.0", "0.10.0", False), ("v1.0", "1.0.0", False), ("0.9.1", "0.10.0", False),
    ("v0.11.0-beta", "0.10.0", False), ("android-v2.0", "0.10.0", False), ("", "0.10.0", False),
])
def test_newer_versions(tag, current, newer):
    assert is_newer(tag, current) is newer


@pytest.mark.parametrize("answer, expected", [({"tag_name": "v99.0"}, ["99.0"]), ({"tag_name": "v0.0.1"}, []), ({}, []), ([], [])])
def test_the_update_check(monkeypatch, answer, expected):
    import requests

    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            return answer

    monkeypatch.setattr(requests, "get", lambda *_args, **_kwargs: Response())
    found, task = [], UpdateCheckTask()
    task.signals.found.connect(found.append)
    task.run()
    assert found == expected


def test_being_offline_is_silent(monkeypatch):
    import requests

    def offline(*_args, **_kwargs):
        raise requests.ConnectionError

    monkeypatch.setattr(requests, "get", offline)
    UpdateCheckTask().run()
