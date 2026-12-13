"""lookup_miner CLI: argument handling, key-driven review loop, sentence suffixing."""

from __future__ import annotations

from dataclasses import dataclass

import pytest

import lookup_miner
from immersion_app.core.lookup_service import LookupService
from immersion_app.core.lookup_recent import add_recent_source
from immersion_app.core.user_data import default_user_data


@dataclass
class Ctx:
    text: str
    source_name: str = "show.srt"
    location: str = "00:00:01,000"


def _service(known=(), contexts=None, loaded=True):
    contexts = contexts if contexts is not None else [Ctx("El gato duerme en casa."), Ctx("Otro gato negro.", location="00:00:09,000")]
    service = LookupService(lambda w: f"<{w}>", lambda: known, context_loader=lambda p: list(contexts))
    if loaded:
        service.load_source("show.srt")
    return service


def _keys(*names):
    queue = list(names)
    return lambda: queue.pop(0)


def _run(service, word, keys, **kwargs):
    cards, output = [], []
    result = service.lookup(word)
    created = lookup_miner.review_lookup(
        result,
        service,
        cards.append,
        read_key=_keys(*keys),
        edit_translation=kwargs.get("edit_translation", lambda current: current),
        print_fn=lambda *args, **kw: output.append(" ".join(str(a) for a in args)),
        clear_screen=lambda: None,
    )
    return created, cards, "\n".join(output)


def test_parse_args_defaults_are_none_so_app_preferences_apply():
    args = lookup_miner.parse_args([])
    assert args.source is None and args.source_lang is None and args.deck is None


def test_resolve_languages_prefers_flags_then_prefs_then_defaults():
    data = default_user_data()
    data["preferences"].update(learning_language="fr", native_language="it")
    assert lookup_miner.resolve_languages(lookup_miner.parse_args([]), data) == ("fr", "it")
    assert lookup_miner.resolve_languages(lookup_miner.parse_args(["--source-lang", "ja"]), data) == ("ja", "it")
    assert lookup_miner.resolve_languages(lookup_miner.parse_args([]), {}) == ("es", "en")


def test_prompt_for_source_reuses_last_source_on_blank():
    data = default_user_data()
    add_recent_source(data, "C:/b/old.pdf")
    assert lookup_miner.prompt_for_source(data, input_fn=lambda prompt: "") == "C:/b/old.pdf"
    assert lookup_miner.prompt_for_source(data, input_fn=lambda prompt: ' "C:/b/new.epub" ') == "C:/b/new.epub"
    assert lookup_miner.prompt_for_source({}, input_fn=lambda prompt: "") == ""


def test_enter_adds_first_occurrence_with_source_tag():
    created, cards, _ = _run(_service(), "gato", ["enter"])
    assert created and len(cards) == 1
    card = cards[0]
    assert card.word == "gato" and card.translation == "<gato>"
    assert card.sentence == "El gato duerme en casa."
    assert card.location == "00:00:01,000" and card.tags == ["source:show.srt"]


def test_escape_skips_without_adding():
    created, cards, _ = _run(_service(), "gato", ["escape"])
    assert not created and cards == []


def test_right_cycles_to_next_occurrence():
    _, cards, _ = _run(_service(), "gato", ["right", "enter"])
    assert cards[0].location == "00:00:09,000"
    _, cards, _ = _run(_service(), "gato", ["left", "enter"])
    assert cards[0].location == "00:00:09,000"  # wraps around


def test_context_window_keys_change_the_sentence():
    _, cards, _ = _run(_service(), "gato", ["end_backward", "enter"])
    assert len(cards[0].sentence) < len("El gato duerme en casa.")


def test_edit_translation_is_used():
    _, cards, _ = _run(_service(), "gato", ["e", "enter"], edit_translation=lambda current: "kitty")
    assert cards[0].translation == "kitty"


def test_no_match_still_makes_a_bare_word_card_and_says_why():
    created, cards, output = _run(_service(), "zzz", ["enter"])
    assert created and cards[0].sentence == "zzz"
    assert "no match in source" in output


def test_no_source_loaded_message():
    _, cards, output = _run(_service(loaded=False), "gato", ["enter"])
    assert cards[0].sentence == "gato" and cards[0].tags == []
    assert "no source loaded" in output


def test_duplicate_word_prints_warning_but_still_adds():
    created, cards, output = _run(_service(known={"gato"}), "gato", ["enter"])
    assert created and "already in your deck" in output


def test_window_keys_are_ignored_without_a_match():
    created, cards, _ = _run(_service(), "zzz", ["start_forward", "left", "enter"])
    assert created and cards[0].sentence == "zzz"


def test_sentence_counter_suffixes_repeats():
    counter = lookup_miner.SentenceCounter()
    assert [counter("hola"), counter("hola"), counter("otra"), counter("hola")] == [
        "hola",
        "hola (2)",
        "otra",
        "hola (3)",
    ]


def test_offline_flag_defaults_off_and_parses():
    assert lookup_miner.parse_args([]).offline is False
    assert lookup_miner.parse_args(["--offline"]).offline is True


def test_online_and_offline_flags_are_exclusive():
    with pytest.raises(SystemExit):
        lookup_miner.parse_args(["--online", "--offline"])


@pytest.mark.parametrize(
    ("argv", "mode", "expected"),
    [
        ([], None, False),
        ([], "online", False),
        ([], "offline", True),
        (["--offline"], "online", True),
        (["--online"], "offline", False),
    ],
)
def test_resolve_offline_follows_app_translation_mode(argv, mode, expected):
    user_data = {"preferences": {"translation_mode": mode}} if mode else {}
    assert lookup_miner.resolve_offline(lookup_miner.parse_args(argv), user_data) is expected


def test_build_translator_offline_uses_marian_only(monkeypatch):
    class FakeOffline:
        def translate(self, text):
            return "x"

    monkeypatch.setattr(lookup_miner, "build_offline_translator", lambda s, t: FakeOffline())
    monkeypatch.setattr(
        lookup_miner, "build_fallback_translator", lambda s, t: pytest.fail("online translator built")
    )
    translator = lookup_miner.build_translator(lookup_miner.parse_args(["--offline"]), "es", "en")
    assert isinstance(translator, FakeOffline)


def test_build_translator_online_by_default(monkeypatch):
    sentinel = object()
    monkeypatch.setattr(lookup_miner, "build_fallback_translator", lambda s, t: sentinel)
    assert lookup_miner.build_translator(lookup_miner.parse_args([]), "es", "en") is sentinel


def test_preload_in_background_announces_and_loads(capsys):
    import threading

    loaded = threading.Event()

    class Fake:
        def preload(self):
            loaded.set()

    lookup_miner.preload_in_background(Fake())
    assert loaded.wait(2)
    assert "Loading translator..." in capsys.readouterr().out


def test_prompt_for_source_lists_history_and_accepts_a_number():
    data = {"lookup": {"recent_sources": ["C:/b/new.pdf", "C:/b/old.epub"]}}
    shown = []
    picked = lookup_miner.prompt_for_source(data, input_fn=lambda prompt: "2", print_fn=shown.append)
    assert picked == "C:/b/old.epub"
    assert any("1. C:/b/new.pdf" in str(line) and "2. C:/b/old.epub" in str(line) for line in shown)
