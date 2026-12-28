"""The words on the user's Anki cards, fetched through AnkiConnect and kept for when Anki is closed."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from datetime import datetime

from immersion_app.core.anki import ANKI_BULK_REQUEST_TIMEOUT_SECONDS, anki_connect_invoke
from immersion_app.core.card_text import mined_word, plain_text
from immersion_app.core.known_words import CardLevel, CardWords
from immersion_app.core.tokenizer import tokenize
from immersion_app.core.word_forms import WordForms

NOTES_AT_ONCE = 250
FILLER = 200  # words this common say nothing in a phrase: "a lo", or the ending ました
Progress = Callable[[int, int], None]


def target_bases(text: str, language: str, forms: WordForms) -> set[str]:
    """Base form of the word a card is about; of a phrase, its words that carry meaning."""
    found = [forms.look_up(token) for whole in tokenize(text, language) for token in forms.split(whole)
             if any(character.isalpha() for character in token.text)]
    if len(found) > 1:
        rare = [word for word in found if word.rank is None or word.rank > FILLER]
        found = rare or [max(found, key=lambda word: word.rank)]
    return {word.base for word in found if word.base}


def _quoted(deck: str) -> str:
    escaped = deck.replace("\\", "\\\\").replace('"', '\\"').replace("*", "\\*").replace("_", "\\_")
    return f'"deck:{escaped}"'


def deck_query(decks: Iterable[str], other_decks: Iterable[str] = ()) -> str:
    """Notes in ``decks`` and their subdecks, without the subdecks that belong to another language."""
    decks = list(decks)
    query = "(" + " OR ".join(_quoted(deck) for deck in decks) + ")"
    nested = [other for other in other_decks
              if other not in decks and any(other.casefold().startswith(f"{deck}::".casefold()) for deck in decks)]
    return " ".join([query, *(f"-{_quoted(deck)}" for deck in nested)])


def fetch_card_words(decks: Iterable[str], sentence_field: str, language: str, forms: WordForms, *,
                     other_decks: Iterable[str] = (), url: str | None = None,
                     progress: Progress = lambda done, total: None, invoke=anki_connect_invoke) -> CardWords:
    """Raises ``ConnectionError`` when Anki isn't reachable, ``RuntimeError`` when it refuses."""
    def ask(action: str, **params):
        return invoke(action, _timeout=ANKI_BULK_REQUEST_TIMEOUT_SECONDS, _url=url, **params)

    query = deck_query(decks, other_decks)
    notes = ask("findNotes", query=query)
    reviewed = set(ask("findNotes", query=f"{query} -is:new"))
    mature = set(ask("findNotes", query=f"{query} prop:ivl>=21"))
    words = CardWords(notes=len(notes), fetched_at=datetime.now().isoformat(timespec="seconds"))
    for start in range(0, len(notes), NOTES_AT_ONCE):
        progress(start, len(notes))
        for note in ask("notesInfo", notes=notes[start:start + NOTES_AT_ONCE]):
            level = CardLevel.MATURE if note.get("noteId") in mature else \
                CardLevel.REVIEWED if note.get("noteId") in reviewed else CardLevel.ANY
            field = _sentence(note.get("fields") or {}, sentence_field)
            for base in target_bases(mined_word(field), language, forms):
                words.targets[base] = max(words.targets.get(base, 0), int(level))
            _add(words.sentences, plain_text(field), level, language, forms)
    progress(len(notes), len(notes))
    return words


def _sentence(fields: dict, name: str) -> str:
    """The sentence field, or the note's first field when its type has no such field."""
    if name not in fields:
        name = min(fields, key=lambda key: fields[key].get("order", 0), default="")
    return (fields.get(name) or {}).get("value") or ""


def _add(found: dict[str, int], text: str, level: CardLevel, language: str, forms: WordForms) -> None:
    for line in text.splitlines():
        for whole in tokenize(line, language):
            for token in forms.split(whole):
                if any(character.isalpha() for character in token.text) and (base := forms.look_up(token).base):
                    found[base] = max(found.get(base, 0), int(level))


def fetch_decks_and_fields(url: str | None = None, invoke=anki_connect_invoke) -> tuple[list[str], list[str]]:
    """All decks, and all fields of all note types."""
    decks = sorted(invoke("deckNames", _url=url))
    fields: dict[str, None] = {}
    for model in invoke("modelNames", _url=url):
        fields.update(dict.fromkeys(invoke("modelFieldNames", _url=url, modelName=model)))
    return decks, list(fields)
