package app.immersiontools.core

import kotlin.math.hypot
import kotlin.math.max
import kotlin.math.min

data class Point(val x: Float, val y: Float)

/** The four corners of a word on the photo, in order around it. */
data class Quad(val corners: List<Point>) {
    val left = corners.minOf { it.x }
    val top = corners.minOf { it.y }
    val right = corners.maxOf { it.x }
    val bottom = corners.maxOf { it.y }

    /** 0 inside, otherwise the distance to the nearest edge. */
    fun distanceTo(p: Point): Float {
        var positive = false
        var negative = false
        var nearest = Float.MAX_VALUE
        for (i in corners.indices) {
            val a = corners[i]
            val b = corners[(i + 1) % corners.size]
            val dx = b.x - a.x
            val dy = b.y - a.y
            val cross = dx * (p.y - a.y) - dy * (p.x - a.x)
            if (cross > 0) positive = true
            if (cross < 0) negative = true
            val lengthSquared = dx * dx + dy * dy
            val t = if (lengthSquared == 0f) 0f else (((p.x - a.x) * dx + (p.y - a.y) * dy) / lengthSquared).coerceIn(0f, 1f)
            nearest = min(nearest, hypot(p.x - a.x - t * dx, p.y - a.y - t * dy))
        }
        return if (positive && negative) nearest else 0f
    }
}

/** One recognised piece: a word, or a single character in Japanese. */
data class OcrWord(val text: String, val quad: Quad)

/** A paragraph as the OCR engine grouped it: lines of words. */
data class OcrBlock(val lines: List<List<OcrWord>>)

/** A recognised word and its place in [PageText.text]. */
data class PlacedWord(val span: Span, val quad: Quad)

/** All text of a photo as one string (one line per block), linked to where each word is on the photo. */
class PageText private constructor(
    val text: String,
    val words: List<PlacedWord>,
    val language: String,
    private val sentences: List<Span>,
) {
    /** Index of the word at or nearest to [p], no further away than [reach]. */
    fun wordAt(p: Point, reach: Float): Int? {
        val (index, distance) = words.withIndex()
            .map { (i, word) -> i to word.quad.distanceTo(p) }
            .minByOrNull { it.second } ?: return null
        return index.takeIf { distance <= reach }
    }

    /** The whole sentence around a word. */
    fun sentenceAt(word: Int): Span {
        val span = words[word].span
        return sentences.firstOrNull { it.overlaps(span) } ?: span
    }

    /** Exactly the words between two words, in either order. */
    fun between(first: Int, last: Int) =
        Span(words[min(first, last)].span.start, words[max(first, last)].span.end)

    /** The selected text on a single line. */
    fun textOf(span: Span) = joinLines(text.substring(span.start, span.end), language)

    companion object {
        fun of(blocks: List<OcrBlock>, language: String): PageText {
            val text = StringBuilder()
            val words = mutableListOf<PlacedWord>()
            val sentences = mutableListOf<Span>()
            val filled = blocks.map { block -> OcrBlock(block.lines.filter { it.isNotEmpty() }) }.filter { it.lines.isNotEmpty() }
            for (block in readingOrder(filled)) {
                if (text.isNotEmpty()) text.append('\n')
                val blockStart = text.length
                block.lines.forEachIndexed { lineIndex, line ->
                    line.forEachIndexed { wordIndex, word ->
                        val startsLine = wordIndex == 0 && lineIndex > 0
                        if (startsLine && language != JAPANESE && endsHyphenated(text) && word.text.first().isLowerCase()) {
                            // "co-" + "mer" is one word: drop the hyphen here and from the first half.
                            text.setLength(text.length - 1)
                            val half = words.removeAt(words.lastIndex)
                            words += half.copy(span = Span(half.span.start, text.length))
                        } else if (text.length > blockStart && needsSpace(text.last(), word.text.first(), language)) {
                            text.append(' ')
                        }
                        val start = text.length
                        text.append(word.text)
                        words += PlacedWord(Span(start, text.length), word.quad)
                    }
                }
                splitSentences(text.substring(blockStart)).mapTo(sentences) {
                    Span(it.start + blockStart, it.end + blockStart)
                }
            }
            return PageText(text.toString(), words, language, sentences)
        }

        private fun endsHyphenated(text: CharSequence) =
            text.length >= 2 && text.last() in "-‐\u00AD" && text[text.length - 2].isLetter()

        private fun needsSpace(before: Char, after: Char, language: String) =
            language != JAPANESE || (before.code < 128 && before.isLetterOrDigit() && after.code < 128 && after.isLetterOrDigit())
    }
}

/**
 * Blocks in the order they are read, so that a drag can run from one into the next. The page is cut
 * along empty horizontal strips, and where there are none (columns side by side) along vertical ones.
 */
internal fun readingOrder(blocks: List<OcrBlock>): List<OcrBlock> {
    class Box(val block: OcrBlock) {
        private val quads = block.lines.flatten().map { it.quad }
        val left = quads.minOf { it.left }
        val top = quads.minOf { it.top }
        val right = quads.maxOf { it.right }
        val bottom = quads.maxOf { it.bottom }
    }

    fun cut(boxes: List<Box>, start: (Box) -> Float, end: (Box) -> Float): List<List<Box>> {
        val groups = mutableListOf<MutableList<Box>>()
        var reached = Float.NEGATIVE_INFINITY
        for (box in boxes.sortedBy(start)) {
            if (start(box) >= reached) groups += mutableListOf(box) else groups.last() += box
            reached = max(reached, end(box))
        }
        return groups
    }

    fun order(boxes: List<Box>): List<Box> {
        if (boxes.size < 2) return boxes
        val rows = cut(boxes, { it.top }, { it.bottom })
        if (rows.size > 1) return rows.flatMap(::order)
        val columns = cut(boxes, { it.left }, { it.right })
        if (columns.size > 1) return columns.flatMap(::order)
        return boxes.sortedBy { it.top }
    }
    return order(blocks.map(::Box)).map { it.block }
}
