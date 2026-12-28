package app.immersiontools

import app.immersiontools.core.ENGLISH
import app.immersiontools.core.Translator
import com.google.mlkit.common.model.DownloadConditions
import com.google.mlkit.common.model.RemoteModelManager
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

/** On-device translation into [into]; each language's model is downloaded on first use. */
class PhoneTranslator(private val into: (language: String) -> String) : Translator, AutoCloseable {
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
        val pair = pair(language)
        if (pair in ready || !fetching.add(pair)) return
        client(language).downloadModelIfNeeded(DownloadConditions.Builder().requireWifi().build())
            .addOnFailureListener { fetching -= pair }
    }

    /** Get the model for a language onto the phone. ML Kit waits silently when offline, hence the timeout. */
    suspend fun prepare(language: String) = preparing.withLock {
        if (pair(language) in ready) return@withLock
        // English is part of ML Kit; every other language is a model of its own.
        val present = listOf(language, into(language)).filter { it != ENGLISH }.all {
            RemoteModelManager.getInstance().isModelDownloaded(TranslateRemoteModel.Builder(it).build()).await()
        }
        try {
            _downloading.value = !present
            withTimeoutOrNull(DOWNLOAD_TIMEOUT_MS) {
                client(language).downloadModelIfNeeded(DownloadConditions.Builder().build()).await()
                ready += pair(language)
            } ?: error("the language model could not be downloaded. Check the internet connection.")
        } finally {
            _downloading.value = false
        }
    }

    private fun client(language: String) = clients.getOrPut(pair(language)) {
        Translation.getClient(
            TranslatorOptions.Builder()
                .setSourceLanguage(language) // ML Kit uses the same codes as the app
                .setTargetLanguage(into(language))
                .build()
        )
    }

    private fun pair(language: String) = "$language>${into(language)}"

    override fun close() {
        clients.values.forEach { it.close() }
        clients.clear()
    }
}
