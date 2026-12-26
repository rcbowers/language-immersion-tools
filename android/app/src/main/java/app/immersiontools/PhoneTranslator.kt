package app.immersiontools

import app.immersiontools.core.JAPANESE
import app.immersiontools.core.Translator
import com.google.mlkit.common.model.DownloadConditions
import com.google.mlkit.common.model.RemoteModelManager
import com.google.mlkit.nl.translate.TranslateLanguage
import com.google.mlkit.nl.translate.TranslateRemoteModel
import com.google.mlkit.nl.translate.Translation
import com.google.mlkit.nl.translate.TranslatorOptions
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.tasks.await
import kotlinx.coroutines.withTimeoutOrNull
import com.google.mlkit.nl.translate.Translator as MlKitTranslator

private const val DOWNLOAD_TIMEOUT_MS = 180_000L

/** On-device translation into English; each language's model is downloaded on first use. */
class PhoneTranslator : Translator, AutoCloseable {
    private val clients = mutableMapOf<String, MlKitTranslator>()
    private val ready = mutableSetOf<String>()
    private val fetching = mutableSetOf<String>()
    private val preparing = Mutex()
    private val _downloading = MutableStateFlow(false)
    /** Whether a model is being downloaded right now. */
    val downloading: StateFlow<Boolean> = _downloading

    override suspend fun translate(text: String, language: String): String {
        prepare(language)
        return client(language).translate(text).await()
    }

    /** Get the model for a language over Wi-Fi, without anything waiting for it, so that it is there when the connection isn't. */
    fun fetchQuietly(language: String) {
        if (language in ready || !fetching.add(language)) return
        client(language).downloadModelIfNeeded(DownloadConditions.Builder().requireWifi().build())
            .addOnFailureListener { fetching -= language }
    }

    /** Get the model for a language onto the phone. ML Kit waits silently when offline, hence the timeout. */
    suspend fun prepare(language: String) = preparing.withLock {
        if (language in ready) return@withLock
        val model = TranslateRemoteModel.Builder(code(language)).build()
        val present = RemoteModelManager.getInstance().isModelDownloaded(model).await()
        try {
            _downloading.value = !present
            withTimeoutOrNull(DOWNLOAD_TIMEOUT_MS) {
                client(language).downloadModelIfNeeded(DownloadConditions.Builder().build()).await()
                ready += language
            } ?: error("the language model could not be downloaded. Check the internet connection.")
        } finally {
            _downloading.value = false
        }
    }

    private fun code(language: String) = if (language == JAPANESE) TranslateLanguage.JAPANESE else TranslateLanguage.SPANISH

    private fun client(language: String) = clients.getOrPut(language) {
        Translation.getClient(
            TranslatorOptions.Builder()
                .setSourceLanguage(code(language))
                .setTargetLanguage(TranslateLanguage.ENGLISH)
                .build()
        )
    }

    override fun close() {
        clients.values.forEach { it.close() }
        clients.clear()
    }
}
