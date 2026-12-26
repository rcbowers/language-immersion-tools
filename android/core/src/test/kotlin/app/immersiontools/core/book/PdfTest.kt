package app.immersiontools.core.book

import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertTrue

class PdfTest {
    private class Source(val pages: List<PdfPage>, override val contents: List<PdfTitle> = emptyList()) : PdfSource {
        override val pageCount get() = pages.size
        override fun page(index: Int) = pages[index]
        override fun close() = Unit
    }

    private fun line(text: String, y: Int, x: Float = 50f, end: Float = 350f, size: Float = 11f) =
        PdfText(listOf(PdfLine(text, Box(x, y.toFloat(), end, y + size), size)))

    private fun page(vararg items: PdfItem) = PdfPage(400f, 600f, items.toList())
    private fun read(source: Source) = readPdf(source, "nombre", { PictureBlock("p", it.size, 1) })
    private fun Book.texts() = blocks.map { (it as? TextBlock)?.text ?: "[picture]" }

    @Test
    fun `lines become paragraphs, across pages and without page furniture`() {
        fun full(n: Int, vararg lines: PdfItem) = page(line("El libro $n", 20), *lines, line("$n", 570, 195f, 205f))
        val picture = PdfPicture(Box(50f, 300f, 350f, 500f)) { ByteArray(7) }
        val book = read(Source(listOf(
            full(1, line("Capítulo uno", 60, end = 200f, size = 18f), line("La primera línea sigue has-", 100), line("ta aquí y no", 114), picture),
            full(2, line("termina hasta esta página.", 60, end = 200f), line("Otro párrafo empieza aquí", 74), line("y sigue en otra línea", 88), line("y acaba.", 102, end = 120f), line("Y otro más.", 116, end = 150f)),
            full(3, line("Fin de la historia de hoy.", 60)),
        )))
        assertEquals(listOf("Capítulo uno", "La primera línea sigue hasta aquí y no termina hasta esta página.", "[picture]",
            "Otro párrafo empieza aquí y sigue en otra línea y acaba.", "Y otro más.", "Fin de la historia de hoy."), book.texts())
        assertEquals(listOf(ContentsEntry("Capítulo uno", 0)), book.contents)
        // The second page starts in the middle of a paragraph.
        assertEquals(listOf(Position(0), Position(1, book.texts()[1].indexOf("termina")), Position(5)), book.pages)
    }

    @Test
    fun `the contents list points at its headings`() {
        val body = List(30) { line("Una línea bastante larga para que ocupe toda la columna número y siga", 80 + it * 14) }.toTypedArray()
        val source = Source(listOf(page(line("Parte A", 60, end = 100f), *body), page(line("Parte B", 60, end = 100f), *body)),
            listOf(PdfTitle("Parte A", 0, 0), PdfTitle("Parte B", 1, 1)))
        val book = read(source)
        assertEquals(listOf("Parte A", "Parte B"), book.contents.map { (book.blocks[it.block] as TextBlock).text })
        assertEquals(listOf(0, book.contents[1].block), book.sections)
    }

    @Test
    fun `a scan has no text`() {
        assertFailsWith<BookException> { read(Source(listOf(page(PdfPicture(Box(0f, 0f, 400f, 600f)) { ByteArray(1) })))) }
    }

    /** Real books, if BOOKS names a folder with *.epub, and *.json: pages from PyMuPDF and the desktop's paragraphs. */
    @Test
    fun `real books`() {
        val folder = File(System.getProperty("books") ?: return)
        for (file in folder.listFiles()!!.filter { it.extension == "epub" }) {
            val start = System.nanoTime()
            val book = readEpub(file, file.name, { null })
            println("${file.name}: ${book.title}, ${book.blocks.size} blocks, ${book.sections.size} sections, ${book.length} chars, ${(System.nanoTime() - start) / 1_000_000} ms")
            println(book.contents.take(12).joinToString("\n") { "   ${it.depth} ${it.title} -> ${book.texts()[it.block].take(40)}" })
            println(book.texts().drop(book.blocks.size / 2).take(5).joinToString("\n") { "   | ${it.take(110)}" })
        }
        for (file in folder.listFiles()!!.filter { it.extension == "json" }) {
            val json = JSONObject(file.readText())
            fun JSONArray.box() = Box(getDouble(0).toFloat(), getDouble(1).toFloat(), getDouble(2).toFloat(), getDouble(3).toFloat())
            val pages = json.getJSONArray("pages").map { it as JSONObject }.map { page ->
                PdfPage(page.getDouble("w").toFloat(), page.getDouble("h").toFloat(), page.getJSONArray("items").map { it as JSONObject }.map { item ->
                    if (item.has("lines")) PdfText(item.getJSONArray("lines").map { it as JSONArray }.map { PdfLine(it.getString(0), it.getJSONArray(1).box(), it.getDouble(2).toFloat(), it.getBoolean(3)) })
                    else PdfPicture(item.getJSONArray("box").box()) { null }
                })
            }
            val contents = json.getJSONArray("toc").map { it as JSONArray }.map { PdfTitle(it.getString(1), it.getInt(2) - 1, it.getInt(0) - 1) }
            val ours = PdfReader(Source(pages, contents)) {}.elements().filterIsInstance<PdfElement.Text>().map { (if (it.heading) "# " else "") + it.text }.toList()
            val desktop = json.getJSONArray("elements").map { it as String }
            val missing = desktop - ours.toSet()
            println("${file.name}: ${ours.size} paragraphs, desktop ${desktop.size}, ${missing.size} different")
            missing.take(8).forEach { println("   desktop: ${it.take(150)}") }
            (ours - desktop.toSet()).take(8).forEach { println("   here:    ${it.take(150)}") }
            assertTrue(missing.size <= desktop.size / 100, "too different from the desktop app")
        }
    }
}
