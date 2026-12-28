"""Which words are highlighted on pages and subtitles. Pure Python."""

from __future__ import annotations

from collections.abc import Iterable

from immersion_app.core.card_words import target_bases
from immersion_app.core.known_words import LARGEST_LIMIT, CardWords, WordState
from immersion_app.core.tokenizer import tokenize
from immersion_app.core.word_forms import WordForms

CARDS, TARGETS, MARKED, NEW, NOTHING = "cards", "targets", "marked", "new", "nothing"
# (choice, its name in Settings, its name beside the colour)
HIGHLIGHTS = (
    (TARGETS, "Words I made a card for", "On a card"),
    (CARDS, "All words on my cards, also those in the sentences", "On my cards"),
    (MARKED, "Words I marked as known or learning", "Marked"),
    (NEW, "New words", "New"),
    (NOTHING, "Nothing", ""),
)
DEFAULTS = {"highlight_words": TARGETS, "highlight_skip_common": 0}


def highlight_preferences(preferences: dict) -> dict:
    """The two settings, with anything unusable replaced by the default."""
    show, skip = preferences.get("highlight_words"), preferences.get("highlight_skip_common")
    return {
        "highlight_words": show if show in {name for name, _long, _short in HIGHLIGHTS} else TARGETS,
        "highlight_skip_common": min(LARGEST_LIMIT, max(0, skip)) if isinstance(skip, int) else 0,
    }


def legend_name(show: str) -> str:
    return next((short for name, _long, short in HIGHLIGHTS if name == show), "")


class WordHighlighter:
    """Answers for one state of the settings and of what the user knows; make a new one when either changes."""

    def __init__(self, show: str, skip_common: int, language: str, forms: WordForms | None, judge,
                 marks: dict[str, str], cards: CardWords | None, vocabulary: Iterable[str]):
        self._show, self._skip, self._language, self._forms = show, skip_common, language, forms
        self._judge, self._marks, self._cards = judge, marks, cards or CardWords()
        self._vocabulary = set(vocabulary)  # words of cards, as written on them
        self._answers: dict[str, bool] = {}
        self._targets = {base for word in self._vocabulary for base in target_bases(word, language, forms)} if forms else set()
        self._targets |= self._cards.targets.keys()

    def shows(self, text: str) -> bool:
        """``text`` is a word as it stands on the page, without the punctuation around it."""
        if self._show == NOTHING or not text:
            return False
        if self._forms is None:  # the word list is still loading: only words exactly as on the cards
            return self._show in (TARGETS, CARDS) and text.lower() in self._vocabulary
        answer = self._answers.get(text)
        if answer is None:
            answer = self._answers[text] = any(self._shows(token) for token in word_tokens(text, self._language, self._forms))
        return answer

    def _shows(self, token) -> bool:
        found = self._forms.look_up(token)
        mark = self._marks.get(found.base)
        if mark == WordState.IGNORED.value or (found.rank is not None and found.rank <= self._skip):
            return False
        if self._show == TARGETS:
            return found.base in self._targets
        if self._show == CARDS:
            return found.base in self._targets or found.base in self._cards.sentences
        if self._show == MARKED:
            return mark is not None
        return found.base not in self._targets and self._judge(found.base, found.rank) == WordState.NEW


def word_tokens(text: str, language: str, forms: WordForms) -> list:
    """The words in ``text``, without numbers, and without the "l'" of "l'homme"."""
    tokens = [part for token in tokenize(text, language) for part in forms.split(token)
              if any(character.isalpha() for character in part.text)]
    return [token for token in tokens if not token.text.endswith(("'", "’"))] or tokens
