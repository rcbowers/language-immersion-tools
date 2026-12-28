package app.immersiontools.core

import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONException
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder

/** Google Translate into [into], through the same free service as the desktop app's `googletrans`. */
class GoogleTranslator(private val into: (language: String) -> String = { ENGLISH }, private val address: String = "https://translate.googleapis.com/translate_a/single") : Translator {
    override suspend fun translate(text: String, language: String): String = withContext(Dispatchers.IO) {
        val connection = URL("$address?client=gtx&sl=${code(language)}&tl=${code(into(language))}&dt=t").openConnection() as HttpURLConnection
        try {
            connection.connectTimeout = 3_000
            connection.readTimeout = 5_000
            connection.doOutput = true // sends it as a POST, which has no limit on length
            connection.outputStream.use { it.write("q=${URLEncoder.encode(text, "UTF-8")}".toByteArray()) }
            if (connection.responseCode != 200) throw IOException("Google Translate answered ${connection.responseCode}")
            parse(connection.inputStream.use { it.readBytes().decodeToString() })
        } finally {
            connection.disconnect()
        }
    }

    private fun code(language: String) = if (language == CHINESE) "zh-CN" else language

    /** The answer starts with a list of sentences, each a list that starts with its translation. */
    private fun parse(answer: String): String = try {
        val sentences = JSONArray(answer).getJSONArray(0)
        (0 until sentences.length()).joinToString("") { i -> sentences.getJSONArray(i).let { if (it.isNull(0)) "" else it.getString(0) } }.trim()
    } catch (e: JSONException) {
        throw IOException("Google Translate gave an unexpected answer", e)
    }
}

private const val PAUSE_MS = 30_000L

/** Asks [online], and [offline] when that doesn't work. [onOnline] is told the language of what [online] translated. */
class OnlineFirst(
    private val online: Translator,
    private val offline: Translator,
    private val onOnline: (language: String) -> Unit = {},
    private val clock: () -> Long = System::currentTimeMillis,
) : Translator {
    private var pausedUntil = 0L // so that not every tap waits for a bad connection

    override suspend fun translate(text: String, language: String): String {
        if (clock() >= pausedUntil) {
            try {
                val translation = online.translate(text, language)
                onOnline(language)
                if (translation.isNotBlank()) return translation
            } catch (e: CancellationException) {
                throw e
            } catch (_: Exception) {
                pausedUntil = clock() + PAUSE_MS
            }
        }
        return offline.translate(text, language)
    }
}
