package app.immersiontools

import android.content.Context
import androidx.datastore.preferences.core.Preferences
import androidx.datastore.preferences.core.booleanPreferencesKey
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.intPreferencesKey
import androidx.datastore.preferences.core.stringPreferencesKey
import androidx.datastore.preferences.preferencesDataStore
import app.immersiontools.core.CardTarget
import app.immersiontools.core.SPANISH
import app.immersiontools.core.book.SpeechStyle
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.map

private val Context.store by preferencesDataStore("settings")
private val FAST_GALLERY = booleanPreferencesKey("fast_gallery")
private val LANGUAGE = stringPreferencesKey("language")

enum class PageColor(val label: String) { AUTO("Auto"), SEPIA("Sepia"), WHITE("White"), DARK("Dark") }

enum class Spacing(val label: String, val lines: Float) { TIGHT("Tight", 1.3f), NORMAL("Normal", 1.5f), WIDE("Wide", 1.8f) }

/** How books look. [textSize] is in sp. */
data class ReadingLook(
    val textSize: Int = 19,
    val serif: Boolean = true,
    val spacing: Spacing = Spacing.NORMAL,
    val color: PageColor = PageColor.AUTO,
) {
    companion object {
        val SIZES = 13..35
    }
}

private val TEXT_SIZE = intPreferencesKey("reading.text_size")
private val SERIF = booleanPreferencesKey("reading.serif")
private val SPACING = stringPreferencesKey("reading.spacing")
private val SPEED = intPreferencesKey("reading.speed")
private val PAGE_COLOR = stringPreferencesKey("reading.color")

/** The language last used, and where each language's cards go. */
class Settings(private val context: Context) {
    val language: Flow<String> = context.store.data.map { it[LANGUAGE] ?: SPANISH }

    suspend fun setLanguage(language: String) {
        context.store.edit { it[LANGUAGE] = language }
    }

    val fastGallery: Flow<Boolean> = context.store.data.map { it[FAST_GALLERY] ?: false }

    suspend fun setFastGallery(fast: Boolean) {
        context.store.edit { it[FAST_GALLERY] = fast }
    }

    val look: Flow<ReadingLook> = context.store.data.map { saved ->
        val defaults = ReadingLook()
        ReadingLook(
            saved[TEXT_SIZE]?.coerceIn(ReadingLook.SIZES) ?: defaults.textSize,
            saved[SERIF] ?: defaults.serif,
            Spacing.entries.firstOrNull { it.name == saved[SPACING] } ?: defaults.spacing,
            PageColor.entries.firstOrNull { it.name == saved[PAGE_COLOR] } ?: defaults.color,
        )
    }

    suspend fun setLook(look: ReadingLook) {
        context.store.edit {
            it[TEXT_SIZE] = look.textSize
            it[SERIF] = look.serif
            it[SPACING] = look.spacing.name
            it[PAGE_COLOR] = look.color.name
        }
    }

    /** How books in a language are read aloud. */
    fun speech(language: String): Flow<SpeechStyle> = context.store.data.map { saved ->
        SpeechStyle(saved[key(language, "voice")], (saved[SPEED] ?: SpeechStyle().speed).coerceIn(SpeechStyle.SPEEDS))
    }

    suspend fun setSpeed(speed: Int) {
        context.store.edit { it[SPEED] = speed }
    }

    suspend fun setVoice(language: String, voice: String) {
        context.store.edit { it[key(language, "voice")] = voice }
    }

    fun target(language: String): Flow<CardTarget> = context.store.data.map { saved ->
        val defaults = CardTarget()
        CardTarget(
            deck = saved[key(language, "deck")] ?: defaults.deck,
            noteType = saved[key(language, "note_type")] ?: defaults.noteType,
            sentenceField = saved[key(language, "sentence_field")] ?: defaults.sentenceField,
            translationField = saved[key(language, "translation_field")] ?: defaults.translationField,
        )
    }

    suspend fun setTarget(language: String, target: CardTarget) {
        context.store.edit {
            it[key(language, "deck")] = target.deck
            it[key(language, "note_type")] = target.noteType
            it[key(language, "sentence_field")] = target.sentenceField
            it[key(language, "translation_field")] = target.translationField
        }
    }

    private fun key(language: String, name: String): Preferences.Key<String> = stringPreferencesKey("$language.$name")
}
