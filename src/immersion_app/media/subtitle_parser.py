"""Reading subtitle files (SRT, WebVTT, ASS/SSA) in whatever encoding they come, and looking up lines."""

from __future__ import annotations

from dataclasses import dataclass
import bisect
import codecs
import html
import logging
from pathlib import Path
import re

logger = logging.getLogger(__name__)

SUBTITLE_SUFFIXES = (".srt", ".ass", ".ssa", ".vtt")  # in order of preference beside a video

_BOMS = (
    (codecs.BOM_UTF8, "utf-8"), (codecs.BOM_UTF32_LE, "utf-32-le"), (codecs.BOM_UTF32_BE, "utf-32-be"),
    (codecs.BOM_UTF16_LE, "utf-16-le"), (codecs.BOM_UTF16_BE, "utf-16-be"),
)
_MIN_EAST_ASIAN_BYTES = 12  # fewer say nothing: “Sí” is two pairs of high bytes too
_HIGH_RUN = re.compile(rb"[\x80-\xff]+")
_KANA = re.compile("[\u3041-\u30ff]")
_HANZI = re.compile("[\u3400-\u9fff]")


def _try_decode(data: bytes, encoding: str) -> str | None:
    try:
        return data.decode(encoding)
    except UnicodeDecodeError:
        return None


def _decode_east_asian(data: bytes) -> str | None:
    """Japanese or Chinese text in an old encoding, or ``None`` if it doesn't look like either."""
    japanese = [text for name in ("cp932", "euc_jp") if (text := _try_decode(data, name)) is not None]
    best = max(japanese, key=lambda text: len(_KANA.findall(text)), default="")
    foreign = sum(1 for char in best if char > "\x7f")
    if foreign and len(_KANA.findall(best)) >= 0.2 * foreign:
        return best

    def common_share(text: str) -> float:
        """How many of the characters are everyday simplified ones; a wrong decoding hits rare ones."""
        hanzi = _HANZI.findall(text)
        return sum(1 for char in hanzi if _encodes(char, "gb2312")) / len(hanzi) if hanzi else 0.0

    simplified, traditional = _try_decode(data, "gb18030"), _try_decode(data, "big5")
    if simplified is not None and (traditional is None or common_share(simplified) >= 0.9):
        return simplified
    return traditional


def _encodes(char: str, encoding: str) -> bool:
    try:
        char.encode(encoding)
    except UnicodeEncodeError:
        return False
    return True


def decode_subtitles(data: bytes) -> str:
    """Text of a subtitle file: Unicode, else an old East Asian encoding, else Western European."""
    for bom, encoding in _BOMS:
        if data.startswith(bom):
            return data[len(bom):].decode(encoding, errors="replace")
    if data[:200].count(0) > len(data[:200]) // 4:  # UTF-16 without a mark: every other byte is zero
        return data.decode("utf-16-be" if data[:1] == b"\0" else "utf-16-le", errors="replace")
    if (text := _try_decode(data, "utf-8")) is not None:
        return text
    # In Western text accented letters stand alone; East Asian characters come as runs of high bytes.
    runs = [len(run) for run in _HIGH_RUN.findall(data)]
    if sum(runs) >= _MIN_EAST_ASIAN_BYTES and sum(length for length in runs if length > 1) > sum(runs) / 2:
        if (text := _decode_east_asian(data)) is not None:
            return text
    return data.decode("cp1252", errors="replace")


@dataclass
class SubtitleWord:
    word: str
    start: int
    end: int


@dataclass
class SRTSubtitle:
    index: int
    start_ms: int
    end_ms: int
    text: str
    words: list[SubtitleWord]
    split_for: str = ""  # the language its words were split for; empty: at spaces


class SRTParser:
    """The lines of one subtitle file, whichever format it has."""

    TIMESTAMP_RE = re.compile(r"(?:(\d{1,3}):)?(\d{1,2}):(\d{2})[,.](\d{1,3})")
    _TAG_RE = re.compile(r"</?[a-zA-Z][^<>]*>|<\d[\d:.]*>|\{\\[^{}]*\}")

    def __init__(self, subtitles=None):
        self.subtitles = subtitles or []
        self._starts = [s.start_ms for s in self.subtitles]
        self._latest_ends = []  # end of the longest-lasting line up to each position
        for subtitle in self.subtitles:
            self._latest_ends.append(max(subtitle.end_ms, self._latest_ends[-1] if self._latest_ends else 0))

    @classmethod
    def parse_timestamp(cls, value):
        match = cls.TIMESTAMP_RE.fullmatch(value.strip())
        if not match:
            raise ValueError(f"Invalid subtitle timestamp: {value}")
        hh, mm, ss, fraction = match.groups()
        return ((int(hh or 0) * 60 + int(mm)) * 60 + int(ss)) * 1000 + int(fraction.ljust(3, "0"))

    @classmethod
    def _extract_words(cls, text):
        words = []
        for match in re.finditer(r"\b[^\W_]+\b", text, flags=re.UNICODE):
            words.append(SubtitleWord(word=match.group(0), start=match.start(), end=match.end()))
        return words

    @classmethod
    def _plain(cls, text: str) -> str:
        """``text`` without formatting tags."""
        return " ".join(html.unescape(cls._TAG_RE.sub("", text)).split())

    @classmethod
    def _subtitle(cls, index: int, start_ms: int, end_ms: int, text: str) -> SRTSubtitle:
        return SRTSubtitle(index, start_ms, end_ms, text, cls._extract_words(text))

    @classmethod
    def from_file(cls, path):
        logger.info(f"Loading subtitle file: {path}")
        try:
            parser = cls.from_text(decode_subtitles(Path(path).read_bytes()))
            logger.info(f"Subtitle file loaded: {len(parser.subtitles)} entries parsed from {path}")
            return parser
        except Exception as e:
            logger.error(f"Failed to load subtitle file {path}: {e}", exc_info=True)
            raise

    @classmethod
    def from_text(cls, content):
        content = content.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n").strip()
        is_ass = re.search(r"^\[(Script Info|Events)\]", content, re.MULTILINE | re.IGNORECASE)
        subtitles = cls._from_ass(content) if is_ass else cls._from_blocks(content)
        subtitles.sort(key=lambda s: s.start_ms)
        return cls(subtitles)

    @classmethod
    def _from_blocks(cls, content: str) -> list[SRTSubtitle]:
        """SRT and WebVTT: blocks of an optional name, a timing line and text."""
        subtitles = []
        for block in re.split(r"\n[ \t]*\n", content):
            lines = [line for line in block.split("\n") if line.strip()]
            timing_at = next((i for i, line in enumerate(lines[:2]) if "-->" in line), None)
            if timing_at is None:
                continue
            index = len(subtitles) + 1
            if timing_at == 1 and lines[0].strip().isdecimal():
                index = int(lines[0])
            start_text, end_text = lines[timing_at].split("-->", 1)
            try:
                start_ms = cls.parse_timestamp(start_text)
                end_ms = cls.parse_timestamp(end_text.split()[0])
            except (ValueError, IndexError):
                continue
            if text := cls._plain(" ".join(lines[timing_at + 1:])):
                subtitles.append(cls._subtitle(index, start_ms, end_ms, text))
        return subtitles

    @classmethod
    def _from_ass(cls, content: str) -> list[SRTSubtitle]:
        """Advanced SubStation: comma-separated ``Dialogue:`` lines in the order ``Format:`` gives."""
        columns = ["layer", "start", "end", "style", "name", "marginl", "marginr", "marginv", "effect", "text"]
        in_events = False
        cues: dict[tuple[int, int], list[str]] = {}
        for line in content.split("\n"):
            line = line.strip()
            if line.startswith("["):
                in_events = line.lower() == "[events]"
            kind, _, rest = line.partition(":")
            if not in_events or not rest:
                continue
            if kind.lower() == "format":
                columns = [name.strip().lower() for name in rest.split(",")]
            elif kind.lower() == "dialogue":
                values = dict(zip(columns, rest.strip().split(",", len(columns) - 1)))
                raw = values.get("text", "")
                if re.search(r"\\p[1-9]", raw):  # a drawing, not text
                    continue
                try:
                    times = (cls.parse_timestamp(values["start"]), cls.parse_timestamp(values["end"]))
                except (KeyError, ValueError):
                    continue
                text = cls._plain(re.sub(r"\\[Nnh]", " ", raw))
                shown = cues.setdefault(times, [])
                if text and text not in shown:  # effects repeat a line in several layers
                    shown.append(text)
        return [
            cls._subtitle(number, start, end, " ".join(texts))
            for number, ((start, end), texts) in enumerate(((k, v) for k, v in sorted(cues.items()) if v), start=1)
        ]

    def get_subtitle_at_time(self, time_ms):
        """The line on screen; of overlapping ones the last to start."""
        i = bisect.bisect_right(self._starts, time_ms) - 1
        while i >= 0 and self._latest_ends[i] >= time_ms:
            if self.subtitles[i].end_ms >= time_ms:
                return self.subtitles[i]
            i -= 1
        return None

    def neighbour(self, time_ms: int, step: int) -> SRTSubtitle | None:
        """The line after (``step`` 1) or before (-1) the one at ``time_ms``."""
        i = bisect.bisect_right(self._starts, time_ms) - 1
        if step > 0:
            i += 1
        elif i >= 0 and self.subtitles[i].end_ms >= time_ms:
            i -= 1  # in the gap after a line, "previous" is that line
        return self.subtitles[i] if 0 <= i < len(self.subtitles) else None
