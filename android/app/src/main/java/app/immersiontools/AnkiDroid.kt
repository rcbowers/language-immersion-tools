package app.immersiontools

import app.immersiontools.core.WordForms
import app.immersiontools.core.words.CardWords
import app.immersiontools.core.words.NoteSource
import app.immersiontools.core.words.readCardWords
import com.ichi2.anki.FlashCardsContract.Note
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.ensureActive
import android.content.Context
import android.content.pm.PackageManager
import androidx.core.content.ContextCompat
import app.immersiontools.core.AddResult
import app.immersiontools.core.AnkiStore
import app.immersiontools.core.CardTarget
import app.immersiontools.core.Fix
import app.immersiontools.core.MiningCard
import app.immersiontools.core.writeCard
import com.ichi2.anki.api.AddContentApi
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

const val ANKI_PERMISSION = AddContentApi.READ_WRITE_PERMISSION

/** Deck names, and the fields of each note type. */
data class AnkiChoices(val decks: List<String>, val noteTypes: Map<String, List<String>>)

/** What AnkiDroid answered when asked for its decks and note types. */
sealed interface AnkiLookup {
    data object Loading : AnkiLookup
    data class Found(val choices: AnkiChoices) : AnkiLookup
    data class Problem(val message: String, val fix: Fix = Fix.NONE) : AnkiLookup
}

class AnkiDroid(private val context: Context) {
    /** Why AnkiDroid can't be used right now, or null if it can. */
    fun problem(): AddResult.Failed? = when {
        AddContentApi.getAnkiDroidPackageName(context) != null -> null
        installed() -> AddResult.Failed("Turn on \"Enable AnkiDroid API\" in AnkiDroid's Advanced settings.", Fix.OPEN_ANKI, unavailable = true)
        else -> AddResult.Failed("AnkiDroid isn't installed. It is a free app that shows you your cards.", Fix.INSTALL_ANKI, unavailable = true)
    } ?: when {
        ContextCompat.checkSelfPermission(context, ANKI_PERMISSION) != PackageManager.PERMISSION_GRANTED ->
            AddResult.Failed("Immersion Tools needs permission to add cards to AnkiDroid.", Fix.GRANT_PERMISSION, unavailable = true)
        else -> null
    }

    suspend fun add(card: MiningCard, target: CardTarget): AddResult = withContext(Dispatchers.IO) {
        problem() ?: try {
            writeCard(ApiStore(AddContentApi(context)), card, target)
        } catch (_: RuntimeException) { // whatever its content provider throws
            AddResult.Failed("AnkiDroid isn't responding. Open it once.", Fix.OPEN_ANKI, unavailable = true)
        }
    }

    suspend fun readCards(search: String, field: String, language: String, onProgress: (Int, Int) -> Unit): CardsAnswer = withContext(Dispatchers.IO) {
        problem()?.let { return@withContext CardsAnswer.Problem(AnkiLookup.Problem(it.message, it.fix)) }
        try {
            val forms = WordForms.of(language) ?: return@withContext CardsAnswer.Found(CardWords())
            CardsAnswer.Found(readCardWords(Notes(context), search, field, language, forms) { done, total ->
                ensureActive()
                if (done % 20 == 0) onProgress(done, total)
            })
        } catch (e: CancellationException) {
            throw e
        } catch (_: RuntimeException) { // whatever its content provider throws
            CardsAnswer.Problem(AnkiLookup.Problem("AnkiDroid isn't responding. Open it once, then come back.", Fix.OPEN_ANKI))
        }
    }

    private fun installed() = try {
        context.packageManager.getPackageInfo(ANKI_PACKAGE, 0) != null
    } catch (_: PackageManager.NameNotFoundException) {
        false
    }

    suspend fun lookup(): AnkiLookup = withContext(Dispatchers.IO) {
        problem()?.let { return@withContext AnkiLookup.Problem(it.message, it.fix) }
        val silent = AnkiLookup.Problem("AnkiDroid isn't responding. Open it once, then come back.", Fix.OPEN_ANKI)
        try {
            val store = ApiStore(AddContentApi(context))
            val decks = store.decks() ?: return@withContext silent
            val types = store.noteTypes() ?: return@withContext silent
            AnkiLookup.Found(
                AnkiChoices(
                    decks.values.sorted(),
                    types.entries.sortedBy { it.value }.associate { (id, name) -> name to store.fields(id).orEmpty() },
                )
            )
        } catch (e: RuntimeException) { // whatever its content provider throws
            silent
        }
    }
}

private class ApiStore(private val api: AddContentApi) : AnkiStore {
    override fun decks(): Map<Long, String>? = api.deckList
    override fun noteTypes(): Map<Long, String>? = api.modelList
    override fun fields(noteType: Long): List<String>? = api.getFieldList(noteType)?.toList()
    override fun hasDuplicate(noteType: Long, firstField: String) = !api.findDuplicateNotes(noteType, firstField).isNullOrEmpty()
    override fun add(noteType: Long, deck: Long, fields: List<String>, tags: Set<String>) =
        api.addNote(noteType, deck, fields.toTypedArray(), tags) != null
}

private class Notes(context: Context) : NoteSource {
    private val resolver = context.contentResolver
    private val api = AddContentApi(context)

    // AnkiDroid answers null when nothing was found.
    override fun ids(search: String): Set<Long> = buildSet {
        resolver.query(Note.CONTENT_URI, arrayOf(Note._ID), search, null, null)?.use { while (it.moveToNext()) add(it.getLong(0)) }
    }

    override fun notes(search: String, each: (id: Long, noteType: Long, fields: List<String>) -> Unit) {
        resolver.query(Note.CONTENT_URI, arrayOf(Note._ID, Note.MID, Note.FLDS), search, null, null)?.use {
            while (it.moveToNext()) each(it.getLong(0), it.getLong(1), it.getString(2).orEmpty().split(FIELD_END))
        }
    }

    override fun fieldNames(noteType: Long): List<String> = api.getFieldList(noteType)?.toList().orEmpty()

    private companion object {
        const val FIELD_END = '\u001F'
    }
}
