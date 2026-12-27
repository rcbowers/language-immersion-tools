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
import app.immersiontools.core.book.Library
import app.immersiontools.core.log.Material
import app.immersiontools.core.log.Place
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import java.io.File

/** The open photo and what is picked on it. Without a photo the camera is shown. */
data class PhotoState(
    val photo: Bitmap? = null,
    val placement: Placement? = null,
    val page: PageText? = null,
    val picked: Span? = null,
    val everPicked: Boolean = false,
    /** The picked text is open in place of the photo. */
    val showingText: Boolean = false,
    val reading: Boolean = false,
    /** How much has been read, from 0 to 1. */
    val progress: Float = 0f,
    val error: String? = null,
)

class MinerViewModel @JvmOverloads constructor(
    application: Application,
    private val services: Services = PhoneServices(application),
    clock: () -> Long = System::currentTimeMillis,
) : AndroidViewModel(application) {
    private val settings = Settings(application)
    val downloading = services.downloading
    val immersion = ImmersionModel(viewModelScope, services.vault, settings, File(application.filesDir, "immersion"), clock)
    val session: MiningSession = MiningSession(
        viewModelScope,
        services.translator,
        { card, language ->
            services.add(card, settings.target(language).first()).also { immersion.tracker.addCard(Place(language, Material.PHOTOS), card, it) }
        },
        onTranslated = ::translated,
    )

    val reader = ReaderModel(
        viewModelScope, services, settings, Library(File(application.filesDir, "books")), language = { _language.value }, immersion, clock,
    )

    private val _photo = MutableStateFlow(PhotoState())
    val photo: StateFlow<PhotoState> = _photo
    private val _language = MutableStateFlow(SPANISH)
    val language: StateFlow<String> = _language
    private val _anki = MutableStateFlow<AnkiLookup>(AnkiLookup.Loading)
    val anki: StateFlow<AnkiLookup> = _anki
    private var reading: Job? = null
    /** How the open photo is read, also when the language changes. */
    private var readFast = false

    init {
        viewModelScope.launch { _language.value = settings.language.first() }
    }

    // ---- photo ----------------------------------------------------------------
    fun open(uri: Uri, fast: Boolean) = read {
        readFast = fast
        services.loadPhoto(uri)
    }

    fun openFromGallery(uri: Uri) = read {
        readFast = settings.fastGallery.first()
        services.loadPhoto(uri)
    }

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

    /** Whether photos from the gallery are read fast. For new photos the shutter decides. */
    val fastGallery: Flow<Boolean> = settings.fastGallery

    fun setFastGallery(fast: Boolean) {
        viewModelScope.launch { settings.setFastGallery(fast) }
    }

    private fun read(load: suspend () -> Bitmap) {
        reading?.cancel()
        session.clear()
        _photo.update { PhotoState(it.photo, it.placement, everPicked = it.everPicked, reading = true) }
        reading = viewModelScope.launch {
            try {
                val photo = load()
                _photo.update { if (it.photo === photo) it else it.copy(photo = photo, placement = Placement(photo)) }
                val page = services.readPage(photo, _language.value, readFast) { done ->
                    _photo.update { if (it.reading && it.photo === photo) it.copy(progress = done) else it }
                }
                val error = if (page.words.isEmpty()) "No text found. Try closer, or with more light." else null
                _photo.update { it.copy(page = page, reading = false, error = error) }
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                _photo.update { it.copy(reading = false, error = "Could not read the photo: ${e.message}") }
            }
        }
    }

    private fun translated(words: String) = immersion.tracker.translateWord(Place(session.state.value.language, Material.PHOTOS), words)

    // ---- picking text ---------------------------------------------------------
    fun pickSentence(word: Int) = _photo.value.page?.let { pick(it.sentenceAt(word)) }

    fun pickWords(first: Int, last: Int) = _photo.value.page?.let { pick(it.between(first, last)) }

    fun unpick() {
        session.clear()
        _photo.update { it.copy(picked = null, showingText = false) }
    }

    fun showText(show: Boolean) = _photo.update { it.copy(showingText = show && it.picked != null) }

    private fun pick(span: Span) {
        val page = _photo.value.page ?: return
        val same = span == _photo.value.picked // reopen it as it was left
        _photo.update { it.copy(picked = span, everPicked = true, showingText = true) }
        if (!same) session.setLine(page.textOf(span), page.language)
    }

    // ---- Anki -------------------------------------------------------------------
    fun target(language: String): Flow<CardTarget> = settings.target(language)

    fun refreshAnki() {
        viewModelScope.launch { _anki.value = services.lookupAnki() }
    }

    fun saveTarget(language: String, target: CardTarget) {
        viewModelScope.launch { settings.setTarget(language, target) }
    }

    /** Set the deck, and then add the card that was waiting for one. */
    fun chooseDeck(language: String, deck: String, thenAdd: MiningSession?) {
        viewModelScope.launch {
            settings.setTarget(language, settings.target(language).first().copy(deck = deck))
            thenAdd?.addCard()
        }
    }

    override fun onCleared() = services.close()
}
