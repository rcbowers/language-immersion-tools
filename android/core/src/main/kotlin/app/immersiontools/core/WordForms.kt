package app.immersiontools.core

import java.io.DataInputStream
import java.text.Normalizer
import java.util.zip.GZIPInputStream

/**
 * What all forms of a word share ("hablar" for "hablaron"), and its place among the most used words of the language:
 * null if it isn't among the first [WordForms.LISTED]. [listed] is false for a form that isn't in the list at all.
 */
data class WordForm(val base: String, val rank: Int?, val listed: Boolean)

/** As the lists write it: lower case, without the apostrophe of an elided "l'". */
fun normal(word: String): String = Normalizer.normalize(word, Normalizer.Form.NFC).lowercase().replace('’', '\'').trim('\'')

/**
 * One language's list, the same file as the desktop's (`src/immersion_app/words`, see `tools/build_word_lists.py`).
 * It stays packed in memory, with the full word of every [STEP]th line beside it. Ports `core/word_forms.py`.
 */
class WordForms private constructor(private val language: String, private val data: ByteArray) {
    private val starts: IntArray
    private val keys: Array<ByteArray>

    init {
        val lines = data.count { it == NEW_LINE }
        starts = IntArray((lines + STEP - 1) / STEP)
        val found = arrayOfNulls<ByteArray>(starts.size)
        val word = Buffer()
        var at = 0
        for (line in 0 until lines) {
            val start = at
            at = word.read(data, at)
            if (line % STEP == 0) {
                starts[line / STEP] = start
                found[line / STEP] = word.bytes.copyOf(word.size)
            }
            while (data[at] != NEW_LINE) at++
            at++
        }
        keys = found.requireNoNulls()
    }

    /** A token may carry its own dictionary form (Japanese), which then decides. */
    fun lookUp(token: Token): WordForm = lookUp(token.lemma.ifEmpty { token.text })

    fun lookUp(text: String): WordForm {
        val word = normal(text).let { if (language == CHINESE) ChineseSplitter.simplified(it) else it }
        val key = word.encodeToByteArray()
        var low = 0
        var high = keys.size - 1
        while (low < high) {
            val middle = (low + high + 1) / 2
            if (compare(keys[middle], keys[middle].size, key) <= 0) low = middle else high = middle - 1
        }
        val current = Buffer()
        var at = starts[low]
        for (line in 0 until STEP) {
            if (at >= data.size) break
            if (line == 0) { // it is written as what differs from the line before
                current.set(keys[low])
                at = Buffer().skip(data, at)
            } else at = current.read(data, at)
            var end = at
            while (data[end] != NEW_LINE) end++
            val order = compare(current.bytes, current.size, key)
            if (order == 0) {
                val (cut, ending, rank) = data.decodeToString(at, end).split('\t')
                val base = word.substring(0, word.offsetByCodePoints(word.length, -cut.toInt())) + ending
                return WordForm(base, rank.toIntOrNull(), true)
            }
            if (order > 0) break
            at = end + 1
        }
        return WordForm(word, null, false)
    }

    /** [token], or its parts when only those are words: "veux-tu", "franco-alemán". */
    fun split(token: Token): List<Token> {
        val pieces = token.text.split('-')
        if (pieces.size == 1 || pieces.any { it.isEmpty() } || lookUp(token).listed || !pieces.all { lookUp(it).listed }) return listOf(token)
        var start = token.start
        return pieces.map { piece -> Token(start, start + piece.length, piece).also { start += piece.length + 1 } }
    }

    /** A word being put together from what its line shares with the one before. */
    private class Buffer {
        var bytes = ByteArray(64)
        var size = 0

        fun set(word: ByteArray) {
            if (bytes.size < word.size) bytes = ByteArray(word.size * 2)
            word.copyInto(bytes)
            size = word.size
        }

        /** Reads "shared<TAB>rest<TAB>" at [from]; gives where the rest of the line starts. */
        fun read(data: ByteArray, from: Int): Int {
            var at = from
            var shared = 0
            while (data[at] != TAB) shared = shared * 10 + (data[at++] - ZERO)
            at++
            var keep = 0
            while (shared > 0) { // letters, of several bytes each
                keep++
                while (keep < size && bytes[keep].toInt() and 0xC0 == 0x80) keep++
                shared--
            }
            size = keep
            while (data[at] != TAB) {
                if (size == bytes.size) bytes = bytes.copyOf(size * 2)
                bytes[size++] = data[at++]
            }
            return at + 1
        }

        fun skip(data: ByteArray, from: Int): Int {
            var at = from
            repeat(2) { while (data[at] != TAB) at++; at++ }
            return at
        }
    }

    companion object {
        const val LISTED = 60_000
        private const val STEP = 64
        private const val NEW_LINE = '\n'.code.toByte()
        private const val TAB = '\t'.code.toByte()
        private const val ZERO = '0'.code

        private fun compare(word: ByteArray, size: Int, other: ByteArray): Int {
            for (i in 0 until minOf(size, other.size)) {
                val difference = (word[i].toInt() and 0xFF) - (other[i].toInt() and 0xFF)
                if (difference != 0) return difference
            }
            return size - other.size
        }

        private var loaded: Pair<String, WordForms>? = null

        /** The list for [language], or null without one. Takes a moment the first time: call off the main thread. */
        @Synchronized
        fun of(language: String): WordForms? {
            loaded?.let { (code, forms) -> if (code == language) return forms }
            loaded = null // two of them would take too much of a small phone's memory
            val packed = WordForms::class.java.getResourceAsStream("/words/$language.txt.gz")?.use { it.readBytes() } ?: return null
            val size = packed.takeLast(4).foldIndexed(0) { i, sum, byte -> sum or ((byte.toInt() and 0xFF) shl (8 * i)) }
            val data = ByteArray(size).also { DataInputStream(GZIPInputStream(packed.inputStream())).use { input -> input.readFully(it) } }
            return WordForms(language, if (data.last() == NEW_LINE) data else data + NEW_LINE).also { loaded = language to it }
        }
    }
}
