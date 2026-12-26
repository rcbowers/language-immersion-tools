"""Sentence and step splitting."""

import pytest

from immersion_app.core.sentence_splitter import MIN_STEP_WORDS, split_sentences, split_steps


@pytest.mark.parametrize("text, expected", [
    ("Llegó el Sr. García. Nadie habló.", ["Llegó el Sr. García.", "Nadie habló."]),
    ("Hay aves, p. ej. Loros. Vuelan.", ["Hay aves, p. ej. Loros.", "Vuelan."]),
    ("Vive en EE. UU. desde niño. Trabaja.", ["Vive en EE. UU. desde niño.", "Trabaja."]),
    ("Compró pan, etc. y volvió. Durmió.", ["Compró pan, etc. y volvió.", "Durmió."]),
    ("El autor es J. R. Pérez. Nació aquí.", ["El autor es J. R. Pérez.", "Nació aquí."]),
    ("No sé… quizá mañana. Espera… No.", ["No sé… quizá mañana.", "Espera…", "No."]),
    ("—¿Vienes? —preguntó Ana. ¡Sí! Vamos.", ["—¿Vienes? —preguntó Ana.", "¡Sí!", "Vamos."]),
    ("«No puedo.» Luego calló.", ["«No puedo.»", "Luego calló."]),
    ("Nunca queda intacto.3 Por eso dudan.[4] Ninguno miente.",
     ["Nunca queda intacto.3", "Por eso dudan.[4]", "Ninguno miente."]),
    ("Fue «aplastante». [41]", ["Fue «aplastante». [41]"]),
    ("Costó 3.14 euros. Era caro.", ["Costó 3.14 euros.", "Era caro."]),
    ("1. El hombre llegó. Era tarde.", ["1. El hombre llegó.", "Era tarde."]),
    ("今日は雨です。明日は？「はい。」", ["今日は雨です。", "明日は？", "「はい。」"]),
    ("Sin punto final", ["Sin punto final"]),
    ("Vino el Sr.", ["Vino el Sr."]),
    ("", []),
])
def test_prose_sentences(text, expected):
    assert split_sentences(text, prose=True) == expected


def test_lowercase_subtitles_still_split():
    assert split_sentences("hola. qué tal") == ["hola.", "qué tal"]


def test_short_sentence_is_one_step():
    assert split_steps("Llegó, vio, venció.") == ["Llegó, vio, venció."]


def test_long_sentence_breaks_at_pauses():
    sentence = ("Cada vez que evocamos un recuerdo lo reconstruimos, mezclando lo que ocurrió con lo que hemos "
                "aprendido después, de modo que el pasado nunca permanece intacto.")
    assert split_steps(sentence) == [
        "Cada vez que evocamos un recuerdo lo reconstruimos,",
        "mezclando lo que ocurrió con lo que hemos aprendido después,",
        "de modo que el pasado nunca permanece intacto.",
    ]


def test_dashes_and_quotes_stay_with_their_words():
    sentence = ("Mi hermana mayor —que nunca había salido del pueblo— dijo «ya no puedo más», "
                "y se marchó sin mirar atrás ni una vez.")
    assert split_steps(sentence) == [
        "Mi hermana mayor —que nunca había salido del pueblo—", "dijo «ya no puedo más»,",
        "y se marchó sin mirar atrás ni una vez.",
    ]
    assert " ".join(split_steps(sentence)) == sentence


def test_lists_are_not_broken_into_single_words():
    sentence = "Trajeron pan, queso, vino, aceite, sal, miel, higos, nueces, uvas, peras, leche, huevos, arroz y café, claro."
    steps = split_steps(sentence)
    assert all(len(step.split()) >= MIN_STEP_WORDS for step in steps)
    assert " ".join(steps) == sentence


def test_japanese_counts_characters():
    sentence = "昨日の夜遅くまで友達と一緒に映画を見ていたので、今朝はとても眠くて、学校に行く前にコーヒーを二杯も飲みました。"
    steps = split_steps(sentence)
    assert len(steps) == 3 and "".join(steps) == sentence
