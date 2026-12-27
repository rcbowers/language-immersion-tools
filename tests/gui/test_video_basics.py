"""Pausing on a word, line keys, remembered speed and volume, Esc, and generating subtitles."""

from __future__ import annotations

import sys
from types import ModuleType, SimpleNamespace

import pytest
from PySide6.QtMultimedia import QMediaPlayer
from PySide6.QtWidgets import QWidget

from immersion_app.core.mode import WorkspaceMode
from immersion_app.core.selection_state import SelectionState
from immersion_app.core.video_service import VideoService
from immersion_app.gui.controllers import subtitle_generation_controller as sgc
from immersion_app.gui.controllers import video_controller as vc
from immersion_app.gui.widgets.transport_bar import TransportBar
from immersion_app.integrations import subtitle_generation as sg
from immersion_app.media.subtitle_parser import SRTParser

PLAYING, PAUSED = QMediaPlayer.PlaybackState.PlayingState, QMediaPlayer.PlaybackState.PausedState
SRT = "1\n00:00:01,000 --> 00:00:02,000\nHola mundo\n\n2\n00:00:03,000 --> 00:00:04,000\nAdiós\n"


class _Player:
    PlaybackState = QMediaPlayer.PlaybackState

    def __init__(self):
        self.state, self.at, self.rate, self.log = PLAYING, 1500, None, []

    def playbackState(self):
        return self.state

    def position(self):
        return self.at

    def setPosition(self, ms):
        self.at = ms

    def setPlaybackRate(self, rate):
        self.rate = rate

    def play(self):
        self.state = PLAYING
        self.log.append("play")

    def pause(self):
        self.state = PAUSED
        self.log.append("pause")


@pytest.fixture
def video(qtbot, monkeypatch):
    saves = []
    monkeypatch.setattr(vc, "save_user_data", saves.append)
    bar = TransportBar()
    qtbot.addWidget(bar)
    selection = SelectionState()
    window = SimpleNamespace(
        media_player=_Player(), audio_output=SimpleNamespace(setVolume=lambda v: volumes.append(v)),
        user_data={"preferences": {}}, mode_manager=SimpleNamespace(current_mode=WorkspaceMode.VIDEO),
        selection=selection, transport_bar=bar, _clean_word=lambda w: w, _fmt_ms=str,
        subtitle_label=SimpleNamespace(highlight_word_range=lambda *a: None),
        translation_popover=SimpleNamespace(isVisible=lambda: False),
    )
    volumes = []
    mining = SimpleNamespace(request_translation=lambda text: None, edit_dialog=None)
    service = VideoService()
    service.subtitle_parser = SRTParser.from_text(SRT)
    controller = vc.VideoController(window, service, mining)
    controller.current_subtitle = service.subtitle_parser.subtitles[0]
    # As in the window: a selection without a translation closes the popover.
    selection.selection_changed.connect(controller.resume_after_lookup)
    return SimpleNamespace(c=controller, w=window, p=window.media_player, mining=mining, volumes=volumes, saves=saves, bar=bar)


def _click(video, index=0):
    from PySide6.QtCore import Qt

    video.c.on_subtitle_click(index, Qt.KeyboardModifier.NoModifier)


def test_clicking_words_pauses_until_the_translation_is_closed(video):
    _click(video)
    _click(video, 1)
    assert video.p.log == ["pause"]  # the second word didn't start it in between
    video.c.resume_after_lookup()
    video.c.resume_after_lookup()
    assert video.p.log == ["pause", "play"]


def test_a_video_the_user_paused_stays_paused(video):
    video.p.state = PAUSED
    _click(video)
    video.c.resume_after_lookup()
    assert video.p.log == []


def test_the_play_button_and_other_modes_win_over_resuming(video):
    _click(video)
    video.c.toggle_play_pause()
    video.c.toggle_play_pause()
    video.c.resume_after_lookup()
    assert video.p.log == ["pause", "play", "pause"]
    video.p.state = PLAYING
    _click(video)
    video.w.mode_manager.current_mode = WorkspaceMode.PDF
    video.c.resume_after_lookup()
    assert video.p.state == PAUSED


def test_pausing_can_be_turned_off(video):
    video.w.user_data["preferences"]["pause_on_click"] = False
    _click(video)
    assert video.p.log == []


@pytest.mark.parametrize("cancelled", [True, False])
def test_editing_a_card_from_a_paused_word(video, cancelled):
    _click(video)
    video.mining.edit_dialog = object()
    video.c.resume_after_lookup()  # the popover closes for the dialog
    video.c.pause_for_editing()
    assert video.p.log == ["pause"]
    video.mining.edit_dialog = None
    video.w.translation_popover.isVisible = lambda: cancelled
    video.c.resume_after_editing()
    assert video.p.state == (PAUSED if cancelled else PLAYING)
    video.c.resume_after_lookup()
    assert video.p.state == PLAYING


def test_line_keys_follow_the_subtitle_offset(video):
    video.c.video_service.set_offset(500)
    video.c.go_to_subtitle(1)
    assert video.p.at == 3500
    video.p.at = 3480  # a seek may land slightly early
    video.c.go_to_subtitle(1)
    assert video.p.at == 3480  # that was the last line
    video.c.go_to_subtitle(-1)
    assert video.p.at == 1500


def test_speed_and_volume_are_remembered_and_restored(video, qtbot):
    video.c.set_speed(1.25)
    video.c.set_volume(40)
    assert video.w.user_data["preferences"] == {"video_playback_speed": 1.25, "video_volume": 40}
    assert video.saves == []  # not for every step of the slider
    qtbot.waitUntil(lambda: len(video.saves) == 1, timeout=3000)
    fresh = _Player()
    video.w.media_player = fresh
    video.bar.speed_combo.setCurrentText("2x")
    video.c.apply_playback_preferences()
    assert fresh.rate == 1.25 and video.volumes[-1] == 0.4
    assert video.bar.speed_combo.currentText() == "1.25x" and video.bar.volume_slider.value() == 40


# --- generating subtitles --------------------------------------------------


@pytest.fixture
def whisper(monkeypatch, tmp_path):
    """A stand-in with Whisper's structure: it reports through the tqdm in its own modules."""
    package, transcribe, torch = ModuleType("whisper"), ModuleType("whisper.transcribe"), ModuleType("torch")
    package.tqdm, transcribe.tqdm = "bar", SimpleNamespace(tqdm="bar")
    torch.cuda = SimpleNamespace(is_available=lambda: False)

    class Model:
        def transcribe(self, path, language, fp16):
            with transcribe.tqdm.tqdm(total=100, unit="frames", disable=False) as bar:
                for _ in range(4):
                    bar.update(25)
            return {"segments": [{"start": 1, "end": 2.5, "text": " Hola "}, {"start": 3, "end": 4, "text": " "}]}

    def load_model(name, device):
        with package.tqdm(total=10, ncols=80) as bar:
            bar.update(10)
        return Model()

    package.load_model = load_model
    for name, module in (("whisper", package), ("whisper.transcribe", transcribe), ("torch", torch)):
        monkeypatch.setitem(sys.modules, name, module)
    video = tmp_path / "film.mp4"
    video.touch()
    return SimpleNamespace(video=str(video), package=package, transcribe=transcribe)


def test_generation_reports_real_progress(whisper, tmp_path):
    steps = []
    path = sg.generate_srt_from_video(whisper.video, on_progress=lambda *step: steps.append(step))
    assert steps == [("load", -1), ("download", 1.0), ("transcribe", 0),
                     ("transcribe", .25), ("transcribe", .5), ("transcribe", .75), ("transcribe", 1.0)]
    assert (tmp_path / "film.srt").read_text() == "1\n00:00:01,000 --> 00:00:02,500\nHola\n\n"
    assert path.endswith("film.srt")
    assert whisper.package.tqdm == "bar" and whisper.transcribe.tqdm.tqdm == "bar"  # put back


def test_cancelling_stops_midway_and_writes_nothing(whisper, tmp_path):
    steps = []
    with pytest.raises(sg.GenerationCancelled):
        sg.generate_srt_from_video(whisper.video, on_progress=lambda *step: steps.append(step),
                                   is_cancelled=lambda: ("transcribe", .5) in steps)
    assert steps[-1] == ("transcribe", .5) and not list(tmp_path.glob("*.srt*"))


def test_remaining_time():
    now = [0.0]
    remaining = sg.RemainingTime(lambda: now[0])
    assert remaining.text(0) == ""
    now[0] = 60
    assert remaining.text(0.25) == "about 3 min left" and remaining.text(0.9) == "less than a minute left"


class _Pool:
    def __init__(self):
        self.tasks = []

    def start(self, task):
        self.tasks.append(task)


@pytest.fixture
def generation(qtbot, whisper, monkeypatch):
    class Window(QWidget):
        learning_language = "es"

        def __init__(self):
            super().__init__()
            self.status = []

        def _set_status(self, message, level="info", timeout_ms=None):
            self.status.append(message)

    window = Window()
    qtbot.addWidget(window)
    loaded, errors = [], []
    monkeypatch.setattr(sgc.QMessageBox, "critical", lambda *args: errors.append(args[-1]))
    video = SimpleNamespace(current_video_path=whisper.video, load_subtitles=loaded.append)
    controller = sgc.SubtitleGenerationController(window, video, _Pool())
    controller.open()
    return SimpleNamespace(c=controller, window=window, video=video, loaded=loaded, errors=errors)


def test_dialog_stays_until_the_subtitles_are_loaded(generation):
    dialog = generation.c.dialog
    assert dialog.selected_language() == "es" and dialog.selected_model() == "base"
    dialog.start_button.click()
    assert dialog.isVisible() and dialog.progress_bar.isVisible()
    seen = []
    generation.c._worker.signals.progress.connect(lambda *_: seen.append(dialog.progress_bar.value()))
    generation.c._thread_pool.tasks[0].run()
    assert seen[-4:] == [25, 50, 75, 100]
    assert not dialog.isVisible() and len(generation.loaded) == 1 and "film.srt" in generation.window.status[-1]


def test_closing_the_dialog_keeps_working_and_reopening_shows_it(generation):
    dialog = generation.c.dialog
    dialog.start_button.click()
    dialog.close()
    assert "still being generated" in generation.window.status[-1]
    generation.c.open()
    assert generation.c.dialog is dialog and dialog.isVisible()
    generation.video.current_video_path = "/other.mp4"
    generation.c._thread_pool.tasks[0].run()
    assert generation.loaded == []  # not put on another video


def test_cancel_and_failure_are_reported(generation, monkeypatch):
    generation.c.dialog.start_button.click()
    generation.c.dialog.cancel_button.click()
    generation.c._thread_pool.tasks.pop().run()
    assert "cancelled" in generation.window.status[-1] and generation.errors == []

    def fail(*args, **kwargs):
        raise RuntimeError("no sound in this file")

    monkeypatch.setattr(sg, "generate_srt_from_video", fail)
    generation.c.open()
    generation.c.dialog.start_button.click()
    generation.c._thread_pool.tasks.pop().run()
    assert generation.errors == ["no sound in this file"]


def test_menu_says_what_is_missing(qtbot, monkeypatch):
    monkeypatch.setattr(sgc, "missing_requirement", lambda: "Whisper")
    bar = TransportBar()
    qtbot.addWidget(bar)
    bar.set_generation_note(sgc.SubtitleGenerationController.explain_missing())
    assert not bar.generate_action.isEnabled() and "needs Whisper" in bar.generate_action.text()
    bar.set_generation_note("")
    assert bar.generate_action.isEnabled()
