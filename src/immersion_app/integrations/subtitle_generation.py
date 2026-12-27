"""Whisper subtitle generation for local video files, with progress and cancelling."""

from __future__ import annotations

import importlib.util
import logging
import os
import shutil
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Callable

from PySide6.QtCore import QObject, QRunnable, Signal

from immersion_app.core.signals import safe_emit

logger = logging.getLogger(__name__)


class GenerationCancelled(Exception):
    pass


def missing_requirement() -> str:
    """What has to be installed before subtitles can be generated; empty if nothing."""
    if importlib.util.find_spec("whisper") is None:
        return "Whisper"
    return "" if shutil.which("ffmpeg") else "FFmpeg"


def _format_srt_timestamp(seconds):
    total_ms = int(max(0, seconds) * 1000)
    ms = total_ms % 1000
    total_seconds = total_ms // 1000
    s = total_seconds % 60
    total_minutes = total_seconds // 60
    m = total_minutes % 60
    h = total_minutes // 60
    return f"{h:02}:{m:02}:{s:02},{ms:03}"


def _progress_bar(on_progress: Callable[[float], None], is_cancelled: Callable[[], bool]):
    """A stand-in for the ``tqdm`` bar Whisper updates after every half minute of audio."""

    class Bar:
        def __init__(self, *_args, total=None, **_options):
            self._total, self._done = total, 0

        def __enter__(self):
            return self

        def __exit__(self, *_error):
            return False

        def update(self, amount=1):
            if is_cancelled():
                raise GenerationCancelled
            self._done += amount
            if self._total:
                on_progress(min(1.0, self._done / self._total))

    return Bar


def write_srt(segments, output_path: str) -> None:
    partial_path = f"{output_path}.part"  # an interrupted write must not cost an existing file
    number = 0
    with open(partial_path, "w", encoding="utf-8") as handle:
        for segment in segments:
            text = (segment.get("text") or "").strip()
            if not text:
                continue
            number += 1
            start = _format_srt_timestamp(segment.get("start", 0.0))
            end = _format_srt_timestamp(segment.get("end", 0.0))
            handle.write(f"{number}\n{start} --> {end}\n{text}\n\n")
    os.replace(partial_path, output_path)


def generate_srt_from_video(
    video_path, output_path=None, model_size="base", language: str | None = "es",
    on_progress: Callable[[str, float], None] = lambda step, share: None,
    is_cancelled: Callable[[], bool] = lambda: False,
) -> str:
    """Write subtitles for ``video_path``. ``language`` ``None`` lets Whisper detect it.

    ``on_progress(step, share)``: ``step`` is ``download``, ``load`` or ``transcribe``; ``share``
    is 0-1, or -1 while it is unknown. Raises :class:`GenerationCancelled` soon after
    ``is_cancelled()`` turns true.
    """
    if not os.path.exists(video_path):
        raise FileNotFoundError(f"Video file not found: {video_path}")
    output_path = str(output_path or Path(video_path).with_suffix(".srt"))
    logger.info("Generating subtitles: video=%s, model=%s, language=%s", video_path, model_size, language)
    on_progress("load", -1)

    import torch
    import whisper

    # The function whisper.transcribe hides the module of that name.
    transcribe_module = sys.modules["whisper.transcribe"]
    download_bar, transcribe_bars = whisper.tqdm, transcribe_module.tqdm
    whisper.tqdm = _progress_bar(lambda share: on_progress("download", share), is_cancelled)
    transcribe_module.tqdm = SimpleNamespace(
        tqdm=_progress_bar(lambda share: on_progress("transcribe", share), is_cancelled))
    try:
        device = "cuda" if torch.cuda.is_available() else "cpu"
        model = whisper.load_model(model_size, device=device)
        if is_cancelled():
            raise GenerationCancelled
        on_progress("transcribe", 0)
        result = model.transcribe(str(video_path), language=language, fp16=device == "cuda")
    finally:
        whisper.tqdm, transcribe_module.tqdm = download_bar, transcribe_bars
    segments = result.get("segments", [])
    write_srt(segments, output_path)
    logger.info("Subtitles saved: %s (%d segments)", output_path, len(segments))
    return output_path


class SubtitleGenerationSignals(QObject):
    progress = Signal(str, float)  # (step, share or -1)
    finished = Signal(str)  # path
    failed = Signal(str)
    cancelled = Signal()


class SubtitleGeneratorWorker(QRunnable):
    def __init__(self, video_path: str, model_size: str, language: str | None, output_path: str):
        super().__init__()
        self.video_path = video_path
        self.model_size = model_size
        self.language = language
        self.output_path = output_path
        self.signals = SubtitleGenerationSignals()
        self._cancel = threading.Event()

    def cancel(self) -> None:
        self._cancel.set()

    @property
    def is_cancelled(self) -> bool:
        return self._cancel.is_set()

    def run(self):
        try:
            path = generate_srt_from_video(
                self.video_path, self.output_path, self.model_size, self.language,
                on_progress=lambda step, share: safe_emit(self.signals.progress, step, share),
                is_cancelled=self._cancel.is_set,
            )
        except GenerationCancelled:
            safe_emit(self.signals.cancelled)
        except Exception as exc:
            logger.error("Subtitle generation failed for %s: %s", self.video_path, exc, exc_info=True)
            safe_emit(self.signals.failed, str(exc))
        else:
            safe_emit(self.signals.finished, path)


class RemainingTime:
    """Estimates the time left from how fast the share done has grown."""

    def __init__(self, clock: Callable[[], float] = time.monotonic):
        self._clock = clock
        self._started: float | None = None

    def text(self, share: float) -> str:
        now = self._clock()
        if self._started is None:
            self._started = now
        elapsed = now - self._started
        if share < 0.03 or elapsed < 5:
            return ""
        minutes = elapsed * (1 - share) / share / 60
        return "less than a minute left" if minutes < 1 else f"about {round(minutes)} min left"
