package app.immersiontools

import android.content.Context
import androidx.datastore.preferences.core.Preferences
import androidx.datastore.preferences.core.booleanPreferencesKey
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.stringPreferencesKey
import androidx.datastore.preferences.preferencesDataStore
import app.immersiontools.core.CardTarget
import app.immersiontools.core.SPANISH
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.map

private val Context.store by preferencesDataStore("settings")
private val FAST_GALLERY = booleanPreferencesKey("fast_gallery")
private val LANGUAGE = stringPreferencesKey("language")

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
