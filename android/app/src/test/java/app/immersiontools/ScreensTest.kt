package app.immersiontools

import app.immersiontools.core.words.CardWords
import app.immersiontools.core.LANGUAGES
import android.app.Application
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Paint
import android.net.Uri
import android.os.Looper
import androidx.activity.ComponentActivity
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.geometry.Offset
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
import androidx.compose.ui.test.swipeDown
import app.immersiontools.core.AddResult
import app.immersiontools.core.CardTarget
import app.immersiontools.core.Fix
import app.immersiontools.core.JAPANESE
import app.immersiontools.core.MiningCard
import app.immersiontools.core.OcrBlock
import app.immersiontools.core.OcrWord
import app.immersiontools.core.PageText
import app.immersiontools.core.Point
import app.immersiontools.core.Quad
import app.immersiontools.core.Translator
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
import java.io.File

private const val IMAGES = "build/outputs/screens"

/** Runs the real app against stand-ins for OCR, translation and AnkiDroid. Pictures land in [IMAGES]. */
@RunWith(RobolectricTestRunner::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(sdk = [36], qualifiers = "w411dp-h891dp-420dpi")
class ScreensTest {
    @get:Rule
    val ui = createAndroidComposeRule<ComponentActivity>()

    private val lines = listOf("Que estuvo diez días a la", "deriva en una balsa. Fue", "proclamado héroe de la patria.")
    private val phone = FakePhone()
    private lateinit var model: MinerViewModel

    private inner class FakePhone : Services {
        val cards = mutableListOf<Pair<MiningCard, CardTarget>>()
        var result: AddResult = AddResult.Added
        val readFast = mutableListOf<Boolean>()
        var text = lines
        var anki: AnkiLookup = AnkiLookup.Found(
            AnkiChoices(listOf("2025 Spanish Immersion", "Photo Miner Test"), mapOf("Basic" to listOf("Front", "Back"), "Cloze" to listOf("Text", "Extra")))
        )
        private val words = mapOf("balsa" to "raft", "deriva" to "adrift", "見る" to "to see")
        override val translator = Translator { text, _ ->
            words[text] ?: if (text.startsWith("Que")) "Who spent ten days adrift on a raft." else "($text)"
        }
        override val downloading = MutableStateFlow(false)
        override var spoken = "en"
        override val speaker = FakeSpeaker()
        override val vault = FakeVault()
        var listening: Listening? = null
        override fun showListening(listening: Listening?) { this.listening = listening }
        override suspend fun loadPhoto(uri: Uri) = draw().first
        override suspend fun readPage(photo: Bitmap, language: String, fast: Boolean, onProgress: (Float) -> Unit) =
            PageText.of(draw().second, language).also { readFast += fast }
        override suspend fun copyBook(uri: Uri, target: File) = error("not used")
        override fun openPdf(file: File) = error("not used")
        override suspend fun add(card: MiningCard, target: CardTarget) = result.also { cards += card to target }
        override suspend fun lookupAnki() = anki
        override suspend fun readCards(search: String, field: String, language: String, onProgress: (Int, Int) -> Unit) = CardsAnswer.Found(CardWords())
        override suspend fun readText(uri: Uri) = ""
        override suspend fun writeText(uri: Uri, text: String) = Unit
        override fun close() = Unit

        /** A page with [text] on it, and where its words are. */
        private fun draw(): Pair<Bitmap, List<OcrBlock>> {
            val photo = Bitmap.createBitmap(1200, 1800, Bitmap.Config.ARGB_8888)
            val canvas = Canvas(photo).apply { drawColor(0xFFF2EFE6.toInt()) }
            val paint = Paint(Paint.ANTI_ALIAS_FLAG).apply { textSize = 76f }
            val found = text.mapIndexed { row, line ->
                var x = 90f
                val y = 520f + row * 120
                val spaced = ' ' in line
                (if (spaced) line.split(" ") else line.map { it.toString() }).map { word ->
                    val end = x + paint.measureText(word)
                    canvas.drawText(word, x, y, paint)
                    OcrWord(word, Quad(listOf(Point(x, y - 70), Point(end, y - 70), Point(end, y + 20), Point(x, y + 20))))
                        .also { x = end + if (spaced) 24 else 0 }
                }
            }
            return photo to if (found.isEmpty()) emptyList() else listOf(OcrBlock(found))
        }
    }

    private fun start(dark: Boolean = false, deck: String = "2025 Spanish Immersion", language: String? = null) {
        val app = RuntimeEnvironment.getApplication() as Application
        runBlocking { for (code in LANGUAGES) Settings(app).setTarget(code, CardTarget(deck)); Settings(app).setLanguage(language ?: "es") }
        model = MinerViewModel(app, phone)
        ui.setContent { AppTheme(dark) { App(model) } }
        until { model.language.value == (language ?: "es") && model.needsSetup.value != null }
        ui.waitForIdle()
        ui.onNodeWithText("Photo").performClick()
        ui.waitForIdle()
    }

    /** Wait for something that finishes on another thread. */
    private fun until(condition: () -> Boolean) = ui.waitUntil(10_000) {
        shadowOf(Looper.getMainLooper()).idle()
        condition()
    }

    private fun openPhoto() {
        ui.runOnIdle { model.open(Uri.EMPTY, fast = false) }
        until { !model.photo.value.reading }
        ui.waitForIdle()
    }

    /** Where a word of the photo is within the photo view. */
    private fun onPhoto(word: Int): Offset {
        val state = model.photo.value
        val quad = state.page!!.words[word].quad
        return Offset((quad.left + quad.right) / 2, (quad.top + quad.bottom) / 2) * state.placement!!.scale + state.placement.offset
    }

    private fun photo() = ui.onNodeWithContentDescription("Photo. Tap text to pick a sentence.")

    private fun openSentence(word: Int = 0) {
        photo().performTouchInput { down(onPhoto(word)); up() }
        until { model.session.state.value.run { tokens.isNotEmpty() && !translating } }
        ui.waitForIdle()
    }

    private fun select(word: String) {
        ui.runOnIdle { model.session.tap(model.session.state.value.tokens.indexOfFirst { it.text == word }) }
        until { !model.session.state.value.glossing }
        ui.waitForIdle()
    }

    private fun picture(name: String) = ui.onRoot().captureRoboImage("$IMAGES/$name.png")
    private fun click(text: String) { ui.onNodeWithText(text).performClick(); ui.waitForIdle() }
    private fun icon(label: String) { ui.onNodeWithContentDescription(label).performClick(); ui.waitForIdle() }

    @Test
    fun `a tapped sentence replaces the photo and stays as it was left`() {
        start(); openPhoto(); picture("photo")
        openSentence()
        ui.onNodeWithText("Who spent ten days adrift on a raft.").assertIsDisplayed()
        picture("text")
        select("balsa"); picture("text_word")
        ui.onNodeWithText("Photo").performTouchInput { swipeDown(startY = 0f, endY = 300f) }
        ui.waitForIdle()
        photo().assertIsDisplayed(); picture("photo_picked")
        click("Open")
        ui.onNodeWithTag("word card").assertIsDisplayed()
        ui.runOnIdle { ui.activity.onBackPressedDispatcher.onBackPressed() }
        photo().assertIsDisplayed()
        openSentence()
        ui.onNodeWithTag("word card").assertIsDisplayed()
        click("Photo")
        icon("Clear sentence")
        assertNull(model.photo.value.picked)
        ui.onNodeWithText("Open").assertDoesNotExist()
    }

    @Test
    fun `dragging on the photo picks exactly those words`() {
        start(); openPhoto()
        photo().performTouchInput { down(onPhoto(5)); moveTo(onPhoto(6)); moveTo(onPhoto(7)); up() }
        ui.waitForIdle()
        assertEquals("la deriva en", model.session.state.value.line)
    }

    @Test
    fun `words are tapped, and held and slid over`() {
        start(); openPhoto(); openSentence()
        val sentence = ui.onNodeWithTag("sentence")
        sentence.performTouchInput { down(Offset(30f, 50f)); up() }
        ui.waitForIdle()
        assertEquals(0..0, model.session.state.value.selection)
        sentence.performTouchInput {
            down(Offset(30f, 50f)); advanceEventTime(1_000)
            moveTo(Offset(150f, 50f)); moveTo(Offset(300f, 50f)); up()
        }
        ui.waitForIdle()
        assertEquals(0, model.session.state.value.selection?.first)
        assertTrue(model.session.state.value.selection!!.last > 0)
        val phrase = model.session.state.value.selection!!
        ui.runOnIdle { model.session.clearSelection(); model.session.tap(phrase.last) }
        sentence.performTouchInput { down(Offset(30f, 50f)); advanceEventTime(1_000); up() }
        ui.waitForIdle()
        assertEquals(phrase, model.session.state.value.selection)
    }

    @Test
    fun `edited translations reach the card, and added words are marked`() {
        start(); openPhoto(); openSentence(); select("balsa")
        icon("Edit word translation")
        ui.onNode(hasSetTextAction()).performTextReplacement("life raft")
        ui.waitForIdle(); picture("text_editing")
        click("Save")
        ui.onNodeWithText("life raft").assertIsDisplayed()
        click("Add “balsa”")
        ui.onNodeWithText("Added").assertIsDisplayed().assertIsNotEnabled()
        assertEquals("life raft", phone.cards.single().first.translation)
        select("deriva"); picture("text_added")
        ui.onNodeWithText("Add “deriva”").assertIsDisplayed()
        icon("Clear word")
        icon("Edit translation")
        ui.onNode(hasSetTextAction()).performTextReplacement("My own words")
        ui.runOnIdle { ui.activity.onBackPressedDispatcher.onBackPressed() } // cancels, but stays here
        ui.waitForIdle()
        assertEquals("Who spent ten days adrift on a raft.", model.session.state.value.translation)
        ui.onNodeWithText("Add sentence").assertIsDisplayed()
    }

    @Test
    fun `without a deck, adding asks for one and then adds`() {
        start(deck = ""); openPhoto(); openSentence()
        ui.onNodeWithText("Choose a deck").assertIsDisplayed()
        click("Add sentence")
        captureScreenRoboImage("$IMAGES/deck_dialog.png")
        click("Photo Miner Test")
        until { phone.cards.isNotEmpty() }
        assertEquals("Photo Miner Test", phone.cards.single().second.deck)
    }

    @Test
    fun `problems stay on screen with their fix`() {
        phone.result = AddResult.Failed("The note type \"Basic\" isn't in AnkiDroid.", Fix.OPEN_SETTINGS)
        start(); openPhoto(); openSentence()
        click("Add sentence"); picture("text_problem")
        ui.onNodeWithText("Settings").performClick(); ui.waitForIdle()
        ui.onNodeWithText("Note type").assertIsDisplayed()
        icon("Back")
        ui.onNodeWithText("Add sentence").assertIsDisplayed()
        phone.result = AddResult.Failed("Needs permission.", Fix.GRANT_PERMISSION)
        click("Add sentence")
        ui.onNodeWithText("Allow").assertIsDisplayed()
    }

    @Test
    fun `the language dropdown rereads the photo`() {
        start(); openPhoto(); openSentence(); click("Photo")
        icon("Language: Spanish")
        captureScreenRoboImage("$IMAGES/language_menu.png")
        click("Japanese")
        until { model.photo.value.page?.language == JAPANESE }
        assertNull(model.photo.value.picked)
        ui.onNodeWithContentDescription("Language: Japanese").assertIsDisplayed()
    }

    @Test
    fun `a photo without text offers another`() {
        phone.text = emptyList()
        start(); openPhoto(); picture("photo_no_text")
        ui.onNodeWithText("Choose another photo").assertIsDisplayed()
        click("Retake")
        assertNull(model.photo.value.photo)
        picture("camera_not_allowed")
    }

    @Test
    fun `settings keep one deck per language`() {
        start(); icon("Settings"); picture("settings")
        click("Spanish"); click("Japanese")
        click("2025 Spanish Immersion"); click("Photo Miner Test")
        val app = RuntimeEnvironment.getApplication()
        until { runBlocking { deck(app, JAPANESE) } == "Photo Miner Test" }
        assertEquals("2025 Spanish Immersion", runBlocking { deck(app, "es") })
        assertNotNull(model.language.value.takeIf { it == "es" })
    }

    @Test
    fun `the shutter or the gallery setting decides how a photo is read`() {
        start(); icon("Settings"); click("Accurate"); picture("settings_reading"); click("Fast")
        val app = RuntimeEnvironment.getApplication()
        until { runBlocking { Settings(app).fastGallery.first() } }
        fun read(count: Int) = until { phone.readFast.size == count && !model.photo.value.reading }
        ui.runOnIdle { model.openFromGallery(Uri.EMPTY) }; read(1)
        ui.runOnIdle { model.open(Uri.EMPTY, fast = false) }; read(2)
        ui.runOnIdle { model.setLanguage(JAPANESE) }; read(3)
        ui.runOnIdle { model.open(Uri.EMPTY, fast = true) }; read(4)
        assertEquals(listOf(true, false, false, true), phone.readFast)
        runBlocking { Settings(app).setFastGallery(false) }
    }

    private suspend fun deck(app: Application, language: String) = Settings(app).target(language).first().deck

    @Test
    fun `dark theme`() {
        start(dark = true); icon("Settings"); picture("settings_dark"); icon("Back")
        openPhoto(); openSentence(); select("balsa"); picture("text_dark")
        phone.result = AddResult.Failed("AnkiDroid refused the card."); click("Add “balsa”"); picture("text_problem_dark")
    }

    @Test
    @Config(fontScale = 1.6f)
    fun `large text`() {
        start(); openPhoto(); openSentence(); select("balsa"); picture("text_large_font")
        ui.onNodeWithText("Add “balsa”").assertIsDisplayed()
    }

    @Test
    fun japanese() {
        phone.text = listOf("昨日、友達と映画を", "見ました。面白かった。")
        start(language = JAPANESE); openPhoto(); openSentence(); select("見"); picture("text_japanese")
        ui.onNodeWithText("to see").assertIsDisplayed()
    }

    @Test
    fun `camera has a shutter for each way of reading`() {
        val shots = mutableListOf<Boolean>()
        var busy by mutableStateOf(false)
        ui.setContent {
            AppTheme { CameraLayout("es", true, busy, true, false, null, {}, { shots += it }, {}, {}, {}, {}, {}) {} }
        }
        picture("camera")
        click("Fast"); click("Accurate")
        busy = true
        ui.waitForIdle(); picture("camera_busy"); click("Accurate")
        assertEquals(listOf(true, false), shots)
    }

    @Test
    fun `photos count for the log`() {
        File(RuntimeEnvironment.getApplication().filesDir, "immersion").deleteRecursively()
        start(); openPhoto(); openSentence(); select("balsa"); click("Add “balsa”")
        phone.result = AddResult.Duplicate; select("deriva"); click("Add “deriva”")
        val photos = model.immersion.tracker.record.value.single().tally.materials.values.single()
        assertEquals(listOf("balsa"), photos.added)
        assertEquals(listOf("balsa", "deriva"), photos.translated)
    }
}
