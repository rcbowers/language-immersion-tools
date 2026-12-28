package app.immersiontools.core

import kotlin.math.abs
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

/** A paragraph: lines of words. [direction] is where its lines run to: right, unless the text is vertical or the photo turned. */
data class OcrBlock(val lines: List<List<OcrWord>>, val direction: Point = Point(1f, 0f))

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
            val filled = blocks.map { block -> block.copy(lines = block.lines.filter { it.isNotEmpty() }) }.filter { it.lines.isNotEmpty() }
            for (block in readingOrder(filled, language)) {
                if (text.isNotEmpty()) text.append('\n')
                val blockStart = text.length
                block.lines.forEachIndexed { lineIndex, line ->
                    line.forEachIndexed { wordIndex, word ->
                        val startsLine = wordIndex == 0 && lineIndex > 0
                        if (startsLine && !isUnspaced(language) && endsHyphenated(text) && word.text.first().isLowerCase()) {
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
            !isUnspaced(language) || (before.code < 128 && before.isLetterOrDigit() && after.code < 128 && after.isLetterOrDigit())
    }
}

/**
 * Blocks in the order they are read, so that a drag can run from one into the next. The page is cut
 * along empty strips between lines, and where there are none (columns side by side) along strips
 * across them. Vertical Japanese is the other way round: its tiers are read one after the other.
 */
internal fun readingOrder(blocks: List<OcrBlock>, language: String): List<OcrBlock> {
    if (blocks.size < 2) return blocks
    // Most of the text decides which way the page is held.
    val d = blocks.groupBy { quarterTurn(it.direction) }.maxBy { (_, some) -> some.sumOf { it.lines.sumOf { line -> line.size } } }.key
    val tiers = isUnspaced(language) && d.y > 0

    class Box(val block: OcrBlock) {
        private val corners = block.lines.flatten().flatMap { it.quad.corners }
        val left = corners.minOf { it.x * d.x + it.y * d.y }
        val right = corners.maxOf { it.x * d.x + it.y * d.y }
        val top = corners.minOf { it.y * d.x - it.x * d.y }
        val bottom = corners.maxOf { it.y * d.x - it.x * d.y }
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
        val rows = { cut(boxes, { it.top }, { it.bottom }) }
        val columns = { cut(boxes, { it.left }, { it.right }) }
        for (way in if (tiers) listOf(columns, rows) else listOf(rows, columns)) {
            val groups = way()
            if (groups.size > 1) return groups.flatMap(::order)
        }
        return boxes.sortedBy { it.top }
    }
    return order(blocks.map(::Box)).map { it.block }
}

private fun quarterTurn(d: Point) =
    if (abs(d.x) >= abs(d.y)) Point(if (d.x < 0) -1f else 1f, 0f) else Point(0f, if (d.y < 0) -1f else 1f)
