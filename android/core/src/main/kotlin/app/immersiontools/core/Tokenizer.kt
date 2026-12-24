package app.immersiontools.core

import com.atilika.kuromoji.ipadic.Tokenizer as Kuromoji

/** A tappable word. Port of the desktop's `core/tokenizer.py`. */
data class Token(val start: Int, val end: Int, val text: String, val lemma: String = "")

const val SPANISH = "es"
const val JAPANESE = "ja"

// Spelled out because `\w` means different things on Android and on a desktop JVM.
internal const val WORD_CHAR = """[\p{L}\p{M}\p{N}_]"""
private val WORD = Regex("$WORD_CHAR+(?:['’\\-]$WORD_CHAR+)*")
private val HAS_WORD_CHAR = Regex(WORD_CHAR)

private val kuromoji by lazy { Kuromoji() } // loads its dictionary: slow the first time

/** Split a line into words, keeping offsets. Call off the main thread. */
fun tokenize(line: String, language: String): List<Token> =
    if (language == JAPANESE) japanese(line) else WORD.findAll(line).map { Token(it.range.first, it.range.last + 1, it.value) }.toList()

private fun japanese(line: String): List<Token> = kuromoji.tokenize(line)
    .filter { HAS_WORD_CHAR.containsMatchIn(it.surface) }
    .map {
        val lemma = it.baseForm.orEmpty()
        Token(it.position, it.position + it.surface.length, it.surface, if (lemma == "*") "" else lemma)
    }
