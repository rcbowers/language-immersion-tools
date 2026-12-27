package app.immersiontools.core.book

import app.immersiontools.core.Span
import java.io.File
import java.nio.file.Files
import java.util.zip.ZipEntry
import java.util.zip.ZipOutputStream
import kotlin.test.AfterTest
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertNull
import kotlin.test.assertTrue

class BookTest {
    private val folder = Files.createTempDirectory("books").toFile()
    private val pictures = PictureStore { PictureBlock("p${it.size}", 100, 50) }

    @AfterTest
    fun cleanUp() { folder.deleteRecursively() }

    private fun epub(vararg chapters: String, extra: Map<String, String> = emptyMap(), language: String = "es") = File(folder, "b.epub").also { file ->
        ZipOutputStream(file.outputStream()).use { zip ->
            fun put(name: String, text: String) { zip.putNextEntry(ZipEntry(name)); zip.write(text.toByteArray()) }
            put("META-INF/container.xml", """<container><rootfiles><rootfile full-path="OPS/c.opf"/></rootfiles></container>""")
            val items = chapters.indices.joinToString("") { """<item id="c$it" href="text/c%20$it.xhtml"/>""" }
            put("OPS/c.opf", """<?xml version="1.0"?><package xmlns:dc="d"><metadata><dc:title>El libro</dc:title><dc:language>$language</dc:language></metadata>
                <manifest>$items<item id="n" href="nav.xhtml" properties="nav"/></manifest>
                <spine>${chapters.indices.joinToString("") { """<itemref idref="c$it"/>""" }}</spine></package>""")
            chapters.forEachIndexed { i, body -> put("OPS/text/c $i.xhtml", """<?xml version="1.0"?><html><head><title>x</title></head><body>$body</body></html>""") }
            put("OPS/nav.xhtml", """<html><body><nav epub:type="toc"><ol><li><a href="text/c%200.xhtml">Uno</a><ol><li><a href="text/c%200.xhtml#b">Parte</a></li></ol></li>
                <li><a href="text/c%201.xhtml">Dos</a></li></ol></nav></body></html>""")
            put("OPS/img.png", "abc")
            for ((name, text) in extra) put(name, text)
        }
    }

    private fun Book.texts() = blocks.map { (it as? TextBlock)?.text ?: "[picture]" }

    @Test
    fun `an epub becomes paragraphs, headings, pictures and contents`() {
        val book = readEpub(epub(
            """<h1>Uno</h1><div><p>Era  una
               <i>noche</i> os&shy;cura.</p><p id="b">Verso uno<br/>verso dos</p><img src="../img.png"/></div><script>no</script>""",
            "<div>Suelto<p>Dentro</p>Después</div><hr/><ul><li>Pan</li></ul><blockquote><p>Cita</p></blockquote><p>* * *</p>",
        ), "nombre", pictures)
        assertEquals("El libro", book.title)
        assertEquals("es", book.language)
        assertEquals(listOf("Uno", "Era una noche oscura.", "Verso uno\nverso dos", "[picture]", "Suelto", "Dentro", "Después", "· · ·", "• Pan", "Cita", "* * *"), book.texts())
        assertEquals(listOf(Emphasised(Span(8, 13), Emphasis.ITALIC)), (book.blocks[1] as TextBlock).styles)
        assertEquals(listOf(TextKind.HEADING, TextKind.QUOTE, TextKind.MARK), listOf(0, 9, 10).map { (book.blocks[it] as TextBlock).kind })
        assertEquals(listOf(ContentsEntry("Uno", 0), ContentsEntry("Parte", 2, 1), ContentsEntry("Dos", 4)), book.contents)
        assertEquals(listOf(0, 4), book.sections)
        assertEquals("Parte", book.chapterAt(3)?.title)
    }

    @Test
    fun `a spaced copy has whole sentences`() {
        val sentence = """<table class="spaced-sentence"><tr><td><p>Vio el mar,</p><p class="spaced-step">y calló.</p></td></tr></table>"""
        assertEquals(listOf("Vio el mar,\ny calló.", "· · ·"), readEpub(epub("$sentence<p class=\"spaced-mark\">· · ·</p>"), "", pictures).texts())
    }

    @Test
    fun `books that can't be read say why`() {
        val locked = """<encryption><enc:CipherReference URI="OPS/text/c 0.xhtml"/></encryption>"""
        assertTrue("DRM" in assertFailsWith<BookException> { readEpub(epub("<p>a</p>", extra = mapOf("META-INF/encryption.xml" to locked)), "", pictures) }.message!!)
        val font = locked.replace("text/c 0.xhtml", "f.otf")
        assertEquals(listOf("a"), readEpub(epub("<p>a</p>", extra = mapOf("META-INF/encryption.xml" to font)), "", pictures).texts())
        assertFailsWith<BookException> { readEpub(epub("<p> </p>"), "", pictures) }
        assertFailsWith<BookException> { readEpub(File(folder, "x").apply { writeText("hola") }, "", pictures) }
    }

    @Test
    fun `positions and saved books survive`() {
        val book = Book("T", listOf(TextBlock("abcde", TextKind.HEADING, listOf(Emphasised(Span(1, 2), Emphasis.BOLD))), PictureBlock("p", 3, 4), TextBlock("fgh")),
            listOf(ContentsEntry("c", 2, 1)), listOf(2), "es", listOf(Position(0), Position(0, 3), Position(2, 1)))
        for (at in 0 until 9) assertEquals(at, book.distance(book.positionAt(at)))
        assertEquals(Position(1, 0), book.positionAt(5))
        assertEquals(Position(2, 2), book.positionAt(99))
        val file = File(folder, "book")
        BookFile.write(book, file)
        val read = BookFile.read(file)!!
        assertEquals(listOf(book.blocks, book.contents, book.sections, book.title, book.language, book.pages), listOf(read.blocks, read.contents, read.sections, read.title, read.language, read.pages))
        file.writeBytes(file.readBytes().copyOf(20))
        assertNull(BookFile.read(file))
    }

    @Test
    fun `pages are the book's own, or estimated`() {
        val text = List(4) { TextBlock("x".repeat(1000)) }
        val own = Book("", text, emptyList(), emptyList(), pages = listOf(Position(0), Position(1, 500), Position(1, 500), Position(3)))
        assertEquals(4, own.pageCount)
        assertEquals(listOf(1, 1, 3, 4), listOf(Position(0), Position(1, 499), Position(1, 500), Position(3, 9)).map(own::pageAt))
        assertEquals(listOf(Position(0), Position(1, 500), Position(3)), listOf(0, 2, 99).map(own::startOf))
        val estimated = Book("", text, emptyList(), emptyList())
        assertEquals(3, estimated.pageCount)
        for (page in 1..3) assertEquals(page, estimated.pageAt(estimated.startOf(page)))
        assertEquals(3, estimated.pageAt(Position(3, 999)))
    }

    @Test
    fun `search ignores capitals and accents`() {
        val book = Book("", listOf(TextBlock("El NÁUFRAGO y\notro naufrago."), PictureBlock("p", 1, 1), TextBlock("Más. " + "palabra ".repeat(40) + "náufrago " + "final ".repeat(40))), emptyList(), emptyList())
        val (found, more) = search(book, " naufrágo ")
        assertEquals(false, more)
        assertEquals(listOf(0, 0, 2), found.map { it.block })
        for (match in found) {
            val text = (book.blocks[match.block] as TextBlock).text
            assertEquals("naufrago", match.excerpt.substring(match.inExcerpt.start, match.inExcerpt.end).lowercase().replace('á', 'a'))
            assertEquals(text.substring(match.span.start, match.span.end), match.excerpt.substring(match.inExcerpt.start, match.inExcerpt.end))
        }
        assertEquals("El NÁUFRAGO y otro naufrago.", found[0].excerpt)
        assertTrue(found[2].excerpt.startsWith("…palabra") && found[2].excerpt.endsWith("final…"), found[2].excerpt)
        assertEquals(1, search(book, "y otro").found.size) // across a line break
        assertTrue(search(book, "naufrago", limit = 2).more)
        assertEquals(0, search(book, "  ").found.size)
    }

    @Test
    fun `the library remembers books and drops unfinished ones`() {
        val library = Library(File(folder, "library"))
        assertEquals(emptyList(), library.books())
        val old = BookInfo(library.create(), "Año", "a.pdf", "es", 12, 0.5f, 1)
        val new = old.copy(id = library.create(), opened = 2)
        library.create()
        library.save(old); library.save(new)
        library.removeUnfinished()
        assertEquals(listOf(new, old), library.books())
        assertEquals(2, File(folder, "library").list()!!.size)
        library.remove(new.id); library.save(new)
        assertEquals(listOf(old), library.books())
    }

    // ---- pages --------------------------------------------------------------------
    private fun lines(count: Int, before: Float = 5f, heading: Boolean = false) =
        LaidBlock(List(count) { LaidLine(it * 10f, it * 10f + 10, it * 4) }, before, heading)

    @Test
    fun `pages are filled without losing or repeating lines`() {
        val blocks = listOf(lines(3), lines(12), lines(1))
        val pages = paginate(0..2, 50f) { blocks[it] }
        assertEquals(blocks.flatMapIndexed { b, block -> block.lines.indices.map { b to it } },
            pages.flatMap { page -> page.slices.flatMap { s -> (s.first until s.last).map { s.block to it } } })
        assertTrue(pages.all { it.slices.last().bottom <= 50 && it.slices.first().top == 0f })
        assertEquals(pages.drop(1).map { it.start }, pages.dropLast(1).map { it.end })
        assertEquals(Position(3), pages.last().end)
        assertEquals(35f, pages[0].slices[1].top)
    }

    @Test
    fun `headings stay with their text, and what is too tall is not lost`() {
        val blocks = listOf(lines(3), lines(1, heading = true), lines(1, heading = true), lines(2))
        val pages = paginate(0..3, 65f) { blocks[it] }
        assertEquals(listOf(listOf(0), listOf(1, 2, 3)), pages.map { page -> page.slices.map { it.block } })
        assertEquals(listOf(0f, 15f, 30f), pages[1].slices.map { it.top })
        val tall = LaidBlock(listOf(LaidLine(0f, 90f, 0)), 0f)
        assertEquals(3, paginate(0..2, 50f) { if (it == 1) tall else lines(1) }.size)
    }

    @Test
    fun `the pages on a screen`() {
        val book = Book("b", List(5) { TextBlock("x".repeat(100)) }, emptyList(), emptyList(), pages = List(5) { Position(it) })
        assertEquals(2..2, book.pagesBetween(Position(1), Position(1, 50))) // the first part of page 2
        assertEquals(2..2, book.pagesBetween(Position(1, 50), Position(2, 50))) // page 3 goes on after it
        assertEquals(2..3, book.pagesBetween(Position(1, 50), Position(3)))
        assertEquals(4..5, book.pagesBetween(Position(3, 10), Position(5))) // the end of the book
    }
}
