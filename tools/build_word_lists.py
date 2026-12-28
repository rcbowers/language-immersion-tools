"""Makes src/immersion_app/words/<language>.txt.gz: the base form of each word and how common that word is.

Forms and frequencies come from wordfreq (https://github.com/rspeer/wordfreq, data CC BY-SA 4.0), base forms
from simplemma (https://github.com/adbar/simplemma, MIT) and, for Japanese, from the app's own splitter. All forms
of a word count together, so "hablaron" is as common as "hablar". The app needs neither package.

    pip install wordfreq==3.1.1 simplemma==2.0.0   (in a copy of the app's environment)
    python tools/build_word_lists.py [language ...]

The lines are sorted by form: "shared<TAB>rest<TAB>cut<TAB>ending<TAB>rank". A form is the first ``shared`` letters of
the previous form plus ``rest``. Its base form is the form without its last ``cut`` letters plus ``ending``. ``rank``
is the base form's place among the most used words, or empty when it isn't among the first LISTED.
"""

from __future__ import annotations

import gzip
import os
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
FOLDER = ROOT / "src/immersion_app/words"
LISTED = 60_000
LANGUAGES = ("es", "fr", "it", "en", "ja", "zh")

# The dictionary's mistakes among common words. A word stands for its most usual meaning.
CORRECTIONS = {
    "es": dict(pair.split(">") for pair in """
        muy>muy visto>ver vista>vista vistos>ver vistas>vista acerca>acerca sí>sí venga>venir verte>ver
        sumo>sumo suma>suma james>james charles>charles roma>roma segura>seguro seguras>seguro clases>clase conocida>conocer
        usted>usted ustedes>usted ella>él dímelo>decir dime>decir dimelo>decir dímela>decir díselo>decir dile>decir
        diles>decir dígame>decir dígale>decir hazlo>hacer hazme>hacer hazle>hacer hazla>hacer ponte>poner ponlo>poner
        ponla>poner ponme>poner tenlo>tener ven>venir vete>ir vámonos>ir vayámonos>ir irse>ir irme>ir
        irte>ir irnos>ir véase>ver mírame>mirar mírate>mirar míralo>mirar mira>mirar fíjate>fijar cállate>callar
        dámelo>dar dame>dar dale>dar dales>dar déjalo>dejar suéltame>soltar cuidado>cuidado
        ultimo>último ultima>último cia>cia vives>vivir viva>vivir vivas>vivir vivan>vivir sale>salir sales>salir salgo>salir salga>salir salgas>salir
        salgan>salir salgamos>salir vendría>venir elija>elegir elijas>elegir elijo>elegir eligen>elegir eligieron>elegir pudiese>poder
        pudiesen>poder eramos>ser empecemos>empezar basta>bastar cabe>caber afuera>afuera apetece>apetecer especializado>especializado especializada>especializado
        especializados>especializado especializadas>especializado frito>frito fritas>frito fritos>frito habian>haber podrian>poder linda>lindo lindas>lindo
        harta>harto brujas>brujo osea>osea ta>ta mg>mg ml>ml ms>ms fm>fm nm>nm
        otan>otan data>data fina>fino finas>fino
    """.split()),
    "fr": dict(pair.split(">") for pair in """
        m>me i>i sommes>être suis>être moyenne>moyen moyennes>moyen paris>paris marie>marie continue>continuer
        unis>unir visite>visite prise>prendre mise>mettre leur>leur leurs>leur nous>nous vous>vous jusqu'à>jusque
        c>ce j>je l>le t>te s>se qu>que n>ne d>de
        saurait>savoir saurais>savoir sauraient>savoir fausse>faux fausses>faux sacrée>sacré sacré>sacré sacrées>sacré salarié>salarié
        salariés>salarié destiné>destiner destinée>destiner destinés>destiner destinées>destiner hélas>hélas terrasse>terrasse empreinte>empreinte grise>gris
        grises>gris seconde>second secondes>seconde remplie>remplir remplies>remplir sales>sale luis>luis ouvrent>ouvrir
    """.split()),
    "it": dict(pair.split(">") for pair in """
        detto>dire detta>dire detti>dire dette>dire serie>serie dati>dato dato>dato data>data stati>essere
        stato>essere seguito>seguire basta>bastare lavori>lavoro studi>studio vai>andare danno>dare contratto>contratto aspetto>aspetto
        voto>voto letto>leggere partita>partita passo>passo passi>passo morte>morte porta>portare parti>parte ritorno>ritorno
        soli>solo x>x voglia>volere l>il un>uno d>di c>ci dell>del all>al
        dall>dal nell>nel sull>sul quell>quello quest>questo sant>santo
        farci>fare farcela>fare bontà>bontà scusate>scusare rosa>rosa rose>rosa aggiunto>aggiungere aggiunta>aggiungere aggiunti>aggiungere
        aggiunte>aggiungere rivolto>rivolgere rivolta>rivolta svolto>svolgere svolta>svolta diviso>dividere divisi>dividere divisa>dividere visti>vedere
        bisogna>bisognare spetta>spettare nati>nascere nato>nascere nata>nascere kg>kg
    """.split()),
    "en": dict(pair.split(">") for pair in """
        gone>go left>leave later>late best>good it's>it can't>can cannot>can couldn't>can won't>will
        media>media its>it united>united los>los felt>feel found>find ground>ground lying>lie seeing>see
        being>be thing>thing
        wives>wife cancelled>cancel cancelling>cancel preferred>prefer preferring>prefer travelling>travel travelled>travel determining>determine according>according cf>cf
        wales>wales
    """.split()),
}
# Spanish verbs with pronouns attached: verlo, quedarse, dándoselo.
PRONOUNS = "(?:me|te|se|nos|os|lo|la|le|los|las|les){1,2}"
ATTACHED = re.compile(f"(.{{2,}}[aeiáéíó]r|ver|dar|ser|ir|.+ndo){PRONOUNS}")
SHORT_VERBS = {"ver", "dar", "ser", "ir"}


def without_accents(word: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", word) if c not in "\u0301")


def without_pronouns(word: str, verbs) -> str | None:
    """The Spanish infinitive or gerund inside ``word``. ``verbs`` says whether a form is one."""
    if found := ATTACHED.fullmatch(word):
        for stem in (found[1], unicodedata.normalize("NFC", without_accents(found[1]))):
            if (stem in SHORT_VERBS or len(stem) > 3) and verbs(stem):
                return stem
    return None


def normal(word: str) -> str:
    return unicodedata.normalize("NFC", word).lower().replace("’", "'")


def usable(word: str) -> bool:
    return bool(word) and all(c.isalpha() or c in "'-" or unicodedata.category(c) == "Mn" for c in word) and word[0].isalpha()


# How a noun or adjective may differ from its base form: (ending, ending of the base form).
VARIANTS = {
    "es": (("ones", "ón"), ("es", ""), ("s", ""), ("as", "o"), ("a", "o")), "fr": (("es", ""), ("s", ""), ("e", "")),
    "it": (("i", "o"), ("i", "e"), ("he", "a"), ("hi", "o"), ("e", "a"), ("e", "o"), ("a", "o")), "en": (("s", ""),),
}


def _drop_unused_bases(language: str, forms: dict[str, str], use: dict[str, float]) -> None:
    """The dictionary takes "flores" for a form of "florar", a verb nobody uses, instead of "flor".

    A common word whose base form is rare, with few other forms in use, gets its singular or masculine as base
    form if that is common, and otherwise stays as it is.
    """
    in_use = Counter(base for word, base in forms.items() if use.get(word, 0) > 1e-7)
    for word, base in list(forms.items()):
        if base == word or word in CORRECTIONS[language] or use.get(word, 0) < 2e-7 or \
                use[word] < 25 * max(use.get(base, 0), 1e-9) or in_use[base] > 7:
            continue
        variants = [word[:-len(ending)] + other for ending, other in VARIANTS[language]
                    if word.endswith(ending) and len(word) > len(ending) + 2]
        best = max((variant for variant in variants if use.get(variant, 0) > use[word] / 25), key=lambda v: use[v], default=word)
        forms[word] = best if best == word or use.get(forms.get(best, best), 0) < use[best] / 25 else forms.get(best, best)


def base_forms(language: str, use: dict[str, float]) -> dict[str, str]:
    words = set(use)
    if language == "zh":
        return {word: word for word in words}
    if language == "ja":
        from immersion_app.core.tokenizer import tokenize

        import fugashi  # noqa: F401  (without it, tokenize() quietly splits by character)

        forms = {}
        for word in words:
            tokens = tokenize(word, "ja")
            if len(tokens) == 1:  # the app's splitter never yields the others as one word
                forms[word] = tokens[0].lemma or word
        forms.update({base: base for base in set(forms.values())})
        return forms
    import simplemma
    from simplemma.strategies.dictionaries.dictionary_factory import DefaultDictionaryFactory

    known = DefaultDictionaryFactory().get_dictionary(language)
    known = {normal(w.decode() if isinstance(w, bytes) else w) for w in known}
    forms = {word: normal(simplemma.lemmatize(word, lang=language)) for word in words | known if usable(word)}
    if language == "es":
        known_forms = Counter(forms.values())

        def is_verb_form(stem: str) -> bool:
            if stem.endswith("r"):  # an infinitive; "muer" in "muerte" has no forms of its own
                return forms.get(stem) == stem and known_forms[stem] >= 15
            return known_forms[forms.get(stem, stem)] >= 15 and forms[stem] != stem

        for word, base in list(forms.items()):
            if stem := without_pronouns(word, is_verb_form):
                forms[word] = forms[stem]
            elif stem := without_pronouns(base, is_verb_form):
                forms[word] = forms[stem]
    if language == "en":  # "playing" is no form of "playe"
        for word, base in forms.items():
            if base != word and base.endswith("e") and use.get(base[:-1], 0) > 20 * use.get(base, 0) and word.startswith(base[:-1]) \
                    and word[len(base) - 1:] in ("ing", "ed", "er", "est"):
                forms[word] = base[:-1]
    forms.update(CORRECTIONS[language])
    _drop_unused_bases(language, forms, use)
    forms.update({base: forms.get(base, base) for base in set(forms.values())})
    # Follow chains such as "diciéndose" -> "decirse" -> "decir", so that one word has one base form.
    for word, base in forms.items():
        seen = {word}
        while forms.get(base, base) != base and base not in seen:
            seen.add(base)
            base = forms[base]
        forms[word] = base
    return forms


def build(language: str) -> str:
    from wordfreq import get_frequency_dict

    use = defaultdict(float)
    for word, frequency in get_frequency_dict(language, "large").items():
        if usable(normal(word)):
            use[normal(word)] += frequency
    forms = base_forms(language, use)
    total = defaultdict(float)
    for word, frequency in use.items():
        if word in forms:
            total[forms[word]] += frequency
    ranks = {base: rank for rank, base in enumerate(sorted(total, key=lambda b: (-total[b], b)), 1) if rank <= LISTED}
    lines, previous = [], ""
    for word in sorted(forms):
        base = forms[word]
        shared = len(os.path.commonprefix((previous, word)))
        kept = len(os.path.commonprefix((word, base)))
        lines.append(f"{shared}\t{word[shared:]}\t{len(word) - kept}\t{base[kept:]}\t{ranks.get(base, '')}")
        previous = word
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    FOLDER.mkdir(exist_ok=True)
    for language in sys.argv[1:] or LANGUAGES:
        text = build(language)
        path = FOLDER / f"{language}.txt.gz"
        path.write_bytes(gzip.compress(text.encode("utf-8"), 9, mtime=0))
        print(language, text.count("\n"), "forms,", path.stat().st_size // 1024, "KB")
