package app.immersiontools

import app.immersiontools.core.ENGLISH
import app.immersiontools.core.translationLanguage
import android.content.Context
import android.graphics.Bitmap
import android.net.Uri
import app.immersiontools.core.AddResult
import app.immersiontools.core.CardTarget
import app.immersiontools.core.GoogleTranslator
import app.immersiontools.core.MiningCard
import app.immersiontools.core.OnlineFirst
import app.immersiontools.core.PageText
import app.immersiontools.core.Translator
import app.immersiontools.core.book.PdfSource
import app.immersiontools.core.book.Speaker
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.withContext
import java.io.File

/** Everything outside the app that it depends on, so that tests can run without it. */
interface Services : AutoCloseable {
    val translator: Translator
    val downloading: StateFlow<Boolean>
    /** What the user speaks, which is translated into. */
    var spoken: String
    val speaker: Speaker
    /** The Obsidian notes that logs are written to. */
    val vault: Vault
    /** Show on the lock screen what is being listened to; null when it is over. */
    fun showListening(listening: Listening?)
    suspend fun loadPhoto(uri: Uri): Bitmap
    suspend fun readPage(photo: Bitmap, language: String, fast: Boolean, onProgress: (Float) -> Unit): PageText
    /** Copy the file at [uri] to [target]; gives its name. */
    suspend fun copyBook(uri: Uri, target: File): String
    fun openPdf(file: File): PdfSource
    suspend fun add(card: MiningCard, target: CardTarget): AddResult
    suspend fun lookupAnki(): AnkiLookup
}

class PhoneServices(private val context: Context) : Services {
    private val anki = AnkiDroid(context)
    private val reader = AccurateReader(context)
    @Volatile
    override var spoken = ENGLISH
    private val into = { learning: String -> translationLanguage(learning, spoken) }
    private val offline = PhoneTranslator(into)
    override val translator = OnlineFirst(GoogleTranslator(into), offline, onOnline = offline::fetchQuietly)
    override val downloading = offline.downloading
    override val speaker = PhoneSpeaker(context)
    override val vault = PhoneVault(context)
    override fun showListening(listening: Listening?) = ListeningService.show(context, listening)
    override suspend fun loadPhoto(uri: Uri) = withContext(Dispatchers.IO) { loadPhoto(context, uri) }
    override suspend fun readPage(photo: Bitmap, language: String, fast: Boolean, onProgress: (Float) -> Unit) =
        if (fast) readFast(photo, language) else reader.read(photo, language, onProgress)
    override suspend fun copyBook(uri: Uri, target: File) = withContext(Dispatchers.IO) { copyBook(context, uri, target) }
    override fun openPdf(file: File) = MuPdfSource(file)
    override suspend fun add(card: MiningCard, target: CardTarget) = anki.add(card, target)
    override suspend fun lookupAnki() = anki.lookup()
    override fun close() {
        showListening(null)
        speaker.close()
        offline.close()
        reader.close()
    }
}
