package app.immersiontools

import android.app.Application
import android.graphics.Bitmap
import android.net.Uri
import android.os.Looper
import androidx.activity.ComponentActivity
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.assertIsNotEnabled
import androidx.compose.ui.test.hasSetTextAction
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.compose.ui.test.onNodeWithContentDescription
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.onRoot
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performTextReplacement
import androidx.compose.ui.test.performTouchInput
import androidx.compose.ui.test.swipeLeft
import app.immersiontools.core.AddResult
import app.immersiontools.core.CardTarget
import app.immersiontools.core.Fix
import app.immersiontools.core.JAPANESE
import app.immersiontools.core.MiningCard
import app.immersiontools.core.PageText
import app.immersiontools.core.Translator
import app.immersiontools.core.book.Box
import app.immersiontools.core.book.PdfLine
import app.immersiontools.core.book.PdfPage
import app.immersiontools.core.book.PdfSource
import app.immersiontools.core.book.PdfText
import app.immersiontools.core.book.PdfTitle
import app.immersiontools.core.book.SpeechException
import app.immersiontools.core.book.Stage
import app.immersiontools.core.book.TextBlock
import com.github.takahirom.roborazzi.captureRoboImage
import com.github.takahirom.roborazzi.captureScreenRoboImage
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.RuntimeEnvironment
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import java.io.ByteArrayOutputStream
import java.io.File
import java.util.zip.ZipEntry
import java.util.zip.ZipOutputStream

private const val IMAGES = "build/outputs/screens"

/** Reads books in the real app. Pictures land in [IMAGES]. */
@RunWith(RobolectricTestRunner::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(sdk = [36], qualifiers = "w411dp-h891dp-420dpi")
class ReaderScreensTest {
    @get:Rule
    val ui = createAndroidComposeRule<ComponentActivity>()

    private val phone = FakePhone()
    private lateinit var model: MinerViewModel
    private val reader get() = model.reader

    private class FakePhone : Services {
        val cards = mutableListOf<Pair<MiningCard, CardTarget>>()
        val asked = mutableListOf<String>()
        var result: AddResult = AddResult.Added
        var file = ByteArray(0)
        var name = "Relato de un náufrago.epub"
        override val translator = Translator { text, _ ->
            asked += text
            mapOf("mar" to "sea", "balsa" to "raft", "見る" to "to see")[text] ?: if (text.length > 40) "The night was calm, and the sea rose and fell beneath the raft without a sound." else "($text)"
        }
        override val downloading = MutableStateFlow(false)
        override val speaker = FakeSpeaker()
        var listening: Listening? = null
        override fun showListening(listening: Listening?) { this.listening = listening }
        override suspend fun loadPhoto(uri: Uri): Bitmap = error("not used")
        override suspend fun readPage(photo: Bitmap, language: String, fast: Boolean, onProgress: (Float) -> Unit): PageText = error("not used")
        override suspend fun copyBook(uri: Uri, target: File): String { target.writeBytes(file); return name }
        override fun openPdf(file: File) = object : PdfSource {
            override val pageCount = 1
            override val contents = emptyList<PdfTitle>()
            override fun page(index: Int) = PdfPage(400f, 600f, listOf(PdfText(listOf(
                PdfLine("Un texto de un PDF que ocupa", Box(50f, 100f, 350f, 111f), 11f), PdfLine("dos líneas.", Box(50f, 114f, 120f, 125f), 11f),
            ))))
            override fun close() = Unit
        }
        override suspend fun add(card: MiningCard, target: CardTarget) = result.also { cards += card to target }
        override suspend fun lookupAnki() = AnkiLookup.Found(AnkiChoices(listOf("2025 Spanish Immersion", "Libros"), mapOf("Basic" to listOf("Front", "Back"))))
        override fun close() = Unit
    }

    private val paragraph = "La noche estaba en calma. El mar subía y bajaba bajo la balsa, sin ruido, como si respirase. " +
        "Pensé en mi casa, en Cartagena, y en las voces de mis hermanos. "

    private fun epub(vararg chapters: String, language: String = "es") = ByteArrayOutputStream().also { out ->
        val picture = ByteArrayOutputStream().also { png ->
            Bitmap.createBitmap(900, 500, Bitmap.Config.ARGB_8888).apply { eraseColor(0xFF7799AA.toInt()) }.compress(Bitmap.CompressFormat.PNG, 90, png)
        }.toByteArray()
        ZipOutputStream(out).use { zip ->
            fun put(name: String, data: ByteArray) { zip.putNextEntry(ZipEntry(name)); zip.write(data) }
            fun put(name: String, text: String) = put(name, text.toByteArray())
            put("META-INF/container.xml", """<container><rootfiles><rootfile full-path="c.opf"/></rootfiles></container>""")
            put("c.opf", """<package xmlns:dc="d"><metadata><dc:title>Relato de un náufrago</dc:title><dc:language>$language</dc:language></metadata><manifest>
                ${chapters.indices.joinToString("") { """<item id="c$it" href="c$it.xhtml"/>""" }}<item id="n" href="n.xhtml" properties="nav"/></manifest>
                <spine>${chapters.indices.joinToString("") { """<itemref idref="c$it"/>""" }}</spine></package>""")
            put("p.png", picture)
            chapters.forEachIndexed { i, text -> put("c$i.xhtml", "<html><body>$text</body></html>") }
            put("n.xhtml", "<html><body><nav><ol>${chapters.indices.joinToString("") { """<li><a href="c$it.xhtml">Capítulo ${it + 1}</a></li>""" }}</ol></nav></body></html>")
        }
    }.toByteArray()

    private fun start(dark: Boolean = false, look: ReadingLook = ReadingLook(), deck: String = "2025 Spanish Immersion") {
        val app = RuntimeEnvironment.getApplication() as Application
        runBlocking {
            for (code in LANGUAGES) Settings(app).setTarget(code, CardTarget(deck))
            Settings(app).setLanguage("es")
            Settings(app).setLook(look)
            Settings(app).setSpeed(100)
        }
        File(app.filesDir, "books").deleteRecursively()
        model = MinerViewModel(app, phone)
        ui.setContent { AppTheme(dark) { App(model) } }
        ui.waitForIdle()
    }

    private fun until(condition: () -> Boolean) = ui.waitUntil(15_000) {
        shadowOf(Looper.getMainLooper()).idle()
        condition()
    }

    private fun openBook(vararg chapters: String = arrayOf(
        "<h1>1. Cómo eran mis compañeros muertos en el mar</h1>" + "<p>$paragraph$paragraph</p>".repeat(8),
        "<h1>2. Mis últimos minutos</h1><p>$paragraph</p><img src=\"p.png\"/><p>$paragraph</p>",
    ), language: String = "es") {
        phone.file = epub(*chapters, language = language)
        ui.runOnIdle { reader.add(Uri.EMPTY) }
        click("Read")
        until { reader.open != null }
        ready()
    }

    private fun ready() {
        until { ui.onAllNodes(androidx.compose.ui.test.hasTestTag("page")).fetchSemanticsNodes().isNotEmpty() }
        shadowOf(Looper.getMainLooper()).idle()
        ui.waitForIdle()
    }

    private fun page() = ui.onNodeWithTag("page")
    private fun picture(name: String) = ui.onRoot().captureRoboImage("$IMAGES/$name.png")
    private fun click(text: String) { ui.onNodeWithText(text).performClick(); ui.waitForIdle() }
    private fun icon(label: String) { ui.onNodeWithContentDescription(label).performClick(); ui.waitForIdle() }
    private fun back() { ui.runOnIdle { ui.activity.onBackPressedDispatcher.onBackPressed() }; ui.waitForIdle() }
    private fun density() = ui.density.density
    private fun words() = reader.session.picked.value?.words?.let { (reader.open!!.book.blocks[reader.session.picked.value!!.block] as TextBlock).text.substring(it.start, it.end) }

    /** Tap down the page until [word] is hit; gives where. */
    private fun tap(word: String): Offset {
        val size = page().fetchSemanticsNode().size
        page().performTouchInput { down(Offset(center.x, center.y / 2)); up() }
        until { reader.session.picked.value != null } // the first time words are split on another thread
        for (y in (150..size.height * 2 / 3 step 40)) for (x in (90..size.width - 90 step 45)) {
            val point = Offset(x.toFloat(), y.toFloat())
            ui.runOnIdle { reader.session.clear() }
            page().performTouchInput { down(point); up() }
            ui.waitForIdle()
            shadowOf(Looper.getMainLooper()).idle()
            // Another paragraph is split on another thread, and the next tap would cancel that.
            for (wait in 1..10) if (reader.session.picked.value == null) { Thread.sleep(5); shadowOf(Looper.getMainLooper()).idle() }
            if (words() == word) { until { !reader.session.mining.state.value.glossing }; ui.waitForIdle(); return point }
            ui.runOnIdle { reader.session.clear() }
        }
        error("$word not found")
    }

    @Test
    fun `home leads to both modes and back`() {
        start(); picture("home")
        click("Read"); ui.onNodeWithText("Open a book").assertIsDisplayed(); picture("library_empty")
        back(); click("Photo"); icon("Back")
        ui.onNodeWithText("Read").assertIsDisplayed()
        ui.onNodeWithText("Continue reading").assertDoesNotExist()
    }

    @Test
    fun `pages turn, and the place is kept`() {
        start(); openBook(); picture("book")
        val first = reader.position
        page().performTouchInput { down(center); moveBy(Offset(-width / 4f, 0f)); moveBy(Offset(-width / 4f, 0f)); up() }
        ui.waitForIdle()
        val second = reader.position
        assertTrue(second > first)
        page().performTouchInput { down(Offset(8f, centerY)); up() }; ui.waitForIdle()
        assertEquals(first, reader.position)
        page().performTouchInput { down(center); moveBy(Offset(width / 3f, 0f)); up() }; ui.waitForIdle()
        assertEquals(first, reader.position) // there is nothing before it
        page().performTouchInput { down(Offset(width - 8f, centerY)); up() }; ui.waitForIdle()
        assertEquals(second, reader.position)
        ui.runOnIdle { reader.setLook(ReadingLook(textSize = 26)) }
        shadowOf(Looper.getMainLooper()).idle(); ready()
        assertEquals(second, reader.position)
        back(); ui.onNodeWithText("Open a book").assertIsDisplayed(); picture("library")
        back(); ui.onNodeWithText("Continue reading").assertIsDisplayed(); picture("home_continue")
        click("Continue reading")
        until { reader.open != null }
        assertEquals(second, reader.position)
    }

    @Test
    fun `every page of the book is reached in order`() {
        start(); openBook()
        val seen = mutableListOf(reader.position)
        repeat(30) {
            page().performTouchInput { down(Offset(width - 8f, centerY)); up() }
            ui.waitForIdle(); shadowOf(Looper.getMainLooper()).idle(); ready()
            if (reader.position != seen.last()) seen += reader.position
        }
        assertEquals(seen.sorted(), seen)
        assertTrue(reader.open!!.book.sections[1] in seen.map { it.block })
        picture("book_picture")
        ui.onNodeWithText("100%", substring = true).assertIsDisplayed()
    }

    @Test
    fun `a word is translated, widened with the carets, and added`() {
        start(); openBook()
        val at = tap("balsa")
        ui.onNodeWithText("raft").assertIsDisplayed()
        until { reader.session.mining.state.value.use != null }; ui.waitForIdle()
        ui.onNodeWithText("Less common", substring = true).assertIsDisplayed()
        picture("word")
        assertEquals(emptyList<String>(), phone.asked.filter { it.length > 40 })
        // The end caret hangs below the end of the word.
        val before = reader.session.picked.value!!
        page().performTouchInput {
            down(at + Offset(12 * density(), 24 * density())); moveBy(Offset(20 * density(), 0f)); moveBy(Offset(60 * density(), 0f))
        }
        ui.waitForIdle(); picture("caret_dragged")
        page().performTouchInput { up() }; ui.waitForIdle()
        val after = reader.session.picked.value!!
        assertEquals(before.words.start, after.words.start)
        assertTrue("${words()}", after.words.end > before.words.end)
        until { !reader.session.mining.state.value.glossing }; ui.waitForIdle()
        click("Edit")
        ui.onNode(hasSetTextAction()).performTextReplacement("my words"); ui.waitForIdle(); picture("word_editing")
        click("Save"); click("Add to Anki")
        ui.onNodeWithText("Added").assertIsNotEnabled()
        val (card, target) = phone.cards.single()
        assertEquals("my words", card.translation)
        assertEquals("El mar subía y bajaba bajo la balsa, sin ruido, como si respirase.", card.sentence)
        assertEquals("Relato de un náufrago.epub", card.source)
        assertEquals("2025 Spanish Immersion", target.deck)
    }

    @Test
    fun `a sentence is translated when asked`() {
        start(); openBook(); tap("balsa")
        val sentence = "El mar subía y bajaba bajo la balsa, sin ruido, como si respirase."
        assertTrue(sentence !in phone.asked)
        click("Translate sentence")
        until { !reader.session.mining.state.value.translating }; ui.waitForIdle(); picture("sentence")
        assertEquals(1, phone.asked.count { it == sentence })
        click("Add to Anki")
        assertEquals("" to sentence, phone.cards.single().first.let { it.word to it.sentence })
        click("Back to word")
        ui.onNodeWithText("raft").assertIsDisplayed()
        back(); assertNull(reader.session.picked.value); assertNotNull(reader.open)
    }

    @Test
    fun `the page moves up when the panel would cover the word`() {
        start(); openBook()
        page().performTouchInput { down(Offset(centerX, height * 0.85f)); up() }
        until { reader.session.picked.value != null && !reader.session.mining.state.value.glossing }
        ui.waitForIdle(); picture("word_low")
        val picked = reader.session.picked.value!!
        page().performTouchInput { swipeLeft() } // turns the page, and closes the panel
        ui.waitForIdle()
        assertNull(reader.session.picked.value)
        assertTrue(reader.position.block >= picked.block)
    }

    @Test
    fun `the page scrolls to its last line above the panel`() {
        start(); openBook()
        val first = reader.position
        page().performTouchInput { down(Offset(width - 8f, centerY)); up() }; ui.waitForIdle()
        val end = reader.open!!.book.distance(reader.position)
        page().performTouchInput { down(Offset(8f, centerY)); up() }; ui.waitForIdle()
        assertEquals(first, reader.position)
        tap("balsa")
        val word = reader.session.picked.value

        fun drag(down: Float) {
            page().performTouchInput { down(Offset(centerX, height * 0.4f)); repeat(10) { moveBy(Offset(3f, down * height / 10)) }; up() }
            ui.waitForIdle()
        }
        /** How far into the book the lowest word above the panel is. */
        fun lowest(): Int {
            val panel = ui.onNodeWithTag("panel").fetchSemanticsNode().boundsInRoot.top - page().fetchSemanticsNode().boundsInRoot.top
            for (up in 30..70 step 8) for (x in listOf(120f, 200f, 280f)) {
                val before = reader.session.picked.value
                page().performTouchInput { down(Offset(x, panel - up * this@ReaderScreensTest.density())); up() }; ui.waitForIdle()
                reader.session.picked.value?.takeIf { it != before }?.let {
                    return reader.open!!.book.distance(app.immersiontools.core.book.Position(it.block, it.words.start))
                }
            }
            error("no word above the panel")
        }
        drag(-0.35f); drag(-0.35f); picture("word_scrolled")
        assertEquals(word, reader.session.picked.value) // still open, on the same page
        assertEquals(first, reader.position)
        val low = lowest()
        assertTrue("$low of $end", low in end - 90 until end)
        drag(0.35f); drag(0.35f); picture("word_scrolled_back")
        ui.onNodeWithTag("panel").assertIsDisplayed()
        assertTrue(lowest() < end - 90)
        page().performTouchInput { swipeLeft() }; ui.waitForIdle()
        assertTrue(reader.position > first)
    }

    @Test
    fun `swiping the translation down closes it`() {
        start(); openBook(); tap("balsa")
        val panel = ui.onNodeWithTag("panel")
        fun drag(from: Float, by: Float, ms: Long) = panel.performTouchInput {
            down(Offset(centerX, height * from)); repeat(10) { advanceEventTime(ms / 10); moveBy(Offset(0f, by * height / 10)) }; advanceEventTime(ms); up()
        }.also { ui.waitForIdle() }
        val top = panel.fetchSemanticsNode().boundsInRoot.top
        drag(0.1f, 0.2f, 800) // not far enough
        assertNotNull(reader.session.picked.value)
        assertEquals(top, panel.fetchSemanticsNode().boundsInRoot.top)
        drag(0.1f, -0.3f, 200) // up does nothing
        assertEquals(top, panel.fetchSemanticsNode().boundsInRoot.top)
        drag(0.1f, 0.6f, 400)
        assertNull(reader.session.picked.value)
        panel.assertDoesNotExist()
        tap("balsa") // and it comes back in place
        assertEquals(top, panel.fetchSemanticsNode().boundsInRoot.top)
        drag(0.35f, 0.5f, 100) // from the translation itself, which can scroll
        assertNull(reader.session.picked.value)
        tap("balsa"); click("Edit")
        drag(0.1f, 0.6f, 200) // what is typed isn't lost
        assertNotNull(reader.session.picked.value)
    }

    @Test
    fun `a page can be chosen by number`() {
        start(); openBook()
        page().performTouchInput { down(Offset(centerX, 10f)); up() }; ui.waitForIdle()
        val pages = reader.open!!.book.pageCount
        assertTrue(pages > 1)
        click("Page 1 of $pages")
        ui.onNode(hasSetTextAction()).performTextReplacement("${pages + 1}"); ui.waitForIdle()
        ui.onNodeWithText("Go").assertIsNotEnabled()
        ui.onNode(hasSetTextAction()).performTextReplacement("$pages"); ui.waitForIdle(); picture("book_page")
        click("Go"); ready()
        assertEquals(reader.open!!.book.startOf(pages), reader.position)
        ui.onNodeWithText("Page $pages", substring = true).assertIsDisplayed()
    }

    @Test
    fun `text can be searched for`() {
        start(); openBook()
        page().performTouchInput { down(Offset(centerX, 10f)); up() }; ui.waitForIdle()
        icon("Search")
        fun type(text: String) {
            ui.onNode(hasSetTextAction()).performTextReplacement(text)
        }
        type("zzz"); until { ui.onAllNodes(androidx.compose.ui.test.hasText("Nothing found")).fetchSemanticsNodes().isNotEmpty() }
        type("ultimos MINUTOS"); until { ui.onAllNodes(androidx.compose.ui.test.hasText("1 result")).fetchSemanticsNodes().isNotEmpty() }
        ui.waitForIdle(); picture("book_search")
        ui.onNodeWithText("Mis últimos minutos", substring = true).performClick(); ui.waitForIdle(); ready()
        assertEquals(reader.open!!.book.sections[1], reader.position.block)
        assertNotNull(reader.found); picture("book_found")
        page().performTouchInput { down(Offset(centerX, 10f)); up() }; ui.waitForIdle()
        icon("Search"); ui.onNodeWithText("1 result").assertIsDisplayed() // still there
        back(); back(); page().performTouchInput { down(Offset(8f, centerY)); up() }; ui.waitForIdle()
        assertNull(reader.found)
    }

    @Test
    fun `bars, contents and looks`() {
        start(); openBook()
        page().performTouchInput { down(Offset(centerX, 10f)); up() }; ui.waitForIdle(); picture("book_bars")
        icon("Text and page"); picture("book_look")
        icon("Larger text"); click("Dark")
        shadowOf(Looper.getMainLooper()).idle(); ready(); picture("book_look_dark")
        icon("Contents"); picture("book_contents")
        ui.onNodeWithTag("panel").assertDoesNotExist()
        click("Capítulo 2")
        ready()
        assertEquals(reader.open!!.book.sections[1], reader.position.block)
        repeat(20) { Thread.sleep(20); shadowOf(Looper.getMainLooper()).idle() } // the picture is read from disk
        picture("book_dark")
        val shot = android.graphics.BitmapFactory.decodeFile("$IMAGES/book_dark.png")
        val pixels = IntArray(shot.width * shot.height).also { shot.getPixels(it, 0, shot.width, 0, 0, shot.width, shot.height) }
        assertTrue("the picture is drawn", pixels.count { it == 0xFF7799AA.toInt() } > pixels.size / 10)
    }

    @Test
    fun `problems are shown with their fix`() {
        phone.result = AddResult.Failed("Needs permission.", Fix.GRANT_PERMISSION)
        start(deck = ""); openBook(); tap("mar")
        click("Add to Anki"); captureScreenRoboImage("$IMAGES/book_deck.png")
        click("Libros")
        until { phone.cards.isNotEmpty() }; ui.waitForIdle()
        assertEquals("Libros", phone.cards.single().second.deck)
        ui.onNodeWithText("Allow").assertIsDisplayed(); picture("word_problem")
    }

    @Test
    fun `files that are not books say so, and leave nothing behind`() {
        start(); phone.file = "hola".toByteArray(); click("Read")
        ui.runOnIdle { reader.add(Uri.EMPTY) }
        until { reader.problem != null }; ui.waitForIdle()
        ui.onNodeWithText("This isn't a PDF or EPUB.").assertIsDisplayed()
        until { File(RuntimeEnvironment.getApplication().filesDir, "books").list().orEmpty().isEmpty() }
    }

    @Test
    fun `a pdf is reflowed, and can be removed`() {
        phone.name = "Un libro.pdf"
        start(); phone.file = "%PDF-1.7".toByteArray(); click("Read")
        ui.runOnIdle { reader.add(Uri.EMPTY) }
        until { reader.open != null }; ready()
        assertEquals("Un texto de un PDF que ocupa dos líneas.", (reader.open!!.book.blocks.single() as TextBlock).text)
        back(); icon("Remove Un libro"); captureScreenRoboImage("$IMAGES/library_remove.png"); click("Remove")
        ui.onNodeWithText("Un libro").assertDoesNotExist()
    }

    @Test
    @Config(fontScale = 1.6f)
    fun `large text`() {
        start(dark = true); openBook(); tap("mar"); picture("word_large_font")
        ui.onNodeWithText("Add to Anki").assertIsDisplayed()
    }

    @Test
    fun japanese() {
        start(look = ReadingLook(color = PageColor.WHITE))
        openBook("<h1>第一章</h1>" + "<p>昨日、友達と映画を見ました。とても面白かったので、もう一度見たいと思います。明日は雨が降るそうです。</p>".repeat(6), language = "ja")
        assertEquals(JAPANESE, reader.open!!.info.language)
        tap("見"); picture("word_japanese")
        ui.onNodeWithText("to see").assertIsDisplayed()
    }

    private fun bars() { page().performTouchInput { down(Offset(centerX, 10f)); up() }; ui.waitForIdle() }

    /** Tap the word at [y] down the page, and read aloud from its sentence. */
    private fun listenFrom(y: Float) {
        page().performTouchInput { down(Offset(centerX, height * y)); up() }
        until { reader.session.picked.value != null }; ui.waitForIdle()
        click("Start audio here")
        until { phone.speaker.waiting.isNotEmpty() }
    }

    private fun say(word: String? = null) { ui.runOnIdle { phone.speaker.begin(word) }; shadowOf(Looper.getMainLooper()).idle(); ui.waitForIdle() }
    private fun said() { ui.runOnIdle { phone.speaker.finish() }; ui.waitForIdle() }

    @Test
    fun `listening starts at a tapped sentence, pauses for a card, and goes on`() {
        start(); openBook()
        ui.onNodeWithContentDescription("Play").assertIsDisplayed(); picture("listen_off")
        for (color in listOf(PageColor.DARK, PageColor.WHITE)) {
            reader.setLook(ReadingLook(color = color)); until { runBlocking { reader.look.first() }.color == color }; ready()
            picture("listen_off_${color.name.lowercase()}")
        }
        reader.setLook(ReadingLook()); until { runBlocking { reader.look.first() } == ReadingLook() }; ready()
        val before = reader.position
        listenFrom(0.4f); say()
        val began = reader.narrator.state.value.passage!!
        val told = (reader.open!!.book.blocks[began.block] as TextBlock).text
        assertTrue(began.sentence.start in app.immersiontools.core.book.splitProse(told).map { it.start })
        val sentence = phone.speaker.waiting.first().second
        said(); say("en"); picture("listen_playing")
        assertNull(reader.session.picked.value)
        assertTrue(phone.listening!!.playing)
        icon("Pause"); picture("listen_paused")
        assertTrue(phone.speaker.waiting.isEmpty()); assertTrue(!phone.listening!!.playing)
        val interrupted = reader.narrator.state.value.passage!!

        page().performTouchInput { down(Offset(centerX, height * 0.3f)); up() }
        until { reader.session.picked.value != null && !reader.session.mining.state.value.glossing }; ui.waitForIdle()
        ui.onNodeWithText("Keep playing").assertDoesNotExist(); picture("listen_word")
        click("Add to Anki"); assertEquals(1, phone.cards.size)
        back(); click("Translate sentence")
        until { reader.session.picked.value?.whole == true && !reader.session.mining.state.value.translating }; ui.waitForIdle()
        assertEquals(interrupted.sentence, reader.session.picked.value!!.sentence); picture("listen_sentence")
        back(); click("Start elsewhere"); picture("listen_choose")
        click("Cancel"); assertEquals(Stage.PAUSED, reader.narrator.state.value.stage)
        icon("Play")
        until { phone.speaker.waiting.isNotEmpty() }; say()
        assertEquals(interrupted.sentence, reader.narrator.state.value.passage!!.sentence)
        assertTrue(sentence.isNotBlank())

        // The page turns with the voice.
        val shown = page().fetchSemanticsNode().config[SemanticsProperties.ContentDescription]
        repeat(40) { said(); say() }
        assertTrue(page().fetchSemanticsNode().config[SemanticsProperties.ContentDescription] != shown)
        assertEquals(Stage.PLAYING, reader.narrator.state.value.stage)
        page().performTouchInput { down(center); up() }; ui.waitForIdle() // anywhere pauses
        click("Back to where I was")
        assertEquals(before, reader.position)
        assertNull(phone.listening)
        ui.onNodeWithTag("listening").assertDoesNotExist()
    }

    @Test
    fun `listening from the top of the page, and stopping there`() {
        start(); openBook()
        page().performTouchInput { down(Offset(width - 8f, centerY)); up() }; ui.waitForIdle()
        val top = reader.position
        icon("Play")
        until { phone.speaker.waiting.isNotEmpty() }; say()
        assertTrue(reader.position >= top) // a sentence that began before the page is passed over
        repeat(4) { said(); say() }
        val reached = reader.position
        back(); ui.onNodeWithText("Keep playing").assertIsDisplayed() // back pauses first
        icon("Faster")
        until { ui.onAllNodes(androidx.compose.ui.test.hasText("Speed 110%")).fetchSemanticsNodes().isNotEmpty() } // saved
        icon("Faster")
        until { ui.onAllNodes(androidx.compose.ui.test.hasText("Speed 120%")).fetchSemanticsNodes().isNotEmpty() }
        click("Sleep timer"); click("20 minutes"); ui.onNodeWithText("Sleep in 20 min").assertIsDisplayed()
        click("Keep playing"); until { phone.speaker.waiting.isNotEmpty() }
        assertEquals(120, phone.speaker.style!!.speed); say()
        page().performTouchInput { swipeLeft() }; ui.waitForIdle() // looking elsewhere pauses too
        assertEquals(Stage.PAUSED, reader.narrator.state.value.stage)
        assertTrue(reader.position > reached)
        click("Stop here"); assertEquals(Stage.OFF, reader.narrator.state.value.stage)
        assertTrue(reader.position > reached); assertNotNull(reader.open)
    }

    @Test
    fun `a missing voice is explained`() {
        phone.speaker.problem = SpeechException("There is no Spanish voice on this phone. Install one in the text-to-speech settings.", needsVoice = true)
        start(dark = true); openBook(); icon("Play")
        until { reader.narrator.state.value.problem != null }; ui.waitForIdle(); picture("listen_problem")
        ui.onNodeWithText("Settings").assertIsDisplayed()
    }

    @Test
    fun `the screen stays on only while a book is open`() {
        start()
        fun kept(): Boolean {
            fun any(view: android.view.View): Boolean = view.keepScreenOn || (view as? android.view.ViewGroup)?.let { g -> (0 until g.childCount).any { any(g.getChildAt(it)) } } == true
            return any(ui.activity.window.decorView)
        }
        assertTrue(!kept()); openBook(); assertTrue(kept())
        back(); ui.mainClock.advanceTimeBy(1_000); ui.waitForIdle(); assertTrue(!kept())
    }
}
