package app.immersiontools

import android.content.Context
import android.graphics.Bitmap
import android.net.Uri
import app.immersiontools.core.AddResult
import app.immersiontools.core.CardTarget
import app.immersiontools.core.MiningCard
import app.immersiontools.core.PageText
import app.immersiontools.core.Translator
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.withContext

/** Everything outside the app that it depends on, so that tests can run without it. */
interface Services : AutoCloseable {
    val translator: Translator
    val downloading: StateFlow<Boolean>
    suspend fun loadPhoto(uri: Uri): Bitmap
    suspend fun readPage(photo: Bitmap, language: String, fast: Boolean, onProgress: (Float) -> Unit): PageText
    suspend fun add(card: MiningCard, target: CardTarget): AddResult
    suspend fun lookupAnki(): AnkiLookup
}

class PhoneServices(private val context: Context) : Services {
    private val anki = AnkiDroid(context)
    private val reader = AccurateReader(context)
    override val translator = PhoneTranslator()
    override val downloading = translator.downloading
    override suspend fun loadPhoto(uri: Uri) = withContext(Dispatchers.IO) { loadPhoto(context, uri) }
    override suspend fun readPage(photo: Bitmap, language: String, fast: Boolean, onProgress: (Float) -> Unit) =
        if (fast) readFast(photo, language) else reader.read(photo, language, onProgress)
    override suspend fun add(card: MiningCard, target: CardTarget) = anki.add(card, target)
    override suspend fun lookupAnki() = anki.lookup()
    override fun close() {
        translator.close()
        reader.close()
    }
}
