"""PyInstaller entry point. Kept outside the package so the spec has a plain script to freeze."""

import os
import sys

# A windowed (no-console) build has no stdout/stderr; logging and print() would fail.
for _name in ("stdout", "stderr"):
    if getattr(sys, _name) is None:
        setattr(sys, _name, open(os.devnull, "w", encoding="utf-8"))

if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--count-words":  # started by the window; needs no window itself
        from immersion_app.core.word_count_job import main as count_words

        raise SystemExit(count_words(sys.argv[2]))
    if len(sys.argv) == 3 and sys.argv[1] == "--self-test":
        from immersion_app.self_test import run

        raise SystemExit(run(sys.argv[2]))
    if len(sys.argv) == 3 and sys.argv[1] == "--pictures":
        from immersion_app.picture_tour import run

        raise SystemExit(run(sys.argv[2]))
    from immersion_app.app import main

    raise SystemExit(main())
