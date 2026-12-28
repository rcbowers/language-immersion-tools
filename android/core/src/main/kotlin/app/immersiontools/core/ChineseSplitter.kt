package app.immersiontools.core

import java.util.zip.GZIPInputStream
import kotlin.math.ln

/**
 * Splits Chinese into words as jieba does (https://github.com/fxsjy/jieba), which the desktop app uses: the most
 * likely way to divide the text into words of the dictionary, and a small model for words that aren't in it.
 * The data is made by `android/tools/chinese_data.py`.
 */
internal object ChineseSplitter {
    // One block of bytes that is searched by halving: a map would take ten times the memory.
    private val words by lazy { resource("words.txt.gz").let { byteArrayOf(NEW_LINE) + it } }
    private val total by lazy {
        var sum = 0L
        var count = 0L
        var counting = false
        for (byte in words) when {
            byte == TAB -> { counting = true; count = 0 }
            byte == NEW_LINE -> { if (counting) sum += count; counting = false }
            counting -> count = count * 10 + (byte - ZERO)
        }
        ln(sum.toDouble())
    }
    private val unknown by lazy {
        resource("unknown.txt.gz").decodeToString().lineSequence().associate { line ->
            val parts = line.split('\t')
            parts[0].first() to DoubleArray(4) { parts[it + 1].toDoubleOrNull() ?: NEVER }
        }
    }
    private val simple by lazy {
        val pairs = ChineseSplitter::class.java.getResourceAsStream("/chinese/simplified.txt")!!.use { it.readBytes().decodeToString() }
        HashMap<Char, Char>(pairs.length).apply { for (i in pairs.indices step 2) put(pairs[i], pairs[i + 1]) }
    }

    private fun resource(name: String) =
        GZIPInputStream(ChineseSplitter::class.java.getResourceAsStream("/chinese/$name")!!).use { it.readBytes() }

    /** One for one, so that positions stay. */
    fun simplified(text: String): String = String(CharArray(text.length) { simple[text[it]] ?: text[it] })

    fun split(line: String): List<Token> {
        val text = simplified(line)
        val tokens = mutableListOf<Token>()
        var at = 0
        while (at < text.length) {
            var end = at
            while (end < text.length && isWordLike(text[end])) end++
            if (end == at) { at++; continue } // punctuation and spaces
            for (word in cut(text.substring(at, end))) {
                if (word.any { it.isLetterOrDigit() || it == '_' }) tokens += Token(at, at + word.length, line.substring(at, at + word.length))
                at += word.length
            }
        }
        return tokens
    }

    private fun isHan(it: Char) = it in '\u3400'..'\u4DBF' || it in '\u4E00'..'\u9FFF' || it in '\uF900'..'\uFAFF'
    private fun isLatin(it: Char) = it in 'a'..'z' || it in 'A'..'Z' || it in '0'..'9'
    private fun isWordLike(it: Char) = isHan(it) || isLatin(it) || it in "+#&._%-" || it.isLetterOrDigit()

    private fun cut(text: String): List<String> {
        val n = text.length
        val score = DoubleArray(n + 1)
        val ends = IntArray(n)
        for (start in n - 1 downTo 0) {
            var best = Double.NEGATIVE_INFINITY
            var end = start + 1
            while (true) {
                val count = count(text.substring(start, end))
                if (count < 0 && end > start + 1) break // nothing in the dictionary starts like this
                if (count > 0 || end == start + 1) {
                    val chance = ln(maxOf(count, 1).toDouble()) - total + score[end]
                    if (chance >= best) { best = chance; ends[start] = end }
                }
                if (count < 0 || end == n) break
                end++
            }
            score[start] = best
        }
        val found = mutableListOf<String>()
        val loose = StringBuilder() // single characters in a row, perhaps an unknown word
        fun finish() {
            if (loose.length == 1 || count(loose.toString()) > 0) loose.forEach { found += it.toString() }
            else if (loose.isNotEmpty()) found += guess(loose.toString())
            loose.clear()
        }
        var at = 0
        while (at < n) {
            val word = text.substring(at, ends[at])
            if (word.length == 1) loose.append(word) else { finish(); found += word }
            at = ends[at]
        }
        finish()
        return found
    }

    /** How often a word is used; 0 if only longer words start with it, -1 if none does. */
    private fun count(word: String): Int {
        if (word.isEmpty()) return -1
        val data = words
        val key = word.encodeToByteArray()
        var low = 0
        var high = data.size - 1 // both stand on line breaks
        while (low < high) {
            var start = (low + high) / 2
            while (data[start] != NEW_LINE) start--
            var i = 0
            while (i < key.size && data[start + 1 + i] == key[i]) i++
            val next = data[start + 1 + i]
            if (i == key.size && next == TAB) {
                var count = 0
                var at = start + 2 + i
                while (data[at] != NEW_LINE) count = count * 10 + (data[at++] - ZERO)
                return count
            }
            if (i < key.size && (next.toInt() and 0xFF) < (key[i].toInt() and 0xFF)) {
                low = start + 1 + i
                while (data[low] != NEW_LINE) low++
            } else high = start
        }
        // The first line after the word: does it start with it?
        for (i in key.indices) if (high + 1 + i >= data.size || data[high + 1 + i] != key[i]) return -1
        return 0
    }

    /** Characters that aren't a known word: Chinese ones go to the model, letters and digits stay together. */
    private fun guess(text: String): List<String> {
        val found = mutableListOf<String>()
        var at = 0
        while (at < text.length) {
            var end = at
            while (end < text.length && isHan(text[end])) end++
            if (end > at) found += mostLikely(text.substring(at, end))
            else {
                while (end < text.length && isLatin(text[end])) end++
                if (end > at) {
                    DECIMALS.matchAt(text, end)?.let { end = it.range.last + 1 }
                    if (end < text.length && text[end] == '%') end++
                } else end++
                found += text.substring(at, end)
            }
            at = end
        }
        return found
    }

    /** Whether each character begins, continues or ends a word, or is one (B, M, E, S), as is most likely together. */
    private fun mostLikely(text: String): List<String> {
        var chances = DoubleArray(4) { START[it] + emit(text[0], it) }
        val from = Array(text.length) { IntArray(4) }
        for (i in 1 until text.length) {
            chances = DoubleArray(4) { state ->
                val previous = BEFORE[state].maxWith(compareBy({ chances[it] + CHANGE[it][state] }, { NAMES[it] }))
                from[i][state] = previous
                chances[previous] + CHANGE[previous][state] + emit(text[i], state)
            }
        }
        val states = IntArray(text.length)
        states[text.length - 1] = if (chances[E] > chances[S]) E else S
        for (i in text.length - 1 downTo 1) states[i - 1] = from[i][states[i]]
        val found = mutableListOf<String>()
        var start = 0
        for (i in text.indices) if (states[i] == E || states[i] == S || i == text.length - 1) {
            found += text.substring(start, i + 1)
            start = i + 1
        }
        return found
    }

    private fun emit(character: Char, state: Int) = unknown[character]?.get(state) ?: NEVER

    private const val NEW_LINE = '\n'.code.toByte()
    private const val TAB = '\t'.code.toByte()
    private const val ZERO = '0'.code
    private val DECIMALS = Regex("""\.\d+""")
    private const val NEVER = -3.14e100
    private const val E = 2
    private const val S = 3
    private const val NAMES = "BMES"
    private val START = doubleArrayOf(-0.26268660809250016, NEVER, NEVER, -1.4652633398537678)
    private val BEFORE = arrayOf(listOf(E, S), listOf(0, 1), listOf(0, 1), listOf(E, S))
    private val CHANGE = arrayOf(
        doubleArrayOf(NEVER, -0.916290731874155, -0.51082562376599, NEVER),
        doubleArrayOf(NEVER, -1.2603623820268226, -0.33344856811948514, NEVER),
        doubleArrayOf(-0.5897149736854513, NEVER, NEVER, -0.8085250474669937),
        doubleArrayOf(-0.7211965654669841, NEVER, NEVER, -0.6658631448798212),
    )
}
