package app.immersiontools.core.words

import app.immersiontools.core.Token
import app.immersiontools.core.WordForms
import app.immersiontools.core.tokenize

/** Which words count as known. Ports the desktop's `core/known_words.py` and `card_words.py`. */

enum class WordState { NEW, LEARNING, KNOWN, IGNORED }

/** How far a card is. A choice of level means "at least this far". */
enum class CardLevel(val label: String) { ANY("All cards"), REVIEWED("Cards I reviewed at least once"), MATURE("Mature cards (21 days or more)") }

/** What the user counts as known, for one language. [deck] is empty for the deck that cards are added to. */
data class KnownChoices(
    val cardWords: Boolean = true,
    val sentenceWords: Boolean = true,
    /** The most used words of the language, up to this rank. */
    val commonLimit: Int = 0,
    val cards: CardLevel = CardLevel.REVIEWED,
    val deck: String = "",
) {
    companion object {
        val LIMITS = listOf(0, 500, 1_000, 1_500, 2_000, 3_000, 5_000)
    }
}

/** Base forms on the user's cards, with the furthest level among the cards they are on. */
data class CardWords(val targets: Map<String, CardLevel> = emptyMap(), val sentences: Map<String, CardLevel> = emptyMap(), val notes: Int = 0)

/** A mark made by hand always wins. */
fun wordState(base: String, rank: Int?, choices: KnownChoices, cards: CardWords, marks: Map<String, WordState>): WordState {
    marks[base]?.let { return it }
    if (rank != null && rank <= choices.commonLimit) return WordState.KNOWN
    val target = cards.targets[base]
    val sentence = if (choices.sentenceWords) cards.sentences[base] else null
    val level = listOfNotNull(target.takeIf { choices.cardWords }, sentence).maxOrNull()
    if (level != null && level >= choices.cards) return WordState.KNOWN
    return if (target != null || sentence != null) WordState.LEARNING else WordState.NEW
}

/** How common the words of a text are: up to each rank, and rarer. */
val BANDS = listOf(1_000, 2_000, 5_000, 10_000, 20_000)

fun bandOf(rank: Int?): Int = BANDS.indexOfFirst { rank != null && rank <= it }.let { if (it < 0) BANDS.size else it }

fun bandName(index: Int): String = when (index) {
    0 -> "Top %,d".format(BANDS[0])
    BANDS.size -> "Rarer than %,d".format(BANDS.last())
    else -> "%,d–%,d".format(BANDS[index - 1], BANDS[index])
}

/** How many of a text's different words are known, and by band how many are in each state. */
data class Summary(val total: Int, val known: Int, val bands: List<Map<WordState, Int>>) {
    /** Rounded down, so 100 means every word. */
    val percent get() = if (total == 0) 0 else (known * 100L / total).toInt()
}

/** From the rank and state of each different word. Ignored words aren't counted; leave names out. */
fun summarise(states: Iterable<Pair<Int?, WordState>>): Summary {
    val bands = List(BANDS.size + 1) { mutableMapOf(WordState.KNOWN to 0, WordState.LEARNING to 0, WordState.NEW to 0) }
    for ((rank, state) in states) if (state != WordState.IGNORED) bands[bandOf(rank)].merge(state, 1, Int::plus)
    return Summary(bands.sumOf { it.values.sum() }, bands.sumOf { it.getValue(WordState.KNOWN) }, bands)
}

private const val FILLER = 200 // words this common say nothing in a phrase: "a lo", or the ending ました

private fun wordsIn(text: String, language: String, forms: WordForms): List<Token> =
    tokenize(text, language).flatMap(forms::split).filter { token -> token.text.any { it.isLetter() } }

/** Base form of the word a card is about; of a phrase, its words that carry meaning. */
fun targetBases(text: String, language: String, forms: WordForms): Set<String> {
    var found = wordsIn(text, language, forms).map(forms::lookUp)
    if (found.size > 1) found = found.filter { it.rank == null || it.rank > FILLER }.ifEmpty { listOf(found.maxBy { it.rank ?: 0 }) }
    return found.map { it.base }.filter { it.isNotEmpty() }.toSet()
}

/** Collects the words of cards, given the field with the sentence. */
class CardWordCollector(private val language: String, private val forms: WordForms) {
    private val targets = mutableMapOf<String, CardLevel>()
    private val sentences = mutableMapOf<String, CardLevel>()
    private var notes = 0

    fun add(field: String, level: CardLevel) {
        notes++
        for (base in targetBases(minedWord(field), language, forms)) targets.merge(base, level, ::maxOf)
        for (line in plainText(field).lines()) for (token in wordsIn(line, language, forms)) {
            forms.lookUp(token).base.takeIf { it.isNotEmpty() }?.let { sentences.merge(it, level, ::maxOf) }
        }
    }

    fun result() = CardWords(targets, sentences, notes)
}
