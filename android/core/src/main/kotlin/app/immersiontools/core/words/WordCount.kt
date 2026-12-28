package app.immersiontools.core.words

import app.immersiontools.core.ENGLISH
import app.immersiontools.core.WordForm
import app.immersiontools.core.WordForms
import app.immersiontools.core.book.splitProse
import app.immersiontools.core.isUnspaced
import app.immersiontools.core.normal
import app.immersiontools.core.tokenize

/** The different words of a text. Ports the desktop's `core/word_count.py`. */

/** [form] is the word as first seen, in [example]. */
data class CountedWord(val base: String, val form: String, val rank: Int?, val example: String, val lower: Boolean = false, val name: Boolean = false) {
    /** Seen with a capital inside a sentence and never without. */
    val isName get() = name && !lower
}

// English writes these with a capital anywhere, so a capital doesn't make them names.
private val ENGLISH_CAPITALS = ("i i'm i've i'll i'd monday tuesday wednesday thursday friday saturday sunday january february " +
    "march april may june july august september october november december").split(" ").toSet()
private const val EXAMPLE_LENGTH = 240
// Fewer different words than this say nothing about which language a text is in.
private const val ENOUGH_TO_JUDGE = 60
private const val RECOGNISED_SHARE = 0.4
private val SPACES = Regex("""\s+""")

class WordCounter(private val language: String, private val forms: WordForms) {
    private val words = LinkedHashMap<String, CountedWord>()
    private val found = HashMap<String, WordForm>()
    val counted: Collection<CountedWord> get() = words.values

    /** Go on from what was counted before. */
    fun restore(counted: Iterable<CountedWord>) = counted.forEach { words[it.base] = it }

    fun add(paragraph: String) {
        val text = SPACES.replace(paragraph, " ").trim()
        for (span in splitProse(text)) {
            val sentence = text.substring(span.start, span.end)
            val tokens = tokenize(sentence, language).flatMap(forms::split)
            // The first word always has a capital. More of them: a heading or a shouted line.
            val title = tokens.drop(1).count { it.text.first().isUpperCase() } > (tokens.size - 1) * 0.6
            for ((index, token) in tokens.withIndex()) {
                if (token.text.none { it.isLetter() }) continue
                val form = found.getOrPut(token.lemma.ifEmpty { token.text }) { forms.lookUp(token) }
                if (form.base.isEmpty()) continue
                val word = words.getOrPut(form.base) { CountedWord(form.base, token.text, form.rank, sentence.take(EXAMPLE_LENGTH)) }
                val lower: Boolean
                val name: Boolean
                if (isUnspaced(language)) {
                    name = token.isName
                    lower = !name
                } else {
                    lower = !token.text.first().isUpperCase() || language == ENGLISH && normal(token.text) in ENGLISH_CAPITALS
                    name = !lower && index > 0 && !title && continues(sentence, token.start)
                }
                if (lower && !word.lower || name && !word.name) words[form.base] = word.copy(lower = word.lower || lower, name = word.name || name)
            }
        }
    }

    /** Whether the word at [position] follows another word directly: «Dijo: "Ven"» starts anew after the colon. */
    private fun continues(sentence: String, position: Int) = sentence.substring(0, position).trimEnd().lastOrNull()?.let { it.isLetterOrDigit() || it == ',' } == true
}

fun looksLikeAnotherLanguage(words: Collection<CountedWord>): Boolean {
    val considered = words.filter { !it.isName }
    return considered.size >= ENOUGH_TO_JUDGE && considered.count { it.rank != null } < considered.size * RECOGNISED_SHARE
}
