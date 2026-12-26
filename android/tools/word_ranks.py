"""Makes core/src/main/resources/words/*.txt: how common each word is, as "word<TAB>rank" lines.

The words come from wordfreq (https://github.com/rspeer/wordfreq). Spanish words count together with the
other forms of their dictionary word, found with simplemma, so that "respirase" is as common as "respirar".
Japanese words are ranked as they are; the app looks up the dictionary form.

    pip install wordfreq==3.1.1 simplemma==2.0.0
    python word_ranks.py
"""

import unicodedata
from collections import defaultdict
from pathlib import Path

import simplemma
from wordfreq import get_frequency_dict

RANKS = {"es": 60_000, "ja": 60_000}  # keep WordRanks.kt's LISTED alike
FOLDER = Path(__file__).parent.parent / "core/src/main/resources/words"

for language, most in RANKS.items():
    total: dict[str, float] = defaultdict(float)
    dictionary_form = {}
    for word, frequency in get_frequency_dict(language, "large").items():
        word = unicodedata.normalize("NFC", word)
        if not word.isalpha() or max(word) > "\uffff":
            continue
        form = simplemma.lemmatize(word, lang="es").lower() if language == "es" else word
        dictionary_form[word] = form
        total[form] += frequency
    ranks = {form: rank for rank, form in enumerate(sorted(total, key=lambda form: (-total[form], form)), 1)}
    lines = sorted(f"{word}\t{ranks[form]}" for word, form in dictionary_form.items() if ranks[form] <= most)
    (FOLDER / f"{language}.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(language, len(lines), "words,", len(ranks), "ranks")
