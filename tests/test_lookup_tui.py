"""Headless tests for the Textual Lookup Mode UI."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass

import pytest

pytest.importorskip("textual")

from immersion_app.cli.lookup_tui import LookupApp, render_front  # noqa: E402
from immersion_app.core.lookup_service import LookupService  # noqa: E402


@dataclass
class Ctx:
    text: str
    source_name: str = "show.srt"
    location: str = "00:00:01,000"


def _service(known=()):
    contexts = [Ctx("El gato duerme en casa."), Ctx("Otro gato negro.", location="00:00:09,000")]
    return LookupService(lambda w: f"<{w}>", lambda: known, context_loader=lambda p: list(contexts))


def _app(service=None, cards=None, **kwargs):
    service = service or _service()
    cards = cards if cards is not None else []
    return LookupApp(service, cards.append, languages=("es", "en"), deck="D", **kwargs), cards


async def _settle(pilot):
    await pilot.pause()
    await pilot.app.workers.wait_for_complete()
    await pilot.pause()


def _type(pilot, text):
    return pilot.press(*list(text))


def run(coro):
    return asyncio.run(coro)


def test_load_source_lookup_and_add():
    app, cards = _app(initial_source="show.srt")

    async def scenario():
        async with app.run_test() as pilot:
            await _settle(pilot)
            assert app.phase == "word" and app.service.has_source
            await _type(pilot, "gato")
            await pilot.press("enter")
            await _settle(pilot)
            assert app.phase == "review" and len(app.result.candidates) == 2
            await pilot.press("right")
            assert app.selected == 1
            await pilot.press("enter")
            await _settle(pilot)
            assert app.phase == "word"

    run(scenario())
    assert app.added == 1 and len(cards) == 1
    assert cards[0].translation == "<gato>" and cards[0].location == "00:00:09,000"
    assert cards[0].tags == ["source:show.srt"]


def test_escape_skips_and_edit_changes_translation():
    app, cards = _app(initial_source="show.srt")

    async def scenario():
        async with app.run_test() as pilot:
            await _settle(pilot)
            await _type(pilot, "gato")
            await pilot.press("enter")
            await _settle(pilot)
            await pilot.press("escape")
            assert app.skipped == 1 and app.phase == "word"
            await _type(pilot, "gato")
            await pilot.press("enter")
            await _settle(pilot)
            await pilot.press("e")
            assert app.phase == "edit"
            app.query_one("#entry").value = "cat"
            await pilot.press("enter")
            assert app.phase == "review" and app.translation == "cat"
            await pilot.press("enter")
            await _settle(pilot)

    run(scenario())
    assert cards[0].translation == "cat"


def test_no_source_gives_bare_word_card_and_duplicate_warning():
    app, cards = _app(_service(known=["gato"]), initial_source="")

    async def scenario():
        async with app.run_test() as pilot:
            await _settle(pilot)
            await _type(pilot, "gato")
            await pilot.press("enter")
            await _settle(pilot)
            assert app.result.duplicate and app.candidate is None
            await pilot.press("enter")
            await _settle(pilot)

    run(scenario())
    assert cards[0].sentence == "gato"


def test_bad_source_returns_to_source_prompt():
    def loader(path):
        raise FileNotFoundError("missing")

    service = LookupService(lambda w: w, context_loader=loader)
    app, _ = _app(service, initial_source="nope.pdf")

    async def scenario():
        async with app.run_test() as pilot:
            await _settle(pilot)
            assert app.phase == "source"

    run(scenario())


def test_failed_add_stays_in_review():
    service = _service()

    def boom(card):
        raise RuntimeError("duplicate")

    app = LookupApp(service, boom, languages=("es", "en"), initial_source="show.srt")

    async def scenario():
        async with app.run_test() as pilot:
            await _settle(pilot)
            await _type(pilot, "gato")
            await pilot.press("enter")
            await _settle(pilot)
            await pilot.press("enter")
            await _settle(pilot)
            assert app.phase == "review" and app.added == 0

    run(scenario())


def test_render_front_marks_match_red():
    service = _service()
    service.load_source("show.srt")
    candidate = service.lookup("gato").candidates[0]
    text = render_front(candidate, service.initial_bounds(candidate), "gato")
    assert "[gato]" in text.plain
    assert any("red" in str(span.style) for span in text.spans)


def test_status_shows_loading_translator_until_preload_finishes():
    import threading

    release = threading.Event()
    app, _ = _app(initial_source="show.srt", preload=lambda: release.wait(5))

    async def scenario():
        async with app.run_test() as pilot:
            await pilot.pause()
            assert app.translator_loading
            assert "Loading translator..." in str(app.query_one("#status").render())
            release.set()
            await _settle(pilot)
            assert not app.translator_loading
            assert "Loading translator..." not in str(app.query_one("#status").render())

    run(scenario())


def test_failed_preload_clears_loading_and_shows_error_in_status():
    def boom():
        raise RuntimeError("no model")

    app, _ = _app(initial_source="show.srt", preload=boom)

    async def scenario():
        async with app.run_test() as pilot:
            await _settle(pilot)
            assert not app.translator_loading
            assert "no model" in str(app.query_one("#status").render())

    run(scenario())


def test_shift_enter_shows_sentence_translation_but_card_stays_unchanged():
    app, cards = _app(initial_source="show.srt")

    async def scenario():
        async with app.run_test() as pilot:
            await _settle(pilot)
            await _type(pilot, "gato")
            await pilot.press("shift+enter")
            await _settle(pilot)
            assert app.phase == "review"
            candidate = app.candidate
            expected = app.service.translate_context(candidate, app.bounds[0])
            assert app.sentence_translation == expected and expected.startswith("<")
            assert app.query_one("#sentence").display
            assert str(app.query_one("#back").render()) == "<gato>"
            await pilot.press("enter")
            await _settle(pilot)

    run(scenario())
    assert len(cards) == 1
    assert cards[0].translation == "<gato>"
    assert "<" not in cards[0].sentence


def test_plain_enter_translates_word_then_sentence():
    calls = []

    def translate(text):
        calls.append(text)
        return f"<{text}>"

    contexts = [Ctx("El gato duerme en casa.")]
    service = LookupService(translate, lambda: (), context_loader=lambda p: list(contexts))
    app, _ = _app(service, initial_source="show.srt")

    async def scenario():
        async with app.run_test() as pilot:
            await _settle(pilot)
            await _type(pilot, "gato")
            await pilot.press("enter")
            await _settle(pilot)
            assert app.translation == "<gato>"
            assert app.sentence_translation == "<El gato duerme en casa.>"
            assert app.query_one("#sentence").display

    run(scenario())
    assert calls == ["gato", "El gato duerme en casa."]


def test_changing_match_retranslates_the_new_sentence():
    app, _ = _app(initial_source="show.srt")

    async def scenario():
        async with app.run_test() as pilot:
            await _settle(pilot)
            await _type(pilot, "gato")
            await pilot.press("enter")
            await _settle(pilot)
            assert app.sentence_translation == "<El gato duerme en casa.>"
            await pilot.press("right")
            await _settle(pilot)
            assert app.sentence_translation == "<Otro gato negro.>"
            assert app.query_one("#sentence").display

    run(scenario())


def test_sentence_translation_failure_keeps_word_lookup():
    calls = []

    def translate(text):
        calls.append(text)
        if text != "gato":
            raise RuntimeError("boom")
        return "cat"

    contexts = [Ctx("El gato duerme en casa.")]
    service = LookupService(translate, lambda: (), context_loader=lambda p: list(contexts))
    app, _ = _app(service, initial_source="show.srt")

    async def scenario():
        async with app.run_test() as pilot:
            await _settle(pilot)
            await _type(pilot, "gato")
            await pilot.press("shift+enter")
            await _settle(pilot)
            assert app.phase == "review" and app.translation == "cat"
            assert app.sentence_translation == "" and "boom" in app.sentence_error

    run(scenario())


def test_source_prompt_lists_recent_sources_and_a_number_picks_one():
    loaded = []

    def loader(path):
        loaded.append(path)
        return _service()._context_loader(path)

    service = LookupService(lambda w: w, context_loader=loader)
    app, _ = _app(service, recent_sources=["a.pdf", "b.epub"])

    async def scenario():
        async with app.run_test() as pilot:
            await _settle(pilot)
            assert app.phase == "source"
            assert "2. b.epub" in str(app.query_one("#message").render())
            await _type(pilot, "2")
            await pilot.press("enter")
            await _settle(pilot)

    run(scenario())
    assert loaded == ["b.epub"]


def test_ctrl_q_quits_from_word_phase():
    app, _ = _app(initial_source="show.srt")

    async def scenario():
        async with app.run_test() as pilot:
            await _settle(pilot)
            assert app.phase == "word"
            await pilot.press("ctrl+q")
            await pilot.pause()
            assert not app.is_running

    run(scenario())


def test_ctrl_x_returns_to_source_prompt_and_escape_keeps_source():
    loaded = []

    def loader(path):
        loaded.append(path)
        return _service()._context_loader(path)

    service = LookupService(lambda w: w, context_loader=loader)
    app, _ = _app(service, initial_source="show.srt")

    async def scenario():
        async with app.run_test() as pilot:
            await _settle(pilot)
            await _type(pilot, "gato")
            await pilot.press("enter")
            await _settle(pilot)
            await pilot.press("ctrl+x")
            assert app.phase == "source" and app.skipped == 1
            assert "1. show.srt" in str(app.query_one("#message").render())
            await pilot.press("escape")
            assert app.phase == "word" and app.service.has_source
            await pilot.press("ctrl+x")
            await _type(pilot, "other.pdf")
            await pilot.press("enter")
            await _settle(pilot)
            assert app.phase == "word"

    run(scenario())
    assert loaded == ["show.srt", "other.pdf"]


def test_unaccented_word_finds_accented_match_and_translates_source_spelling():
    contexts = [Ctx("La canción es bonita.")]
    translated = []

    def translate(text):
        translated.append(text)
        return f"<{text}>"

    service = LookupService(translate, lambda: ["Canción"], context_loader=lambda p: list(contexts))
    app, cards = _app(service, initial_source="show.srt")

    async def scenario():
        async with app.run_test() as pilot:
            await _settle(pilot)
            await _type(pilot, "cancion")
            await pilot.press("enter")
            await _settle(pilot)
            assert app.candidate is not None and app.result.duplicate
            await pilot.press("enter")
            await _settle(pilot)

    run(scenario())
    assert translated[0] == "canción"  # the source's spelling, not the typed one
    assert cards[0].word == "canción" and cards[0].translation == "<canción>"


def test_shift_arrows_browse_sentences_after_sentence_translation_and_escape_returns():
    contexts = [Ctx("Uno."), Ctx("El gato duerme."), Ctx("Tres.")]
    service = LookupService(lambda w: f"<{w}>", lambda: (), context_loader=lambda p: list(contexts))
    app, cards = _app(service, initial_source="show.srt")

    async def scenario():
        async with app.run_test() as pilot:
            await _settle(pilot)
            await _type(pilot, "gato")
            await pilot.press("enter")
            await _settle(pilot)
            await pilot.press("shift+down")
            await _settle(pilot)
            assert app.phase == "browse" and app.browse_index == 2
            assert app.sentence_translation == "<Tres.>"
            assert "Tres." in str(app.query_one("#front").render())
            await pilot.press("shift+down")  # end of source: stays put
            assert app.browse_index == 2
            await pilot.press("shift+up", "shift+up")
            await _settle(pilot)
            assert app.browse_index == 0 and app.sentence_translation == "<Uno.>"
            await pilot.press("enter")  # cannot add a card while browsing
            await _settle(pilot)
            await pilot.press("escape")
            assert app.phase == "word" and app.skipped == 1

    run(scenario())
    assert cards == []


def _gated_service(contexts, gate):
    """A service whose translator blocks until *gate* is set (a slow model)."""

    def translate(text):
        gate.wait(5)
        return f"<{text}>"

    return LookupService(translate, lambda: (), context_loader=lambda p: list(contexts))


def test_card_and_matches_show_while_word_is_still_translating():
    import threading

    gate = threading.Event()
    contexts = [Ctx("El gato duerme."), Ctx("Otro gato negro.")]
    app, cards = _app(_gated_service(contexts, gate), initial_source="show.srt")

    async def scenario():
        async with app.run_test() as pilot:
            await _settle(pilot)
            await _type(pilot, "gato")
            await pilot.press("enter")
            await pilot.pause()
            await pilot.pause()
            assert app.phase == "review" and app.translating
            assert len(app.result.candidates) == 2
            assert "Translating" in str(app.query_one("#back").render())
            await pilot.press("right")  # toggling matches works mid-translation
            assert app.selected == 1
            assert "Otro" in str(app.query_one("#front").render())
            await pilot.press("enter")  # no card until the back is known
            await pilot.pause()
            assert cards == [] and app.phase == "review"
            gate.set()
            await _settle(pilot)
            assert not app.translating and app.translation == "<gato>"
            assert str(app.query_one("#back").render()) == "<gato>"
            await pilot.press("enter")
            await _settle(pilot)

    run(scenario())
    assert len(cards) == 1 and cards[0].translation == "<gato>"


def test_typed_translation_wins_over_late_machine_translation():
    import threading

    gate = threading.Event()
    app, cards = _app(_gated_service([Ctx("El gato duerme.")], gate), initial_source="show.srt")

    async def scenario():
        async with app.run_test() as pilot:
            await _settle(pilot)
            await _type(pilot, "gato")
            await pilot.press("enter")
            await pilot.pause()
            await pilot.pause()
            await pilot.press("e")
            app.query_one("#entry").value = "cat"
            await pilot.press("enter")
            gate.set()
            await _settle(pilot)
            assert app.translation == "cat"
            await pilot.press("enter")
            await _settle(pilot)

    run(scenario())
    assert cards[0].translation == "cat"


def test_skipped_word_ignores_its_late_translation():
    import threading

    gate = threading.Event()
    app, _ = _app(_gated_service([Ctx("El gato duerme.")], gate), initial_source="show.srt")

    async def scenario():
        async with app.run_test() as pilot:
            await _settle(pilot)
            await _type(pilot, "gato")
            await pilot.press("enter")
            await pilot.pause()
            await pilot.pause()
            await pilot.press("escape")  # first Esc cancels the translation, second skips
            assert app.phase == "review" and not app.translating
            await pilot.press("escape")
            gate.set()
            await _settle(pilot)
            assert app.phase == "word" and app.translation == "" and not app.translating

    run(scenario())


def test_browsed_sentence_shows_immediately_while_translating():
    import threading

    gate = threading.Event()
    gate.set()
    contexts = [Ctx("Uno."), Ctx("El gato duerme."), Ctx("Tres."), Ctx("Cuatro.")]
    app, _ = _app(_gated_service(contexts, gate), initial_source="show.srt")

    async def scenario():
        async with app.run_test() as pilot:
            await _settle(pilot)
            await _type(pilot, "gato")
            await pilot.press("shift+enter")
            await _settle(pilot)
            gate.clear()  # the translator is slow from here on
            await pilot.press("shift+down")
            assert app.phase == "browse" and app.browse_index == 2
            assert "Tres." in str(app.query_one("#front").render())
            assert "Translating" in str(app.query_one("#sentence").render())
            await pilot.press("shift+down")  # keep moving without waiting
            assert app.browse_index == 3 and "Cuatro." in str(app.query_one("#front").render())
            gate.set()
            await _settle(pilot)
            assert app.sentence_translation == "<Cuatro.>"  # the skipped sentence's result is dropped
            assert str(app.query_one("#sentence").render()) == "<Cuatro.>"

    run(scenario())


def test_lookup_opens_on_match_nearest_the_last_card():
    contexts = [Ctx("El perro come."), Ctx("El gato duerme."), Ctx("Otro perro."), Ctx("Un perro más.")]
    service = LookupService(lambda w: f"<{w}>", lambda: (), context_loader=lambda p: list(contexts))
    app, cards = _app(service, initial_source="show.srt")

    async def scenario():
        async with app.run_test() as pilot:
            await _settle(pilot)
            await _type(pilot, "gato")
            await pilot.press("enter")
            await _settle(pilot)
            await pilot.press("enter")  # card from context 1: the reader is there now
            await _settle(pilot)
            await _type(pilot, "perro")
            await pilot.press("enter")
            await _settle(pilot)
            # contexts 0 and 2 are equally near; the one ahead wins
            assert app.selected == 1 and app.candidate.sentence == "Otro perro."
            assert "Match 2 of 3" in str(app.query_one("#where").render())
            await pilot.press("left")  # occurrences still cycle in source order
            assert app.candidate.sentence == "El perro come."

    run(scenario())
    assert len(cards) == 1


def test_double_escape_clears_word_entry():
    app, _ = _app(initial_source="show.srt")
    now = [100.0]
    app._clock = lambda: now[0]

    async def scenario():
        async with app.run_test() as pilot:
            await _settle(pilot)
            entry = app.query_one("#entry")
            await _type(pilot, "gato")
            await pilot.press("escape")
            assert entry.value == "gato" and app.phase == "word"
            now[0] += 5  # too slow: this press only arms again
            await pilot.press("escape")
            assert entry.value == "gato"
            now[0] += 0.3
            await pilot.press("escape")
            assert entry.value == "" and app.phase == "word"

    run(scenario())


def test_typo_lists_suggestions_and_number_looks_one_up():
    app, cards = _app(initial_source="show.srt")

    async def scenario():
        async with app.run_test() as pilot:
            await _settle(pilot)
            await _type(pilot, "gatp")
            await pilot.press("enter")
            await _settle(pilot)
            assert app.phase == "review" and app.candidate is None
            assert app.result.suggestions[0] == "gato"
            assert "[1] gato" in str(app.query_one("#where").render())
            await pilot.press("1")
            await _settle(pilot)
            assert app.result.word == "gato" and app.candidate is not None
            await pilot.press("enter")
            await _settle(pilot)

    run(scenario())
    assert cards[0].word == "gato" and app.skipped == 0


def test_escape_cancels_a_slow_lookup_and_keeps_the_word():
    import threading

    gate = threading.Event()

    class SlowService(LookupService):
        def find(self, word):
            gate.wait(5)
            return super().find(word)

    contexts = [Ctx("El gato duerme.")]
    service = SlowService(lambda w: f"<{w}>", lambda: (), context_loader=lambda p: list(contexts))
    app, _ = _app(service, initial_source="show.srt")

    async def scenario():
        async with app.run_test() as pilot:
            await _settle(pilot)
            await _type(pilot, "gato")
            await pilot.press("enter")
            await pilot.pause()
            assert app.phase == "busy"
            await pilot.press("escape")
            assert app.phase == "word" and app.query_one("#entry").value == "gato"
            gate.set()
            await _settle(pilot)
            assert app.phase == "word" and app.result is None  # the late result is dropped

    run(scenario())


def test_escape_cancels_translation_but_keeps_card():
    import threading

    gate = threading.Event()
    app, cards = _app(_gated_service([Ctx("El gato duerme.")], gate), initial_source="show.srt")

    async def scenario():
        async with app.run_test() as pilot:
            await _settle(pilot)
            await _type(pilot, "gato")
            await pilot.press("enter")
            await pilot.pause()
            await pilot.pause()
            assert app.translating
            await pilot.press("escape")
            assert app.phase == "review" and not app.translating and app.skipped == 0
            await pilot.press("e")
            app.query_one("#entry").value = "cat"
            await pilot.press("enter")
            gate.set()
            await _settle(pilot)
            assert app.translation == "cat"
            await pilot.press("enter")
            await _settle(pilot)

    run(scenario())
    assert cards[0].translation == "cat"


def _pdf_service(translate=lambda t: f"<{t}>"):
    contexts = [
        Ctx("Página uno.", "book.pdf", "Page 1"),
        Ctx("El gato duerme.", "book.pdf", "Page 2"),
        Ctx("Come pescado.", "book.pdf", "Page 2"),
        Ctx("Fin.", "book.pdf", "Page 3"),
    ]
    return LookupService(translate, lambda: (), context_loader=lambda p: list(contexts))


def test_page_range_only_for_paged_sources():
    service = _pdf_service()
    service.load_source("book.pdf")
    assert service.page_range(1) == range(1, 3)
    assert service.page_range(0) == range(0, 1)
    assert service.page_range(None) is None and service.page_range(9) is None
    srt = _service()
    srt.load_source("show.srt")
    assert srt.page_range(0) is None


def test_p_translates_the_whole_page_in_two_columns_and_escape_returns():
    app, cards = _app(_pdf_service(), initial_source="book.pdf")

    async def scenario():
        async with app.run_test() as pilot:
            await _settle(pilot)
            await _type(pilot, "gato")
            await pilot.press("enter")
            await _settle(pilot)
            await pilot.press("p")
            await _settle(pilot)
            assert app.phase == "page" and app.page_indices == range(1, 3)
            assert app.page_translations == {1: "<El gato duerme.>", 2: "<Come pescado.>"}
            rows = app.query(".page-row")
            assert len(rows) == 2 and "current" in rows[0].classes
            assert str(rows[1].query(".page-translation").first().render()) == "<Come pescado.>"
            await pilot.press("enter")  # no card from the page view
            await _settle(pilot)
            assert cards == []
            await pilot.press("escape")
            assert app.phase == "review" and not app.query(".page-row")
            await pilot.press("enter")
            await _settle(pilot)

    run(scenario())
    assert len(cards) == 1 and cards[0].word == "gato"


def test_page_is_not_offered_for_sources_without_pages():
    app, _ = _app(initial_source="show.srt")

    async def scenario():
        async with app.run_test() as pilot:
            await _settle(pilot)
            await _type(pilot, "gato")
            await pilot.press("enter")
            await _settle(pilot)
            await pilot.press("p")
            await _settle(pilot)
            assert app.phase == "review"

    run(scenario())


def test_page_from_browse_returns_to_browse():
    app, _ = _app(_pdf_service(), initial_source="book.pdf")

    async def scenario():
        async with app.run_test() as pilot:
            await _settle(pilot)
            await _type(pilot, "gato")
            await pilot.press("enter")
            await _settle(pilot)
            await pilot.press("shift+down")
            await _settle(pilot)
            assert app.phase == "browse" and app.browse_index == 2
            await pilot.press("p")
            await _settle(pilot)
            assert app.phase == "page" and app.page_indices == range(1, 3)
            await pilot.press("escape")
            assert app.phase == "browse" and app.browse_index == 2

    run(scenario())
