package app.immersiontools.core.ocr

import app.immersiontools.core.isUnspaced
import app.immersiontools.core.OcrBlock
import app.immersiontools.core.OcrWord
import app.immersiontools.core.Point
import kotlin.math.abs
import kotlin.math.atan2
import kotlin.math.max
import kotlin.math.min

/** A line that has been read. */
class ReadLine(val line: TextLine, val words: List<OcrWord>) {
    val text get() = words.joinToString(" ") { it.text }
}

private const val SENTENCE_ENDS = ".!?…:。！？"
private const val CLOSERS = "\"'»”’)]」』）"

/** Joins lines into paragraphs, so that a sentence can run from one line into the next. */
fun paragraphs(lines: List<ReadLine>, language: String): List<OcrBlock> =
    lines.filter { it.words.isNotEmpty() && (!isUnspaced(language) || lines.none { line -> line.isAnnotatedBy(it) }) }.groupBy { it.line.vertical }.values.flatMap { some ->
        // Turn the page so that text runs along x and lines follow each other along y. For vertical
        // Japanese that makes the next column, to the left, the next line.
        val longest = some.sortedByDescending { it.line.length }.take(9).sortedBy { it.line.direction.let { d -> atan2(d.y, d.x) } }
        val direction = longest[longest.size / 2].line.direction
        val rows = some.map { Row(it, direction) }
        chain(joinRows(rows, language)).flatMap { split(it, language) }
            .map { block -> OcrBlock(block.map { it.words }, direction) }
    }

/** Whether [other] is furigana: small kana squeezed in just before this line. */
private fun ReadLine.isAnnotatedBy(other: ReadLine): Boolean {
    if (other === this || min(other.line.height, other.line.length) > 0.7f * line.height) return false
    if (!other.words.all { word -> word.text.all { it in '\u3040'..'\u30ff' } }) return false
    val (along, across) = line.locate(other.line.center)
    return along in line.start..line.end && across / line.height in -1.05f..-0.35f
}

/** A line seen in the turned page. */
private class Row(val words: List<OcrWord>, val height: Float, private val middle: List<Point>) {
    val left = middle.first().x
    val right = middle.last().x
    val text = words.joinToString(" ") { it.text }

    constructor(read: ReadLine, d: Point) : this(
        read.words, read.line.height,
        List(9) {
            val p = read.line.pointAt(read.line.start + read.line.length * it / 8, 0f)
            Point(p.x * d.x + p.y * d.y, -p.x * d.y + p.y * d.x)
        }.sortedBy { it.x },
    )

    fun yAt(x: Float): Float {
        val i = middle.indexOfFirst { it.x >= x }.let { if (it < 0) middle.lastIndex else it }.coerceAtLeast(1)
        val a = middle[i - 1]
        val b = middle[i]
        return if (b.x - a.x < 1e-3f) a.y else a.y + (b.y - a.y) * (x - a.x) / (b.x - a.x)
    }

    fun overlap(other: Row) = min(right, other.right) - max(left, other.left)

    /** How far [other] is below this line, where they are closest side by side. */
    fun distanceTo(other: Row): Float {
        val x = (max(left, other.left) + min(right, other.right)) / 2
        return other.yAt(x) - yAt(x)
    }

    fun plus(other: Row) = Row(words + other.words, max(height, other.height), middle + other.middle)
}

/** Joins pieces of one line that the detector found separately. */
private fun joinRows(rows: List<Row>, language: String): List<Row> {
    val joined = mutableListOf<Row>()
    for (row in rows.sortedBy { it.left }) {
        val before = joined.indices.filter { i ->
            val other = joined[i]
            val gap = row.left - other.right
            gap < (if (isUnspaced(language)) 0.8f else 1f) * min(row.height, other.height) && gap > -0.8f * row.height &&
                abs(other.distanceTo(row)) < 0.3f * min(row.height, other.height) && similar(row, other)
        }.minByOrNull { abs(joined[it].distanceTo(row)) }
        if (before == null) joined += row else joined[before] = joined[before].plus(row)
    }
    return joined
}

private fun similar(a: Row, b: Row) = max(a.height, b.height) < 1.45f * min(a.height, b.height)

/** Puts each line after the one right above it. */
private fun chain(rows: List<Row>): List<List<Row>> {
    val chains = mutableListOf<MutableList<Row>>()
    for (row in rows.sortedBy { it.yAt((it.left + it.right) / 2) }) {
        val above = chains.filter { chain ->
            val last = chain.last()
            val distance = last.distanceTo(row)
            val usual = if (chain.size > 1) 1.35f * chain[chain.size - 2].distanceTo(last) else 2.2f * row.height
            similar(last, row) && last.overlap(row) > 0.5f * min(row.right - row.left, last.right - last.left) &&
                distance > 0.4f * row.height && distance < min(usual, 2.2f * row.height)
        }.minByOrNull { it.last().distanceTo(row) }
        if (above == null) chains += mutableListOf(row) else above += row
    }
    return chains
}

/** Splits lines that follow each other where a new paragraph starts. */
private fun split(rows: List<Row>, language: String): List<List<Row>> {
    val rights = rows.map { it.right }.sortedDescending()
    val edge = rights[if (rows.size >= 5) 1 else 0] // one line may stick out
    val blocks = mutableListOf(mutableListOf(rows.first()))
    for ((above, row) in rows.zipWithNext()) {
        val end = above.text.trimEnd { it in CLOSERS || it == ' ' }.lastOrNull()
        val ended = end == null || end in SENTENCE_ENDS
        val goesOn = !ended && (isUnspaced(language) || end in "-‐,;" || row.text.first().isLowerCase())
        // A line is only broken when the next word does not fit any more. If it did fit, the break was meant.
        val first = row.words.first()
        val needed = if (isUnspaced(language)) 2.5f * row.height else (first.text.length + 2) * row.width() + 0.5f * row.height
        val meant = edge - above.right > needed
        val indented = ended && row.left - above.left > 0.6f * row.height
        if (indented || (meant && !goesOn)) blocks += mutableListOf(row) else blocks.last() += row
    }
    return blocks
}

/** The usual width of a letter. */
private fun Row.width() = (right - left) / max(1, text.length)
