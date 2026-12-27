"""Video subtitle state service."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QObject, Signal

from immersion_app.core.tokenizer import UNSPACED_LANGUAGES, tokenize
from immersion_app.media.subtitle_parser import SRTParser, SRTSubtitle, SubtitleWord


_SEEK_TOLERANCE_MS = 50


class VideoService(QObject):
    subtitles_loaded = Signal(int)
    subtitles_cleared = Signal()

    def __init__(self, subtitle_offset_ms: int = 0, parent: QObject | None = None):
        super().__init__(parent)
        self.subtitle_parser: SRTParser | None = None
        self.current_srt_path = ""
        self.subtitle_offset_ms = subtitle_offset_ms
        self.language = ""

    def load_subtitles(self, srt_path: str):
        self.subtitle_parser = SRTParser.from_file(srt_path)
        self.current_srt_path = srt_path
        self.subtitles_loaded.emit(len(self.subtitle_parser.subtitles))
        return self.subtitle_parser

    def clear_subtitles(self):
        self.subtitle_parser = None
        self.current_srt_path = ""
        self.subtitles_cleared.emit()

    def set_language(self, language: str):
        """The language subtitles are in, which decides how lines are split into words."""
        self.language = language

    def _split_words(self, subtitle: SRTSubtitle) -> None:
        """Split a line without spaces when it is first shown (the parser splits at spaces)."""
        language = self.language if self.language in UNSPACED_LANGUAGES else ""
        if subtitle.split_for == language:
            return
        subtitle.split_for = language
        if language:
            subtitle.words = [SubtitleWord(t.text, t.start, t.end) for t in tokenize(subtitle.text, language)]
        else:
            subtitle.words = SRTParser._extract_words(subtitle.text)

    def subtitle_at_position(self, position_ms: int):
        if self.subtitle_parser is None:
            return None
        lookup_position = max(0, position_ms - self.subtitle_offset_ms)
        subtitle = self.subtitle_parser.get_subtitle_at_time(lookup_position)
        if subtitle is not None:
            self._split_words(subtitle)
        return subtitle

    def neighbour_start(self, position_ms: int, step: int) -> int | None:
        """Where the next (``step`` 1) or previous (-1) line starts in the video, or ``None``."""
        if self.subtitle_parser is None:
            return None
        # A seek can land a little before the start it aimed at.
        subtitle = self.subtitle_parser.neighbour(position_ms - self.subtitle_offset_ms + _SEEK_TOLERANCE_MS, step)
        return None if subtitle is None else max(0, subtitle.start_ms + self.subtitle_offset_ms)

    def set_offset(self, milliseconds: int):
        self.subtitle_offset_ms = milliseconds

    def resolve_selection_range(
        self,
        token_index: int,
        shift_pressed: bool,
        current_anchor: tuple[int, int] | None,
        subtitle_index: int,
        token_count: int,
    ):
        if not shift_pressed or current_anchor is None or current_anchor[0] != subtitle_index:
            return [token_index], (subtitle_index, token_index)
        anchor_index = max(0, min(current_anchor[1], token_count - 1))
        start = min(anchor_index, token_index)
        end = max(anchor_index, token_index)
        return list(range(start, end + 1)), current_anchor

    def source_subtitle_name(self) -> str:
        return Path(self.current_srt_path).name if self.current_srt_path else ""
