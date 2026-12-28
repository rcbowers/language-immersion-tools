package app.immersiontools.core

import com.atilika.kuromoji.ipadic.Tokenizer as Kuromoji

/** A tappable word. Port of the desktop's `core/tokenizer.py`. */
data class Token(val start: Int, val end: Int, val text: String, val lemma: String = "", val isName: Boolean = false)

// Spelled out because `\w` means different things on Android and on a desktop JVM.
internal const val WORD_CHAR = """[\p{L}\p{M}\p{N}_]"""
private val WORD = Regex("$WORD_CHAR+(?:['’\\-]$WORD_CHAR+)*")
// French and Italian elision: l'école is two words, l' and école.
private val ELIDED_WORD = Regex("$WORD_CHAR+['’](?=$WORD_CHAR)|$WORD_CHAR+(?:-$WORD_CHAR+)*")
private val HAS_WORD_CHAR = Regex(WORD_CHAR)

private val kuromoji by lazy { Kuromoji() } // loads its dictionary: slow the first time

/** Split a line into words, keeping offsets. Call off the main thread. */
fun tokenize(line: String, language: String): List<Token> =
    when (language) {
        JAPANESE -> japanese(line)
        CHINESE -> ChineseSplitter.split(line)
        else -> (if (language == FRENCH || language == ITALIAN) ELIDED_WORD else WORD).findAll(line)
            .map { Token(it.range.first, it.range.last + 1, it.value) }.toList()
    }

private fun japanese(line: String): List<Token> = kuromoji.tokenize(line)
    .filter { HAS_WORD_CHAR.containsMatchIn(it.surface) }
    .map {
        val lemma = it.baseForm.orEmpty()
        Token(it.position, it.position + it.surface.length, it.surface, if (lemma == "*") "" else lemma, it.partOfSpeechLevel2 == "固有名詞")
    }
