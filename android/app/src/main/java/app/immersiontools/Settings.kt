package app.immersiontools

import app.immersiontools.core.words.CardLevel
import app.immersiontools.core.words.KnownChoices
import java.util.Locale
import app.immersiontools.core.ENGLISH
import app.immersiontools.core.LANGUAGES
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
import app.immersiontools.core.log.LogTarget
import app.immersiontools.core.log.ScreenOff
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.map

private val Context.store by preferencesDataStore("settings")
private val FAST_GALLERY = booleanPreferencesKey("fast_gallery")
private val LANGUAGE = stringPreferencesKey("language")
private val SPOKEN = stringPreferencesKey("spoken")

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

/** What counts as immersion, and the vault it is logged in. */
data class ImmersionOptions(
    /** Whether the app offers to log it. */
    val enabled: Boolean = false,
    /** Time stops counting after this long without activity; null for never. */
    val idleMinutes: Int? = 2,
    val screenOff: ScreenOff = ScreenOff.SEPARATE,
    /** The address of the folder; blank if none has been chosen. */
    val vault: String = "",
) {
    companion object {
        val IDLE = listOf(1, 2, 5, 10, null)
    }
}

private val IDLE_MINUTES = intPreferencesKey("immersion.idle_minutes") // 0 for never
private val SCREEN_OFF = stringPreferencesKey("immersion.screen_off")
private val LOGGING = booleanPreferencesKey("immersion.enabled")
private val SETUP_DONE = booleanPreferencesKey("setup_done")
private val VAULT = stringPreferencesKey("immersion.vault")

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

    /** What to translate into: the phone's language, until another is chosen. */
    val spoken: Flow<String> = context.store.data.map { saved ->
        (saved[SPOKEN] ?: Locale.getDefault().language).takeIf { it in LANGUAGES } ?: ENGLISH
    }

    suspend fun setSpoken(language: String) {
        context.store.edit { it[SPOKEN] = language }
    }

    /** Whether someone new still has to be asked for the basics. Who has any settings already isn't new. */
    suspend fun needsSetup(): Boolean =
        context.store.edit { if (it[SETUP_DONE] == null) it[SETUP_DONE] = it.asMap().isNotEmpty() }[SETUP_DONE] == false

    suspend fun setSetupDone(done: Boolean) {
        context.store.edit { it[SETUP_DONE] = done }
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

    val immersion: Flow<ImmersionOptions> = context.store.data.map(::immersion)

    suspend fun setImmersion(change: (ImmersionOptions) -> ImmersionOptions) {
        context.store.edit {
            val options = change(immersion(it))
            it[LOGGING] = options.enabled
            it[IDLE_MINUTES] = options.idleMinutes ?: 0
            it[SCREEN_OFF] = options.screenOff.name
            it[VAULT] = options.vault
        }
    }

    private fun immersion(saved: Preferences): ImmersionOptions {
        val defaults = ImmersionOptions()
        return ImmersionOptions(
            saved[LOGGING] ?: !saved[VAULT].isNullOrEmpty(), // who chose a vault before there was a switch uses it
            if (saved[IDLE_MINUTES] == null) defaults.idleMinutes else saved[IDLE_MINUTES]?.takeIf { it > 0 },
            ScreenOff.entries.firstOrNull { it.name == saved[SCREEN_OFF] } ?: defaults.screenOff,
            saved[VAULT] ?: defaults.vault,
        )
    }

    /** Where each language's log goes. */
    val logTargets: Flow<Map<String, LogTarget>> = context.store.data.map { saved -> LANGUAGES.associateWith { logTarget(saved, it) } }

    fun logTarget(language: String): Flow<LogTarget> = context.store.data.map { logTarget(it, language) }

    private fun logTarget(saved: Preferences, language: String) = LogTarget.fromJson(saved[key(language, "log")].orEmpty())

    suspend fun setLogTarget(language: String, target: LogTarget) {
        context.store.edit { it[key(language, "log")] = target.toJson() }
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

    /** What counts as known in each language. */
    fun known(language: String): Flow<KnownChoices> = context.store.data.map { saved ->
        val defaults = KnownChoices()
        KnownChoices(
            saved[key(language, "known_cards")]?.toBoolean() ?: defaults.cardWords,
            saved[key(language, "known_sentences")]?.toBoolean() ?: defaults.sentenceWords,
            saved[key(language, "known_common")]?.toIntOrNull() ?: defaults.commonLimit,
            CardLevel.entries.firstOrNull { it.name == saved[key(language, "known_level")] } ?: defaults.cards,
            saved[key(language, "known_deck")] ?: defaults.deck,
        )
    }

    suspend fun setKnown(language: String, choices: KnownChoices) {
        context.store.edit {
            it[key(language, "known_cards")] = choices.cardWords.toString()
            it[key(language, "known_sentences")] = choices.sentenceWords.toString()
            it[key(language, "known_common")] = choices.commonLimit.toString()
            it[key(language, "known_level")] = choices.cards.name
            it[key(language, "known_deck")] = choices.deck
        }
    }

    private fun key(language: String, name: String): Preferences.Key<String> = stringPreferencesKey("$language.$name")
}
