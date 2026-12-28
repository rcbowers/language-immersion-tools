package app.immersiontools

import app.immersiontools.core.words.CardWords
import androidx.compose.ui.test.assertCountEquals
import androidx.compose.ui.test.onAllNodesWithText
import android.app.Application
import android.content.Intent
import android.graphics.Bitmap
import android.net.Uri
import android.os.Looper
import androidx.activity.ComponentActivity
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.junit4.StateRestorationTester
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.compose.ui.test.onAllNodesWithTag
import androidx.compose.ui.test.onNodeWithContentDescription
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.onRoot
import androidx.compose.ui.test.performClick
import app.immersiontools.core.AddResult
import app.immersiontools.core.CardTarget
import app.immersiontools.core.Fix
import app.immersiontools.core.JAPANESE
import app.immersiontools.core.MiningCard
import app.immersiontools.core.PageText
import app.immersiontools.core.Translator
import com.github.takahirom.roborazzi.captureRoboImage
import com.github.takahirom.roborazzi.captureScreenRoboImage
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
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

/** The setup, cards that wait for AnkiDroid, sharing from other apps, and coming back after Android closed the app. */
@RunWith(RobolectricTestRunner::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(sdk = [36], qualifiers = "w411dp-h891dp-420dpi")
class FirstRunTest {
    @get:Rule
    val ui = createAndroidComposeRule<ComponentActivity>()

    private val app get() = RuntimeEnvironment.getApplication() as Application
    private val phone = FakePhone()
    private lateinit var model: MinerViewModel

    private class FakePhone : Services {
        val cards = mutableListOf<Pair<MiningCard, CardTarget>>()
        var problem: AnkiLookup.Problem? = null
        override val translator = Translator { text, _ -> "($text)" }
        override val downloading = MutableStateFlow(false)
        override var spoken = "en"
        override val speaker = FakeSpeaker()
        override val vault = FakeVault()
        override fun showListening(listening: Listening?) = Unit
        override suspend fun loadPhoto(uri: Uri): Bitmap = Bitmap.createBitmap(400, 600, Bitmap.Config.ARGB_8888)
        override suspend fun readPage(photo: Bitmap, language: String, fast: Boolean, onProgress: (Float) -> Unit) = PageText.of(emptyList(), language)
        override suspend fun copyBook(uri: Uri, target: File): String { target.writeBytes(epub()); return "Náufrago.epub" }
        override fun openPdf(file: File) = error("not used")
        override suspend fun add(card: MiningCard, target: CardTarget): AddResult =
            problem?.let { AddResult.Failed(it.message, it.fix, unavailable = true) } ?: AddResult.Added.also { cards += card to target }
        override suspend fun lookupAnki() = problem ?: AnkiLookup.Found(AnkiChoices(listOf("Español", "Libros"), mapOf("Basic" to listOf("Front", "Back"))))
        var cardsFound: CardsAnswer = CardsAnswer.Found(CardWords())
        override suspend fun readCards(search: String, field: String, language: String, onProgress: (Int, Int) -> Unit) = cardsFound
        var text = ""
        override suspend fun readText(uri: Uri) = text
        override suspend fun writeText(uri: Uri, text: String) { this.text = text }
        override fun close() = Unit

        private fun epub() = ByteArrayOutputStream().also { out ->
            ZipOutputStream(out).use { zip ->
                fun put(name: String, text: String) { zip.putNextEntry(ZipEntry(name)); zip.write(text.toByteArray()) }
                put("META-INF/container.xml", """<container><rootfiles><rootfile full-path="c.opf"/></rootfiles></container>""")
                put("c.opf", """<package xmlns:dc="d"><metadata><dc:title>Náufrago</dc:title><dc:language>es</dc:language></metadata><manifest>
                    <item id="c" href="c.xhtml"/></manifest><spine><itemref idref="c"/></spine></package>""")
                put("c.xhtml", "<html><body>${"<p>La noche estaba en calma. El mar subía y bajaba bajo la balsa, sin ruido.</p>".repeat(60)}</body></html>")
            }
        }.toByteArray()
    }

    private fun prepare(setup: Boolean = false, deck: String = "Español") {
        for (name in listOf("cards", "books", "immersion")) File(app.filesDir, name).deleteRecursively()
        runBlocking {
            Settings(app).run { setLanguage("es"); setSpoken("en"); setTarget("es", CardTarget(deck)); setSetupDone(!setup); setImmersion { ImmersionOptions() } }
        }
        model = MinerViewModel(app, phone)
    }

    private fun start(setup: Boolean = false, deck: String = "Español") {
        prepare(setup, deck)
        ui.setContent { AppTheme { App(model) } }
        until { model.needsSetup.value != null && model.anki.value != AnkiLookup.Loading }
        ui.waitForIdle()
    }

    private fun until(condition: () -> Boolean) = ui.waitUntil(15_000) {
        shadowOf(Looper.getMainLooper()).idle()
        condition()
    }

    private fun share(shared: Shared?) { ui.runOnIdle { model.shared = shared }; ui.waitForIdle() }
    private fun shows(text: String) = ui.onNodeWithText(text, substring = true).assertIsDisplayed()
    private fun click(text: String) { ui.onNodeWithText(text).performClick(); ui.waitForIdle() }
    private fun picture(name: String) = ui.onRoot().captureRoboImage("$IMAGES/$name.png")

    @Test
    fun `someone new chooses a language and a deck, once`() {
        phone.problem = AnkiLookup.Problem("Immersion Tools needs permission to add cards to AnkiDroid.", Fix.GRANT_PERMISSION)
        start(setup = true, deck = "")
        shows("Allow"); picture("setup")
        phone.problem = null
        ui.runOnIdle { model.refreshAnki() }
        until { model.anki.value is AnkiLookup.Found }
        click("Choose…"); click("Libros"); picture("setup_done")
        click("Start"); shows("Photo")
        until { runBlocking { !Settings(app).needsSetup() } }
        assertEquals("Libros", runBlocking { Settings(app).target("es").first().deck })
        ui.onNodeWithText("Log immersion").assertDoesNotExist()
    }

    @Test
    fun `every language can be learned and translated into`() {
        start(setup = true)
        click("Spanish"); captureScreenRoboImage("$IMAGES/setup_languages.png"); click("Chinese")
        click("English"); click("French")
        until { model.language.value == "zh" && phone.spoken == "fr" }
        ui.runOnIdle { model.setLanguage("fr") }; ui.waitForIdle() // never into the language itself
        ui.onAllNodesWithText("French").assertCountEquals(1); shows("English")
        click("Start"); share(Shared.Text("L'école est fermée."))
        until { model.session.state.value.tokens.size == 4 }
    }

    @Test
    fun `logging appears once it is switched on`() {
        start()
        ui.onNodeWithContentDescription("Settings").performClick(); ui.waitForIdle()
        ui.runOnIdle { model.immersion.setOptions { it.copy(enabled = true) } }
        until { runBlocking { Settings(app).immersion.first().enabled } }
        ui.onNodeWithContentDescription("Back").performClick(); ui.waitForIdle()
        shows("Log immersion")
    }

    @Test
    fun `cards wait for AnkiDroid and are sent when it is back`() {
        phone.problem = AnkiLookup.Problem("AnkiDroid isn't installed.", Fix.INSTALL_ANKI)
        start(deck = ""); share(Shared.Text("La noche estaba en calma."))
        until { !model.session.state.value.translating }
        click("Add sentence"); until { model.waitingCards.value.size == 1 }; ui.waitForIdle()
        shows("Kept for later"); shows("Kept until AnkiDroid is ready."); shows("Get AnkiDroid"); picture("text_kept")
        ui.onNodeWithContentDescription("Back").performClick(); ui.waitForIdle()
        shows("1 card waiting for AnkiDroid"); picture("home_waiting")
        click("Show"); captureScreenRoboImage("$IMAGES/waiting.png"); click("Close")
        phone.problem = null
        runBlocking { Settings(app).setTarget("es", CardTarget("Libros")) }
        ui.runOnIdle { model.refreshAnki() }
        until { model.waitingCards.value.isEmpty() }; ui.waitForIdle()
        assertEquals("shared text", phone.cards.single().first.source)
        shows("Added 1 card to Anki."); ui.onNodeWithText("Show").assertDoesNotExist()
    }

    @Test
    fun `text, photos and books come from other apps`() {
        start()
        share(Shared.Text("\"El mar estaba en calma.\"\n https://example.com"))
        until { model.session.state.value.run { tokens.isNotEmpty() && !translating } }; ui.waitForIdle()
        shows("(El mar estaba en calma.)"); picture("text_shared")
        ui.runOnIdle { model.setLanguage(JAPANESE) }; ui.waitForIdle()
        assertEquals(JAPANESE, model.session.state.value.language)
        ui.runOnIdle { model.setLanguage("es") }
        share(Shared.Text("https://example.com")); shows("That is a link, not text."); shows("Photo")
        share(Shared.Book(Uri.EMPTY)); until { model.reader.open != null }
        share(Shared.Photo(Uri.EMPTY)); until { model.photo.value.photo != null }
        assertNull(model.reader.open)
    }

    @Test
    fun `intents are read, but not a second time from the recent apps`() {
        val uri = Uri.parse("content://files/1")
        fun send(type: String) = Intent(Intent.ACTION_SEND).setType(type).putExtra(Intent.EXTRA_STREAM, uri)
        assertEquals(Shared.Book(uri), sharedIn(send("application/epub+zip")))
        assertEquals(Shared.Photo(uri), sharedIn(send("image/jpeg")))
        assertEquals(Shared.Book(uri), sharedIn(Intent(Intent.ACTION_VIEW).setDataAndType(uri, "application/pdf")))
        assertEquals(Shared.Text("Hola"), sharedIn(Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, "Hola")))
        assertNull(sharedIn(send("image/jpeg").addFlags(Intent.FLAG_ACTIVITY_LAUNCHED_FROM_HISTORY)))
        assertNull(sharedIn(Intent(Intent.ACTION_MAIN)))
    }

    @Test
    fun `the book is open at its place after Android closed the app`() {
        prepare()
        val restoring = StateRestorationTester(ui)
        restoring.setContent { AppTheme { App(model) } }
        until { model.needsSetup.value != null }
        share(Shared.Book(Uri.EMPTY)); until { model.reader.open != null }; ui.waitForIdle()
        val place = ui.runOnIdle { model.reader.run { goTo(open!!.book.positionAt(1_500)); position } }
        val info = File(app.filesDir, "books").listFiles()!!.single().resolve("info.properties")
        until { "distance=0" !in info.readText() }
        model = MinerViewModel(app, phone) // a new process knows nothing
        restoring.emulateSavedInstanceStateRestore()
        until { model.reader.open != null }; ui.waitForIdle()
        assertEquals(place, model.reader.position)
        until { ui.onAllNodesWithTag("page").fetchSemanticsNodes().isNotEmpty() }
    }
}
