package app.immersiontools.core.book

import app.immersiontools.core.isUnspaced
import app.immersiontools.core.Span
import java.io.DataInputStream
import java.io.DataOutputStream
import java.io.File
import java.io.IOException

enum class TextKind { PARAGRAPH, HEADING, QUOTE, MARK }

enum class Emphasis { ITALIC, BOLD }

data class Emphasised(val span: Span, val emphasis: Emphasis)

/** One paragraph, heading or picture. */
sealed interface Block {
    /** How far it counts in the reading position. */
    val length: Int
}

/** [text] has no line breaks other than those that belong to it, as in a poem. */
data class TextBlock(val text: String, val kind: TextKind = TextKind.PARAGRAPH, val styles: List<Emphasised> = emptyList()) : Block {
    override val length get() = text.length
}

/** A picture, stored under [name]. */
data class PictureBlock(val name: String, val width: Int, val height: Int) : Block {
    override val length get() = 1
}

/** A line of the contents list, and the block it leads to. */
data class ContentsEntry(val title: String, val block: Int, val depth: Int = 0)

/** A place in the text that doesn't depend on how it is laid out. */
data class Position(val block: Int, val offset: Int = 0) : Comparable<Position> {
    override fun compareTo(other: Position) = compareValuesBy(this, other, { it.block }, { it.offset })
}

/**
 * The text of a book. [sections] are the blocks that start a new page: chapters, mostly. [pages] is where
 * each page of a PDF starts; it is empty for books without pages of their own.
 */
class Book(
    val title: String, val blocks: List<Block>, val contents: List<ContentsEntry>, sections: List<Int>, val language: String? = null,
    val pages: List<Position> = emptyList(),
) {
    val sections: List<Int> = (listOf(0) + sections).filter { it == 0 || it in blocks.indices }.distinct().sorted()
    private val starts = IntArray(blocks.size + 1).also { for (i in blocks.indices) it[i + 1] = it[i] + blocks[i].length }
    val length get() = starts.last()

    fun sectionOf(block: Int) = sections.indexOfLast { it <= block }.coerceAtLeast(0)
    fun blocksOf(section: Int) = sections[section] until (sections.getOrNull(section + 1) ?: blocks.size)

    /** Characters before [position]. */
    fun distance(position: Position) = (starts[position.block.coerceIn(blocks.indices)] + position.offset).coerceIn(0, length)

    fun positionAt(distance: Int): Position {
        val at = distance.coerceIn(0, maxOf(0, length - 1))
        val found = starts.binarySearch(at)
        // Of several blocks that start here, the last one is the one with text.
        var block = if (found >= 0) found else -found - 2
        while (block + 1 < blocks.size && starts[block + 1] <= at) block++
        return Position(block.coerceIn(blocks.indices), at - starts[block])
    }

    fun progress(position: Position) = if (length == 0) 0f else distance(position).toFloat() / length

    /** About a printed page, for books without pages. Unlike the pages on the screen, it doesn't depend on the text size. */
    private val pageLength = if (language != null && isUnspaced(language.take(2))) 600 else 1800
    val pageCount = if (pages.isNotEmpty()) pages.size else maxOf(1, (length + pageLength - 1) / pageLength)

    /** The number of the page [position] is on; the first is 1. */
    fun pageAt(position: Position): Int {
        val page = if (pages.isEmpty()) distance(position) / pageLength + 1 else pages.indexOfLast { it <= position } + 1
        return page.coerceIn(1, pageCount)
    }

    /** The pages on a screen from [start] until [end]. One that goes on after it counts only if the screen starts with it. */
    fun pagesBetween(start: Position, end: Position): IntRange {
        val first = pageAt(start)
        val last = if (end.block >= blocks.size) pageCount else pageAt(end) - 1
        return first..maxOf(first, last)
    }

    fun startOf(page: Int): Position {
        val index = page.coerceIn(1, pageCount) - 1
        return if (pages.isEmpty()) positionAt(index * pageLength) else pages[index]
    }

    /** The contents entry [block] is under. */
    fun chapterAt(block: Int): ContentsEntry? = contents.filter { it.block <= block }.maxByOrNull { it.block }
}

/** A problem to show as it is. */
class BookException(message: String) : IOException(message)

/** Keeps a picture and says how large it is; null if it can't be shown. */
fun interface PictureStore {
    fun save(data: ByteArray): PictureBlock?
}

/** A parsed book on disk, so that opening it again is quick. */
object BookFile {
    /** Raise when books should be parsed again. */
    private const val VERSION = 2

    fun write(book: Book, file: File) = DataOutputStream(file.outputStream().buffered()).use { out ->
        fun text(value: String) = value.toByteArray().let { out.writeInt(it.size); out.write(it) }
        out.writeInt(VERSION)
        text(book.title)
        text(book.language.orEmpty())
        out.writeInt(book.blocks.size)
        for (block in book.blocks) when (block) {
            is TextBlock -> {
                out.writeByte(block.kind.ordinal)
                text(block.text)
                out.writeInt(block.styles.size)
                for (style in block.styles) {
                    out.writeInt(style.span.start)
                    out.writeInt(style.span.end)
                    out.writeByte(style.emphasis.ordinal)
                }
            }
            is PictureBlock -> {
                out.writeByte(PICTURE)
                text(block.name)
                out.writeInt(block.width)
                out.writeInt(block.height)
            }
        }
        out.writeInt(book.contents.size)
        for (entry in book.contents) {
            text(entry.title)
            out.writeInt(entry.block)
            out.writeInt(entry.depth)
        }
        out.writeInt(book.sections.size)
        book.sections.forEach(out::writeInt)
        out.writeInt(book.pages.size)
        for (page in book.pages) {
            out.writeInt(page.block)
            out.writeInt(page.offset)
        }
    }

    /** The book, or null if it has to be parsed again. */
    fun read(file: File): Book? = try {
        DataInputStream(file.inputStream().buffered()).use { input ->
            fun text() = String(ByteArray(input.readInt()).also(input::readFully))
            if (input.readInt() != VERSION) return null
            val title = text()
            val language = text().ifEmpty { null }
            val blocks = List(input.readInt()) {
                when (val kind = input.readByte().toInt()) {
                    PICTURE -> PictureBlock(text(), input.readInt(), input.readInt())
                    else -> TextBlock(text(), TextKind.entries[kind], List(input.readInt()) {
                        Emphasised(Span(input.readInt(), input.readInt()), Emphasis.entries[input.readByte().toInt()])
                    })
                }
            }
            val contents = List(input.readInt()) { ContentsEntry(text(), input.readInt(), input.readInt()) }
            val sections = List(input.readInt()) { input.readInt() }
            Book(title, blocks, contents, sections, language, List(input.readInt()) { Position(input.readInt(), input.readInt()) })
        }
    } catch (_: IOException) {
        null
    }

    private const val PICTURE = 100
}
