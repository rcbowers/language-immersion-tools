package app.immersiontools

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.TextLayoutResult
import androidx.compose.ui.text.TextMeasurer
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.intl.LocaleList
import androidx.compose.ui.text.style.Hyphens
import androidx.compose.ui.text.style.LineBreak
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextIndent
import androidx.compose.ui.unit.Constraints
import androidx.compose.ui.unit.Density
import androidx.compose.ui.unit.LayoutDirection
import androidx.compose.ui.unit.em
import androidx.compose.ui.unit.sp
import app.immersiontools.core.isUnspaced
import app.immersiontools.core.book.Book
import app.immersiontools.core.book.Emphasis
import app.immersiontools.core.book.LaidBlock
import app.immersiontools.core.book.LaidLine
import app.immersiontools.core.book.Page
import app.immersiontools.core.book.PictureBlock
import app.immersiontools.core.book.Position
import app.immersiontools.core.book.TextBlock
import app.immersiontools.core.book.TextKind
import app.immersiontools.core.book.paginate
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlin.math.min

/** A page and the ones beside it; those are null at the ends of the book, or while they are being laid out. */
data class Spread(val previous: Page?, val current: Page?, val next: Page?)

/** A paragraph as drawn. Android says where characters are without the spaces it widens to justify a line; this adds them. */
class LaidText(val result: TextLayoutResult, private val hyphen: Float) {
    private val text = result.layoutInput.text.text
    private val justified = result.layoutInput.style.textAlign == TextAlign.Justify
    private val widened = mutableMapOf<Int, Float>()

    /** How much wider each space of a line is drawn. */
    private fun extra(line: Int): Float = if (!justified || line == result.lineCount - 1) 0f else widened.getOrPut(line) {
        val start = result.getLineStart(line)
        val end = result.getLineEnd(line, visibleEnd = true)
        val spaces = (start until end).count { text[it] == ' ' }
        // The last line of a verse isn't justified.
        if (spaces == 0 || text.getOrNull(result.getLineEnd(line) - 1) == '\n') return@getOrPut 0f
        val split = !text[end - 1].isWhitespace() && text[end - 1].isLetter() && text.getOrNull(end)?.isLetter() == true
        val natural = result.getBoundingBox(end - 1).right + if (split) hyphen else 0f
        ((result.size.width - natural) / spaces).coerceAtLeast(0f)
    }

    /** The box of a character, as high as its line. */
    fun box(character: Int): Rect {
        val line = result.getLineForOffset(character)
        val box = result.getBoundingBox(character)
        val extra = extra(line)
        val before = if (extra == 0f) 0f else extra * (result.getLineStart(line) until character).count { text[it] == ' ' }
        val after = if (extra != 0f && text[character] == ' ') extra else 0f
        return Rect(box.left + before, result.getLineTop(line), box.right + before + after, result.getLineBottom(line))
    }

    /** The character at a point, or the nearest one on its line. */
    fun characterAt(x: Float, y: Float): Int? {
        val line = result.getLineForVerticalPosition(y)
        val characters = result.getLineStart(line) until result.getLineEnd(line, visibleEnd = true)
        return characters.minByOrNull { box(it).run { maxOf(left - x, x - right, 0f) } }
    }

    /** The parts of lines from [start] until [end]. */
    fun boxes(start: Int, end: Int): List<Rect> = (result.getLineForOffset(start)..result.getLineForOffset(end - 1)).mapNotNull { line ->
        val from = maxOf(start, result.getLineStart(line))
        val to = minOf(end, result.getLineEnd(line, visibleEnd = true))
        if (from < to) box(from).run { Rect(left, top, box(to - 1).right, bottom) } else null
    }
}

/** [book] on pages of [width] by [height]. Chapters are laid out when they are needed. */
class BookLayout(
    val book: Book,
    private val look: ReadingLook,
    private val language: String,
    val width: Int,
    val height: Int,
    private val density: Density,
    private val fonts: FontFamily.Resolver,
) {
    private val sections = mutableMapOf<Int, List<Page>>()
    private var laidOut by mutableIntStateOf(0) // makes what reads [sections] look again
    private val measurer = TextMeasurer(fonts, density, LayoutDirection.Ltr, 0)
    private val recent = object : LinkedHashMap<Int, LaidText>(16, 0.75f, true) {
        override fun removeEldestEntry(eldest: Map.Entry<Int, LaidText>) = size > 40
    }

    suspend fun prepare(section: Int) {
        if (section !in book.sections.indices || section in sections) return
        val pages = withContext(Dispatchers.Default) {
            val measurer = TextMeasurer(fonts, density, LayoutDirection.Ltr, 0) // they can't be shared between threads
            paginate(book.blocksOf(section), height.toFloat()) { lay(it, measurer) }
        }
        sections[section] = pages
        laidOut++
    }

    fun around(position: Position): Spread {
        laidOut
        val section = book.sectionOf(position.block)
        val pages = sections[section] ?: return Spread(null, null, null)
        val index = pages.indexOfLast { it.start <= position }.coerceAtLeast(0)
        return Spread(
            pages.getOrNull(index - 1) ?: sections[section - 1]?.lastOrNull(),
            pages.getOrNull(index),
            pages.getOrNull(index + 1) ?: sections[section + 1]?.firstOrNull(),
        )
    }

    /** A paragraph, for drawing and finding words. Only for the main thread. */
    fun text(block: Int): LaidText = recent.getOrPut(block) { LaidText(measure(book.blocks[block] as TextBlock, measurer), hyphen) }

    private val hyphen by lazy { measurer.measure("-", style(TextKind.PARAGRAPH)).size.width.toFloat() }

    /** The size a picture is shown at. */
    fun size(picture: PictureBlock): Pair<Float, Float> {
        // Small ones aren't blown up to the page.
        val scale = min(density.density, min(width.toFloat() / picture.width, height.toFloat() / picture.height))
        return picture.width * scale to picture.height * scale
    }

    private fun lay(index: Int, measurer: TextMeasurer): LaidBlock {
        val gap = with(density) { look.textSize.sp.toPx() }
        return when (val block = book.blocks[index]) {
            is PictureBlock -> LaidBlock(listOf(LaidLine(0f, size(block).second, 0)), gap)
            is TextBlock -> {
                val text = measure(block, measurer)
                val lines = List(text.lineCount) { LaidLine(text.getLineTop(it), text.getLineBottom(it), text.getLineStart(it)) }
                LaidBlock(lines, gap * if (block.kind == TextKind.HEADING) 1.4f else 0.7f, block.kind == TextKind.HEADING)
            }
        }
    }

    private fun measure(block: TextBlock, measurer: TextMeasurer) =
        measurer.measure(styled(block), style(block.kind), constraints = Constraints.fixedWidth(width))

    private fun styled(block: TextBlock): AnnotatedString = buildAnnotatedString {
        append(block.text)
        for ((span, emphasis) in block.styles) {
            val style = if (emphasis == Emphasis.ITALIC) SpanStyle(fontStyle = FontStyle.Italic) else SpanStyle(fontWeight = FontWeight.Bold)
            addStyle(style, span.start, span.end)
        }
    }

    private fun style(kind: TextKind): TextStyle {
        val heading = kind == TextKind.HEADING
        val size = look.textSize * if (heading) 1.3f else 1f
        return TextStyle(
            fontSize = size.sp,
            lineHeight = (size * if (heading) 1.3f else look.spacing.lines).sp,
            fontFamily = if (look.serif) FontFamily.Serif else Inter,
            fontWeight = if (heading) FontWeight.SemiBold else FontWeight.Normal,
            textAlign = when {
                kind == TextKind.MARK -> TextAlign.Center
                heading || isUnspaced(language) -> TextAlign.Start
                else -> TextAlign.Justify
            },
            hyphens = if (heading) Hyphens.None else Hyphens.Auto,
            lineBreak = if (heading) LineBreak.Heading else LineBreak.Paragraph,
            localeList = LocaleList(language),
            textIndent = if (kind == TextKind.QUOTE) TextIndent(1.5.em, 1.5.em) else null,
        )
    }
}
