"""Pictures of a packaged app on a real screen: ``LanguageImmersionTools --pictures FOLDER``.

Opens every mode with the sample story and saves what the screen shows, to be looked at. The release workflow runs it on
the installed app in Windows. Needs an empty ``IMMERSION_DATA_DIR``, so that it can't touch anyone's own data. A video
``clip.mp4`` with ``clip.srt`` in FOLDER is shown too. Translations are made up; nothing needs the internet or Anki.
"""

from __future__ import annotations

import os
import threading
import time
import traceback
from pathlib import Path

LONGEST_SECONDS = 240


class _Translator:
    offline_available = False
    _WORDS = {"casa": "house", "grande": "big", "sano": "healthy", "hombre": "man"}

    def translate(self, text, *_args):
        return self._WORDS.get(text.lower().strip(".,"), "A translation of the text would be here.")

    def translate_batch_online(self, texts):
        return [self.translate(text) for text in texts]

    def alternatives(self, *_args):
        return []


class _Tour:
    def __init__(self, folder: Path, app, window):
        self.folder, self.app, self.window = folder, app, window
        self.lines: list[str] = []

    def wait(self, seconds: float = 0.0, until=None) -> None:
        end = time.monotonic() + (seconds or 30)
        while time.monotonic() < end and not (until and until()):
            self.app.processEvents()
            time.sleep(0.01)
        if until and not until():
            raise TimeoutError("nothing happened for too long")

    def picture(self, name: str) -> None:
        self.wait(0.8)
        self.app.primaryScreen().grabWindow(0).save(str(self.folder / f"{name}.png"))

    def step(self, name: str, work) -> None:
        try:
            work()
            self.picture(name)
            self.lines.append(f"ok      {name}")
        except Exception:
            self.lines.append(f"FAILED  {name}\n{traceback.format_exc()}")
            self.picture(f"{name}_failed")
        (self.folder / "pictures.txt").write_text("\n".join(self.lines) + "\n", encoding="utf-8")

    # ---- steps -------------------------------------------------------------------
    def setup_done(self) -> None:
        self.window.user_data["onboarding"]["setup_done"] = True
        self.window._set_appearance_mode("light")
        self.window.welcome_controller.refresh()

    def read(self) -> None:
        self.window.learning_language = "es"
        self.window.welcome_controller.open_sample()
        self.wait(until=lambda: self.window.pdf_controller.page_word_order)

    def click_word(self) -> None:
        from PySide6.QtCore import QPoint, Qt

        reader = self.window.pdf_controller
        x0, y0, x1, y1 = [word for word in reader.page_word_order if len(word[4]) > 4][10][:4]
        zoom = reader.zoom_factor
        reader.click_at(QPoint(int((x0 + x1) / 2 * zoom), int((y0 + y1) / 2 * zoom)), Qt.KeyboardModifier.NoModifier)
        self.wait(until=self.window.translation_popover.isVisible)

    def count_words(self) -> None:
        from immersion_app.core import samples

        self.window._close_popover()
        words = self.window.words_controller
        words.open(str(samples.sample_path("es")), "Las medias de los flamencos")
        self.wait(until=lambda: words.book.result is not None and not words.counting.running)

    def watch(self) -> None:
        self.window.words_controller.dialog.close()
        video = self.window.video_controller
        video.load_video(str(self.folder / "clip.mp4"))
        self.wait(1)
        video.toggle_play_pause()
        self.wait(until=lambda: video.current_subtitle)
        self.wait(1)

    def click_subtitle(self) -> None:
        from PySide6.QtCore import Qt

        self.window.video_controller.on_subtitle_click(1, Qt.KeyboardModifier.NoModifier)
        self.wait(until=self.window.translation_popover.isVisible)

    def look_up(self) -> None:
        from immersion_app.core.mode import WorkspaceMode

        self.window._clear_selection_state()
        self.window.mode_switch_controller.switch_to(WorkspaceMode.LOOKUP)

    def settings(self, page: str) -> None:
        controller = self.window.settings_controller
        if controller._dialog is None:
            controller.show_dialog()
        controller._dialog.show_page(page)

    def help(self) -> None:
        self.window.settings_controller._dialog.reject()
        self.window.help_controller.show()

    def screen_miner(self) -> None:
        """Real text recognition of a line shown by another window."""
        from PySide6.QtWidgets import QLabel

        from immersion_app.gui.controllers.screen_miner_controller import pixmap_to_png

        self.window.help_controller.dialog.close()
        self.subtitle = QLabel("La casa grande está junto al mar.")
        self.subtitle.setStyleSheet("background: black; color: white; font-size: 34px; padding: 24px;")
        self.subtitle.resize(self.subtitle.sizeHint())  # by itself it gets at most two thirds of the screen
        self.subtitle.move(60, 60)
        self.subtitle.show()
        workspace = self.window.screen_workspace_controller
        workspace.enter()
        self.wait(1)
        workspace.controller.read_image(pixmap_to_png(self.subtitle.grab()))
        self.wait(until=lambda: workspace.state.line)
        assert workspace.state.line == self.subtitle.text(), workspace.state.line

    def leave_screen_miner(self) -> None:
        self.subtitle.close()
        self.window.screen_workspace_controller.window.close()
        self.window._set_appearance_mode("dark")
        self.read()

    def run(self) -> int:
        self.wait(1.5)
        self.step("01_first_start", lambda: None)
        self.step("02_start_page", self.setup_done)
        self.step("03_reading", self.read)
        self.step("04_reading_word", self.click_word)
        self.step("05_words", self.count_words)
        if (self.folder / "clip.mp4").exists():
            self.step("06_video", self.watch)
            self.step("07_video_word", self.click_subtitle)
        self.step("08_lookup", self.look_up)
        for page in ("general", "reading", "translation", "anki", "log"):
            self.step(f"09_settings_{page}", lambda page=page: self.settings(page))
        self.step("10_help", self.help)
        self.step("11_screen_miner", self.screen_miner)
        self.step("12_reading_dark", self.leave_screen_miner)
        return int(any(line.startswith("FAILED") for line in self.lines))


def _give_up(folder: Path) -> None:
    (folder / "gave_up.txt").write_text("The app hung; pictures.txt has the last step that worked.\n", encoding="utf-8")
    os._exit(2)


def run(folder: str) -> int:
    from immersion_app.core.paths import DATA_DIR_ENV_VAR, DATA_ROOT, USER_STATE_PATH, ensure_runtime_dirs

    target = Path(folder).resolve()
    target.mkdir(parents=True, exist_ok=True)
    if not os.environ.get(DATA_DIR_ENV_VAR) or USER_STATE_PATH.exists():
        (target / "pictures.txt").write_text(f"{DATA_DIR_ENV_VAR} must name an empty folder, not {DATA_ROOT}\n", encoding="utf-8")
        return 2
    watchdog = threading.Timer(LONGEST_SECONDS, _give_up, [target])
    watchdog.daemon = True
    watchdog.start()

    from immersion_app import app as entry  # first: it chooses the media backend
    from PySide6.QtGui import QFontDatabase
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    app.setApplicationName("Language Immersion Tools")
    ensure_runtime_dirs()
    for font in (Path(__file__).parent / "gui" / "fonts").glob("Inter-*.ttf"):
        QFontDatabase.addApplicationFont(str(font))
    window = entry.UnifiedSentenceMinerWindow()
    window.translation_service._get_translation_backend = lambda: _Translator()
    window.showMaximized()
    code = _Tour(target, app, window).run()
    os._exit(code)  # nothing here is worth an orderly end
