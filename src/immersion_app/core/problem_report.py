"""The text of a problem report: what went wrong and where, never what you were reading.

Log messages can hold words, sentences and file names, so none is copied. The time, the
place in the code and the kind of error are enough to find a problem.
"""

from __future__ import annotations

import platform
import re
from pathlib import Path
from urllib.parse import urlencode

from immersion_app import __version__
from immersion_app.core.paths import LOG_DIR

ISSUES_URL = "https://github.com/rcbowers/language-immersion-tools/issues/new"
_MAX_PROBLEMS = 25
_SESSIONS = 3  # a crash is in the log of the session before this one
_ENTRY = re.compile(r"\[([\d-]+ [\d:]+)\] \[(WARNING|ERROR|CRITICAL) *\] \[([\w.<>]+:[\w<>]+:\d+)\]")
_ANY_ENTRY = re.compile(r"\[[\d-]+ [\d:]+\] \[[A-Z]+ *\] \[")
_FRAME = re.compile(r'\s+File "([^"]+)", line (\d+), in ([\w<>]+)\s*$')
_ERROR = re.compile(r"([A-Za-z_][\w.]*(?:Error|Exception|Timeout|Interrupt|Exit|Warning))(?::|$)")


def _module(path: str) -> str:
    """The part of a source path below the package, or just the file name."""
    parts = re.split(r"[\\/]", path)
    for root in ("immersion_app", "site-packages"):
        if root in parts:
            return "/".join(parts[parts.index(root):])
    return parts[-1]


def problems(log_text: str) -> list[str]:
    """Warnings and errors of a log, without their messages."""
    found: list[list[str]] = []
    in_problem = False
    for line in log_text.splitlines():
        if entry := _ENTRY.match(line):
            found.append([f"{entry[1]} {entry[2]} {entry[3]}"])
            in_problem = True
        elif _ANY_ENTRY.match(line):
            in_problem = False
        elif in_problem and (frame := _FRAME.match(line)):
            found[-1].append(f"    {_module(frame[1])}:{frame[2]} {frame[3]}")
        elif in_problem and (error := _ERROR.match(line)):
            found[-1].append(f"    {error[1]}")
    return ["\n".join(lines) for lines in found]


def recent_problems(log_dir: Path | None = None) -> list[str]:
    logs = sorted((log_dir or LOG_DIR).glob("session_*.log"))[-_SESSIONS:]
    found: list[str] = []
    for log in logs:
        try:
            found += problems(log.read_text(encoding="utf-8", errors="replace"))
        except OSError:
            continue
    return found[-_MAX_PROBLEMS:]


def build_report(details: dict[str, str], log_dir: Path | None = None) -> str:
    """``details``: settings that help, such as the mode and languages."""
    lines = [f"Language Immersion Tools {__version__}", f"{platform.system()} {platform.release()}, Python {platform.python_version()}"]
    lines += [f"{name}: {value}" for name, value in details.items()]
    found = recent_problems(log_dir)
    lines += ["", "Recent problems:" if found else "No problems in the logs.", *found]
    return "\n".join(lines)


def issue_url() -> str:
    """A new issue with headings to fill in. The report is pasted by the user, so nothing is sent by the app."""
    body = "**What did you do?**\n\n\n**What happened, and what did you expect?**\n\n\n**Report** (paste it here)\n\n```\n\n```\n"
    return f"{ISSUES_URL}?{urlencode({'body': body})}"
