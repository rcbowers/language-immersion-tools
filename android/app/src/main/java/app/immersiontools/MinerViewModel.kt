package app.immersiontools

import android.app.Application
import android.graphics.Bitmap
import android.net.Uri
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import app.immersiontools.core.CardTarget
import app.immersiontools.core.MiningSession
import app.immersiontools.core.PageText
import app.immersiontools.core.SPANISH
import app.immersiontools.core.Span
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/** The open photo and what is picked on it. Without a photo the camera is shown. */
data class PhotoState(
    val photo: Bitmap? = null,
    val page: PageText? = null,
    val picked: Span? = null,
    val reading: Boolean = false,
    val error: String? = null,
)

class MinerViewModel(application: Application) : AndroidViewModel(application) {
    val settings = Settings(application)
    val anki = AnkiDroid(application)
    val translator = PhoneTranslator()
    val session = MiningSession(
        viewModelScope,
        translator,
        { card, language -> anki.add(card, settings.target(language).first()) },
    )

    private val _photo = MutableStateFlow(PhotoState())
    val photo: StateFlow<PhotoState> = _photo
    private val _language = MutableStateFlow(SPANISH)
    val language: StateFlow<String> = _language
    private var reading: Job? = null

    init {
        viewModelScope.launch { _language.value = settings.language.first() }
    }

    fun open(uri: Uri) = read { withContext(Dispatchers.IO) { loadPhoto(getApplication(), uri) } }

    fun closePhoto() {
        reading?.cancel()
        session.clear()
        _photo.value = PhotoState()
    }

    fun setLanguage(language: String) {
        if (language == _language.value) return
        _language.value = language
        viewModelScope.launch { settings.setLanguage(language) }
        _photo.value.photo?.let { photo -> read { photo } }
    }

    private fun read(load: suspend () -> Bitmap) {
        reading?.cancel()
        session.clear()
        _photo.update { PhotoState(photo = it.photo, reading = true) }
        reading = viewModelScope.launch {
            try {
                val bitmap = load()
                _photo.value = PhotoState(photo = bitmap, reading = true)
                val page = readPage(bitmap, _language.value)
                _photo.value = PhotoState(
                    bitmap, page, error = if (page.words.isEmpty()) "No text found. Try closer, with more light." else null
                )
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                _photo.update { it.copy(reading = false, error = "Could not read the photo: ${e.message}") }
            }
        }
    }

    fun pickSentence(word: Int) = _photo.value.page?.let { pick(it.sentenceAt(word)) }

    fun pickWords(first: Int, last: Int) = _photo.value.page?.let { pick(it.between(first, last)) }

    fun unpick() {
        session.clear()
        _photo.update { it.copy(picked = null) }
    }

    private fun pick(span: Span) {
        val page = _photo.value.page ?: return
        if (span == _photo.value.picked) return // keep the word already chosen in it
        _photo.update { it.copy(picked = span) }
        session.setLine(page.textOf(span), page.language)
    }

    fun saveTarget(language: String, target: CardTarget) {
        viewModelScope.launch { settings.setTarget(language, target) }
    }

    override fun onCleared() = translator.close()
}
