package app.immersiontools.core.words

import app.immersiontools.core.WordForms
import app.immersiontools.core.book.Book
import app.immersiontools.core.book.TextBlock
import java.io.File
import java.util.concurrent.CancellationException
import kotlin.io.path.createTempDirectory
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertNull
import kotlin.test.assertTrue

class WordFilesTest {
    private val folder = createTempDirectory().toFile()
    private val forms = WordForms.of("es")!!
    private val book = Book("x", listOf("La casa grande.", "Vi a Marta en el mar.", "Las casas y los perros.", "Hola.").map { TextBlock(it) }, emptyList(), emptyList())

    @Test
    fun `a stopped count goes on where it was and ends the same`() {
        val whole = countBook(book, "es", forms, CountFile(File(folder, "a"))) { _, _ -> }
        val file = CountFile(File(folder, "b"))
        var time = 0L
        val read = mutableListOf<Int>()
        assertFailsWith<CancellationException> {
            countBook(book, "es", forms, file, { time += 2_000; time }) { done, _ -> read += done; if (done == 2) throw CancellationException() }
        }
        assertEquals(2 to false, file.read()!!.run { done to finished })
        val rest = countBook(book, "es", forms, file) { done, _ -> read += done }
        assertEquals(listOf(0, 1, 2, 2, 3, 4), read)
        assertEquals(whole.words, rest.words)
        assertEquals(whole.words, file.read()!!.words)
        assertTrue(file.read()!!.finished)
        // In another language it starts again.
        assertEquals("fr", countBook(book, "fr", forms, file) { _, _ -> }.language)
    }

    @Test
    fun `damaged files are not used`() {
        val file = File(folder, "c").apply { writeText("1\tes\t3") }
        assertNull(CountFile(file).read()); assertNull(CardFile(file).read()); assertNull(CountFile(File(folder, "none")).read())
        assertEquals(emptyMap(), MarkFile(file).read())
        assertTrue(File(folder, "c.damaged").exists())
    }

    @Test
    fun `marks and cards are kept, and marks move between devices`() {
        val marks = mapOf("casa" to WordState.KNOWN, "marta" to WordState.IGNORED, "mar" to WordState.LEARNING)
        val file = MarkFile(File(folder, "marks.json"))
        file.write(mapOf("es" to marks))
        assertEquals(mapOf("es" to marks), file.read())
        assertEquals(marks, readMarks(marksText(marks), "es", forms))
        assertEquals(mapOf("casa" to WordState.KNOWN, "hablar" to WordState.KNOWN), readMarks("casas\nhablaron;x\n1984\n", "es", forms))
        val cards = CardWords(mapOf("casa" to CardLevel.MATURE), mapOf("casa" to CardLevel.ANY, "el" to CardLevel.REVIEWED), 2)
        CardFile(File(folder, "cards")).run { write(CardFile.Saved("Español\tFront", 5, cards)); assertEquals(cards, read()!!.cards); assertEquals("Español\tFront", read()!!.key) }
    }

    @Test
    fun `cards are read from AnkiDroid with their level`() {
        val searches = mutableListOf<String>()
        val source = object : NoteSource {
            override fun ids(search: String): Set<Long> { searches += search; return if ("ivl" in search) setOf(1) else if ("is:new" in search) setOf(1, 2) else setOf(1, 2, 3) }
            override fun notes(search: String, each: (Long, Long, List<String>) -> Unit) {
                each(1, 7, listOf("x", "Voy a [casa]")); each(2, 7, listOf("x", "El [mar]")); each(3, 8, listOf("[perro]"))
            }
            override fun fieldNames(noteType: Long) = if (noteType == 7L) listOf("Id", "Front") else listOf("Text")
        }
        val cards = readCardWords(source, deckQuery("Mi_mazo", listOf("Mi_mazo::ja", "Otro")), "Front", "es", forms) { _, _ -> }
        assertEquals(mapOf("casa" to CardLevel.MATURE, "mar" to CardLevel.REVIEWED, "perro" to CardLevel.ANY), cards.targets)
        assertEquals(CardLevel.MATURE, cards.sentences["ir"])
        assertEquals("\"deck:Mi\\_mazo\" -\"deck:Mi\\_mazo::ja\"", searches.first())
    }
}
