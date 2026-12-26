package app.immersiontools.core.book

import kotlin.math.abs
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt

/**
 * Rebuilds the running text of a PDF: paragraphs, headings and pictures in reading order.
 * Ports the desktop's `core/pdf_text_extractor.py`; keep them alike.
 */

data class Box(val x0: Float, val y0: Float, val x1: Float, val y1: Float) {
    val width get() = x1 - x0
    val height get() = y1 - y0
}

sealed interface PdfItem

/** A printed line; [size] is that of most of its text. */
data class PdfLine(val text: String, val box: Box, val size: Float, val rotated: Boolean = false)

data class PdfText(val lines: List<PdfLine>) : PdfItem

class PdfPicture(val box: Box, val load: () -> ByteArray?) : PdfItem

class PdfPage(val width: Float, val height: Float, val items: List<PdfItem>)

data class PdfTitle(val title: String, val page: Int, val depth: Int)

/** An open PDF. */
interface PdfSource : AutoCloseable {
    val pageCount: Int
    val contents: List<PdfTitle>
    fun page(index: Int): PdfPage
}

internal sealed interface PdfElement {
    /** [pages] are the pages that start in this text, and where in it. */
    data class Text(val text: String, val heading: Boolean, val titles: List<PdfTitle> = emptyList(), val pages: Map<Int, Int> = emptyMap()) : PdfElement
    class Picture(val picture: PdfPicture) : PdfElement
}

// A chapter (which starts on a new page) needs at least this much text before it.
private const val MIN_CHAPTER_CHARS = 1500
private val SPACES = Regex("""\s+""")

fun readPdf(source: PdfSource, name: String, pictures: PictureStore, onProgress: (Float) -> Unit = {}): Book {
    val blocks = mutableListOf<Block>()
    val contents = mutableListOf<ContentsEntry>()
    val sections = mutableListOf<Int>()
    val pages = arrayOfNulls<Position>(source.pageCount)
    var chars = 0
    for (element in PdfReader(source, onProgress).elements()) when (element) {
        is PdfElement.Picture -> element.picture.load()?.let(pictures::save)?.let { blocks += it }
        is PdfElement.Text -> {
            val text = element.text.replace("\u00AD", "").replace(SPACES, " ").trim()
            if (text.isEmpty()) continue
            val titles = element.titles.ifEmpty {
                if (element.heading && source.contents.isEmpty()) listOf(PdfTitle(text, 0, 0)) else emptyList()
            }
            if (titles.isNotEmpty() && chars >= MIN_CHAPTER_CHARS) {
                sections += blocks.size
                chars = 0
            }
            for ((page, offset) in element.pages) pages[page] = Position(blocks.size, offset.coerceIn(0, text.length - 1))
            titles.mapTo(contents) { ContentsEntry(it.title, blocks.size, it.depth) }
            blocks += TextBlock(text, if (element.heading) TextKind.HEADING else TextKind.PARAGRAPH)
            if (!element.heading) chars += text.length
        }
    }
    if (blocks.none { it is TextBlock }) {
        throw BookException("No text was found in this PDF. It may be a scan: pictures of pages, without text that can be selected.")
    }
    // A page without text of its own, such as one with only a picture, leads to the text after it.
    var next = pages.lastOrNull { it != null } ?: Position(0)
    for (index in pages.indices.reversed()) next = pages[index] ?: next.also { pages[index] = it }
    return Book(name, blocks, contents, sections, pages = pages.map { it!! })
}

// Sizes relative to the size of the body text.
private const val HEADING_SIZE = 1.15f
private const val NOTE_SIZE = 0.88f
private const val MAX_HEADING_WORDS = 14
// A header or footer is the same (apart from numbers), at the same height, on at least this many pages
// with small gaps (left and right pages often differ).
private const val REPEATED_PAGES = 3
private const val REPEATED_GAP = 2
private const val EDGE_ROWS = 2
private const val SAMPLE_PAGES = 60
private const val MIN_PICTURE_POINTS = 24
private const val FULL_PAGE = 0.85f
/** A picture repeated in the same place is a logo, unless it is larger than this part of the page. */
private const val LOGO_PAGE = 0.25f

private val ENDS_SENTENCE = Regex("""[.!?…:。！？]["'»”’)\]」』]*(?:\[?\d{1,3}\]?)?$""")
private val PAGE_NUMBER = Regex("""^[^\p{L}\p{N}_]*\d{1,4}[^\p{L}\p{N}_]*$""")
private val BULLET = Regex("""^(?:[•◦▪■●*]|[-–]\s|\(?\d{1,2}[.)]\s|\(?[a-z]\)\s)""")
private val DIGITS = Regex("""\d+""")
private val SPLIT_WORD = Regex("""\p{L}[-\u00AD\u2010]$""")
private val ENDS_JAPANESE = Regex("""[\u3040-\u30FF\u3400-\u9FFF、。]$""")

private fun letters(text: String) = text.lowercase().filter { it.isLetterOrDigit() }
private fun words(text: String) = text.trim().split(SPACES).size
private fun <T> mostCommon(items: Iterable<T>) = items.groupingBy { it }.eachCount().maxBy { it.value }.key
private fun median(values: List<Float>) = values.sorted().let { (it[(it.size - 1) / 2] + it[it.size / 2]) / 2 }

internal class PdfReader(private val source: PdfSource, private val onProgress: (Float) -> Unit) {
    /** One printed line. */
    private class Row(var text: String, val x0: Float, var y0: Float, var x1: Float, var y1: Float, var size: Float) {
        var left = 0f // edges of the column it belongs to
        var right = 0f
        /** The page it is the first row of, or -1. */
        var startsPage = -1
        val width get() = max(1f, right - left)
    }

    private val waitingTitles = source.contents.filter { it.title.isNotBlank() && it.page >= 0 }.groupByTo(mutableMapOf()) { it.page }
    private var repeated = emptySet<Pair<String, Int>>()
    private var logos = emptySet<List<Int>>()
    private var bodySize = 11f
    private var pitch = 14f

    // Paragraph being built, and what has to wait until it is complete.
    private var rows = mutableListOf<Row>()
    private var heading = false
    private var titles = listOf<PdfTitle>()
    private var waiting = mutableListOf<PdfElement>()
    private var notes = mutableListOf<Row>()

    fun elements(): Sequence<PdfElement> = sequence {
        survey()
        val count = source.pageCount
        for (index in 0 until count) {
            onProgress((count + index) / (2f * count))
            page(source.page(index), index, waitingTitles[index].orEmpty())
        }
        close()
    }

    /** Learn the text size, line spacing, running headers and repeated pictures. */
    private fun survey() {
        val edges = mutableMapOf<Pair<String, Int>, MutableList<Int>>()
        val places = mutableMapOf<List<Int>, Int>()
        val sizes = mutableMapOf<Int, Int>()
        val pitches = mutableListOf<Float>()
        val count = source.pageCount
        val every = max(1, count / SAMPLE_PAGES)
        for (index in 0 until count) {
            onProgress(index / (2f * count))
            val page = source.page(index)
            val found = page.items.filterIsInstance<PdfText>().flatMap(::rowsOf)
            for (row in edgeRows(found)) edges.getOrPut(edgeKey(row)) { mutableListOf() } += index
            page.items.filterIsInstance<PdfPicture>().filter { mayBeLogo(it, page) }.map(::place).distinct()
                .forEach { places.merge(it, 1, Int::plus) }
            if (index % every == 0) {
                for (row in found) sizes.merge((row.size * 10).roundToInt(), row.text.length, Int::plus)
                found.zipWithNext { a, b -> b.y0 - a.y0 to a.size }.filter { (gap, size) -> gap > 0 && gap < 3 * size }.mapTo(pitches) { it.first }
            }
        }
        repeated = edges.filterValues { longestRun(it) >= REPEATED_PAGES }.keys
        logos = places.filterValues { it >= REPEATED_PAGES }.keys
        if (sizes.isNotEmpty()) bodySize = sizes.maxBy { it.value }.key / 10f
        if (pitches.isNotEmpty()) pitch = median(pitches)
    }

    private fun place(picture: PdfPicture) = picture.box.run { listOf(x0, y0, x1, y1).map { it.roundToInt() } }
    private fun mayBeLogo(picture: PdfPicture, page: PdfPage) = picture.box.run { width * height } < LOGO_PAGE * page.width * page.height

    private fun edgeKey(row: Row) = row.text.trim().replace(SPACES, " ").replace(DIGITS, "#") to (row.y0 / 4).roundToInt()

    private fun longestRun(pages: List<Int>): Int {
        var longest = 1
        var run = 1
        for ((previous, page) in pages.zipWithNext()) {
            if (page == previous) continue // the same line twice on one page counts once
            run = if (page - previous <= REPEATED_GAP) run + 1 else 1
            longest = max(longest, run)
        }
        return longest
    }

    private fun edgeRows(rows: List<Row>): List<Row> {
        val ordered = rows.sortedBy { it.y0 }
        return ordered.take(EDGE_ROWS) + ordered.drop(EDGE_ROWS).takeLast(EDGE_ROWS)
    }

    private fun rowsOf(block: PdfText): List<Row> {
        val rows = mutableListOf<Row>()
        for (line in block.lines) {
            if (line.rotated || line.text.isBlank()) continue // margin stamps, axis labels
            val (x0, y0, x1, y1) = line.box
            val last = rows.lastOrNull()
            // Wide gaps split one printed line into several.
            if (last != null && x0 >= last.x1 - 1 && min(y1, last.y1) - max(y0, last.y0) > 0.5f * min(y1 - y0, last.y1 - last.y0)) {
                last.text = "${last.text.trimEnd()} ${line.text.trim()}"
                last.x1 = x1
                last.y0 = min(y0, last.y0)
                last.y1 = max(y1, last.y1)
                last.size = max(last.size, line.size)
            } else {
                rows += Row(line.text.trim(), x0, y0, x1, y1, line.size)
            }
        }
        return rows
    }

    private suspend fun SequenceScope<PdfElement>.page(page: PdfPage, index: Int, pageTitles: List<PdfTitle>) {
        val hasText = page.items.any { it is PdfText }
        var items: List<Any> = page.items.flatMap { item ->
            when (item) {
                is PdfText -> rowsOf(item)
                is PdfPicture -> listOf(item).filter { isShown(it, page, hasText) }
            }
        }
        val all = items.filterIsInstance<Row>()
        // Large text is a heading, even when only its number changes from page to page.
        val dropped = edgeRows(all).filter {
            it.size < HEADING_SIZE * bodySize && (edgeKey(it) in repeated || PAGE_NUMBER.matches(it.text))
        }
        items = items.filter { item -> dropped.none { it === item } }
        val kept = items.filterIsInstance<Row>()
        setColumns(kept)

        val targets = titleRows(kept, pageTitles)
        var unplaced = pageTitles - targets.flatMap { it.second }.toSet()
        var first = true
        for (item in items) {
            if (item is PdfPicture) {
                val picture = PdfElement.Picture(item)
                if (rows.isNotEmpty()) waiting += picture else yield(picture) // don't cut the paragraph around it
                continue
            }
            val row = item as Row
            if (row.size < NOTE_SIZE * bodySize) {
                notes += row
                continue
            }
            val starting = targets.filter { it.first === row }.flatMap { it.second }
            val isHeading = isHeading(row) || (starting.isNotEmpty() && isTitleOnly(row, starting))
            if (rows.isNotEmpty() && (starting.isNotEmpty() || startsParagraph(row, isHeading, first))) close()
            if (rows.isEmpty()) {
                titles = unplaced
                unplaced = emptyList()
                heading = isHeading
            }
            titles = titles + starting
            if (first) row.startsPage = index
            rows += row
            first = false
        }
        if (unplaced.isNotEmpty()) {
            if (rows.isNotEmpty()) titles = titles + unplaced // one paragraph runs through the whole page
            else waitingTitles[index + 1] = (unplaced + waitingTitles[index + 1].orEmpty()).toMutableList()
        }
        if (rows.isEmpty()) close()
    }

    private fun isShown(picture: PdfPicture, page: PdfPage, hasText: Boolean): Boolean {
        val box = picture.box
        if (min(box.width, box.height) < MIN_PICTURE_POINTS || (mayBeLogo(picture, page) && place(picture) in logos)) return false
        // A page-sized picture under text is the scan the text was read from, or a background.
        return !(hasText && box.width * box.height > FULL_PAGE * page.width * page.height)
    }

    /** Give every row the edges of its column (the page has one or two). */
    private fun setColumns(rows: List<Row>) {
        if (rows.isEmpty()) return
        val left = rows.minOf { it.x0 }
        val right = rows.maxOf { it.x1 }
        val middle = (left + right) / 2
        val slack = 0.03f * (right - left)
        val sides = listOf(rows.filter { it.x1 <= middle + slack }, rows.filter { it.x0 >= middle - slack })
        val two = sides.all { it.size >= max(5f, 0.25f * rows.size) }
        val groups = if (two) sides + listOf(rows.filter { it.x1 > middle + slack && it.x0 < middle - slack }) else listOf(rows)
        for (group in groups.filter { it.isNotEmpty() }) {
            val edge = mostCommon(group.map { it.x0.roundToInt() }).toFloat()
            val end = group.map { it.x1 }.sorted()[(0.9 * (group.size - 1)).toInt()]
            for (row in group) {
                row.left = edge
                row.right = end
            }
        }
    }

    /** Rows where contents-list titles are printed. */
    private fun titleRows(rows: List<Row>, titles: List<PdfTitle>): List<Pair<Row, List<PdfTitle>>> = titles.mapNotNull { title ->
        val wanted = letters(title.title)
        rows.firstOrNull { row ->
            val text = letters(row.text)
            text.length >= 3 && wanted.isNotEmpty() && (text == wanted || (text.length >= 8 && wanted.startsWith(text)))
        }?.let { it to listOf(title) }
    }

    private fun isTitleOnly(row: Row, titles: List<PdfTitle>) =
        words(row.text) <= MAX_HEADING_WORDS && titles.any { letters(it.title).startsWith(letters(row.text)) }

    private fun isHeading(row: Row): Boolean {
        if (words(row.text) > MAX_HEADING_WORDS || letters(row.text).isEmpty()) return false
        if (row.size >= HEADING_SIZE * bodySize) return true
        val before = row.x0 - row.left
        val after = row.right - row.x1
        val centred = min(before, after) > 0.04f * row.width && abs(before - after) < 0.06f * row.width
        return centred && !ENDS_SENTENCE.containsMatchIn(row.text)
    }

    private fun startsParagraph(row: Row, isHeading: Boolean, first: Boolean): Boolean {
        val last = rows.last()
        if (isDropCap(last, row)) {
            heading = false
            return false
        }
        if (isHeading != heading) return true
        val moved = first || row.y0 < last.y0 // next page or column
        val gap = if (moved) 0f else row.y0 - last.y0
        if (isHeading) return moved || gap > 2 * max(pitch, row.size) || abs(row.size - last.size) > 1
        if (gap > 1.45f * pitch || BULLET.containsMatchIn(row.text)) return true
        val ended = ENDS_SENTENCE.containsMatchIn(last.text)
        val short = last.x1 < last.right - 0.12f * last.width
        // A hanging indent repeats on every line, a first-line indent doesn't.
        val indent = row.x0 - row.left
        val indented = indent > 0.6f * row.size && indent < 0.3f * row.width && (moved || row.x0 - last.x0 > 0.5f * row.size)
        return ended && (short || indented)
    }

    private fun isDropCap(last: Row, row: Row) =
        last.text.length == 1 && last.text[0].isLetter() && last.size > 1.5f * row.size && row.y0 < last.y1 - row.size

    /** Finish the current paragraph, then release the pictures and notes that waited for it. */
    private suspend fun SequenceScope<PdfElement>.close() {
        if (rows.isNotEmpty()) {
            // Where a page starts in the middle of a paragraph is where the rows before it end.
            val pages = rows.withIndex().filter { it.value.startsPage >= 0 }
                .associate { (i, row) -> row.startsPage to if (i == 0) 0 else join(rows.take(i)).length + 1 }
            yield(PdfElement.Text(join(rows), heading, titles, pages))
        }
        yieldAll(waiting)
        if (notes.isNotEmpty()) yield(PdfElement.Text(join(notes), false))
        rows = mutableListOf()
        waiting = mutableListOf()
        notes = mutableListOf()
        titles = emptyList()
    }

    private fun join(rows: List<Row>): String {
        var text = rows[0].text
        var rest = rows.drop(1)
        if (rest.isNotEmpty() && isDropCap(rows[0], rest[0])) {
            text += rest[0].text
            rest = rest.drop(1)
        }
        for (row in rest) {
            text = when {
                // A word split over two lines.
                SPLIT_WORD.containsMatchIn(text) && row.text.firstOrNull()?.isLowerCase() == true -> text.dropLast(1) + row.text
                ENDS_JAPANESE.containsMatchIn(text) -> text + row.text
                else -> "$text ${row.text}"
            }
        }
        return text
    }
}
