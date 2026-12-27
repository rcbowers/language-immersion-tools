"""Encodings, WebVTT, ASS and formatting tags, as found in real subtitle files."""

from __future__ import annotations

import pytest

from immersion_app.media.source_context import load_source_contexts
from immersion_app.media.subtitle_matching import find_best_srt_for_video
from immersion_app.media.subtitle_parser import SRTParser, decode_subtitles

SPANISH = "¿Qué pasó, niño? Él compró un café y volvió. ¡Ánimo, corazón! Mañana será otro día."
FRENCH = "Où êtes-vous allés ? J'ai déjà mangé, c'était très bon. Le garçon était là, à côté."
JAPANESE = "今日はとても暑いですね。冷たい水を飲みたいです。ありがとうございました。"
SIMPLIFIED = "你好,今天天气很好,我们一起去公园散步吧。他说他明天会来看我们。"
TRADITIONAL = "你好,今天天氣很好,我們一起去公園散步吧。他說他明天會來看我們。"


@pytest.mark.parametrize("text, encoding", [
    (SPANISH, "utf-8"), (SPANISH, "utf-8-sig"), (SPANISH, "utf-16"), (SPANISH, "utf-16-le"), (SPANISH, "utf-16-be"),
    (SPANISH, "cp1252"), (SPANISH.upper(), "cp1252"), (FRENCH, "cp1252"),
    (JAPANESE, "cp932"), (JAPANESE, "euc_jp"), (JAPANESE, "utf-8"),
    (SIMPLIFIED, "gb18030"), (TRADITIONAL, "big5"), (TRADITIONAL, "utf-16"),
])
def test_encodings_are_recognised(tmp_path, text, encoding):
    path = tmp_path / "film.srt"
    path.write_bytes(f"1\r\n00:00:01,000 --> 00:00:02,000\r\n{text}\r\n".encode(encoding))
    assert SRTParser.from_file(str(path)).subtitles[0].text == text


@pytest.mark.parametrize("word", ["é", "Él", "años", "¡Adiós!", "“Sí”", "naïve", "ÑÑ ñandú"])
def test_a_single_accented_word_is_enough(word):
    assert decode_subtitles(f"1\n00:00:01,000 --> 00:00:02,000\n{word}\n".encode("cp1252")).splitlines()[2] == word


def test_formatting_is_removed_but_text_with_signs_is_kept():
    parser = SRTParser.from_text(
        "1\n00:00:01,000 --> 00:00:02,000\n{\\an8}<i>Hola,</i> <font color=\"#fff\">¿qué   tal?</font>\n\n"
        "2\n00:00:03,000 --> 00:00:04,000\n3 < 5 &amp; 7 > 6\n\n"
        "3\n00:00:05,000 --> 00:00:06,000\n<i></i>\n"
    )
    assert [s.text for s in parser.subtitles] == ["Hola, ¿qué tal?", "3 < 5 & 7 > 6"]
    assert [w.word for w in parser.subtitles[0].words] == ["Hola", "qué", "tal"]


def test_webvtt():
    parser = SRTParser.from_text(
        "WEBVTT - Título\nKind: captions\n\nSTYLE\n::cue { color: red }\n\nNOTE nada --> aquí\n\n"
        "intro\n00:01.000 --> 00:02.500 align:start position:0%\n<v Marta>Hola,\n<c.amarillo>mundo</c>\n\n"
        "01:00:00.000 --> 01:00:01.000\nuno<00:00:01.500> dos\n"
    )
    assert [(s.start_ms, s.end_ms, s.text) for s in parser.subtitles] == [
        (1000, 2500, "Hola, mundo"), (3_600_000, 3_601_000, "uno dos"),
    ]


ASS = """[Script Info]
Title: x
[V4+ Styles]
Format: Name, Fontname
Style: Default,Arial
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:03.00,0:00:04.00,Default,,0,0,0,,Segunda
Comment: 0,0:00:01.00,0:00:02.00,Default,,0,0,0,,nota
Dialogue: 0,0:00:01.50,0:00:02.25,Default,,0,0,0,,{\\i1}Hola, sí{\\i0},\\Nmundo\\h!
Dialogue: 1,0:00:01.50,0:00:02.25,Default,,0,0,0,,{\\blur3}Hola, sí,\\Nmundo\\h!
Dialogue: 0,0:00:03.00,0:00:04.00,Top,,0,0,0,,CARTEL
Dialogue: 0,0:00:05.00,0:00:06.00,Default,,0,0,0,,{\\p1}m 0 0 l 10 10{\\p0}
"""


def test_ass():
    parser = SRTParser.from_text(ASS)
    assert [(s.index, s.start_ms, s.end_ms, s.text) for s in parser.subtitles] == [
        (1, 1500, 2250, "Hola, sí, mundo !"), (2, 3000, 4000, "Segunda CARTEL"),
    ]


def test_previous_and_next_line():
    parser = SRTParser.from_text(
        "1\n00:00:01,000 --> 00:00:02,000\na\n\n2\n00:00:03,000 --> 00:00:04,000\nb\n\n3\n00:00:09,000 --> 00:00:10,000\nc\n"
    )
    at = lambda ms, step: getattr(parser.neighbour(ms, step), "text", None)
    assert (at(0, -1), at(0, 1)) == (None, "a")
    assert (at(3500, -1), at(3500, 1)) == ("a", "c")
    assert (at(6000, -1), at(6000, 1)) == ("b", "c")  # between lines, back means the one just gone
    assert at(9500, 1) is None


def test_other_formats_are_found_beside_the_video_and_in_lookup(tmp_path):
    video = tmp_path / "Serie 1x02.mkv"
    video.touch()
    (tmp_path / "Serie.1x02.ass").write_text(ASS, encoding="utf-8")
    assert find_best_srt_for_video(str(video)).endswith(".ass")
    (tmp_path / "Serie 1x02.vtt").touch()
    assert find_best_srt_for_video(str(video)).endswith("1x02.vtt")
    assert load_source_contexts(tmp_path / "Serie.1x02.ass")[0].text.startswith("Hola")
