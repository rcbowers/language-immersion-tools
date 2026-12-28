package app.immersiontools.core

import app.immersiontools.core.log.objects
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONException
import org.json.JSONObject
import java.io.File
import java.io.IOException

/** A card that isn't in Anki yet. [problem] is why it was refused, if AnkiDroid could be asked. */
data class WaitingCard(val id: Long, val card: MiningCard, val language: String, val target: CardTarget, val problem: String = "")

/**
 * Adds cards with [write], and keeps them in [file] while AnkiDroid can't be used. A card leaves the file only once
 * AnkiDroid has it; if the app is closed in between, it is sent again and recognised as a duplicate.
 */
class CardQueue(
    private val file: File,
    private val currentTarget: suspend (language: String) -> CardTarget,
    private val io: CoroutineDispatcher = Dispatchers.IO,
    private val write: suspend (MiningCard, CardTarget) -> AddResult,
) {
    private val lock = Mutex()
    private var loaded = false
    private val _waiting = MutableStateFlow<List<WaitingCard>>(emptyList())
    val waiting: StateFlow<List<WaitingCard>> = _waiting

    suspend fun load() = lock.withLock { read() }

    suspend fun add(card: MiningCard, language: String): AddResult = lock.withLock {
        read()
        val target = currentTarget(language)
        val result = write(card, target)
        if (result !is AddResult.Failed || !result.unavailable) return result
        val waiting = _waiting.value
        if (waiting.none { it.card == card && it.language == language }) {
            try {
                keep(waiting + WaitingCard((waiting.maxOfOrNull { it.id } ?: 0) + 1, card, language, target))
            } catch (e: IOException) {
                return AddResult.Failed("${result.message} The card could not be kept: ${e.message}", result.fix)
            }
        }
        AddResult.Kept(result.message, result.fix)
    }

    /** Send what is waiting; gives how many cards are in Anki now. Stops when AnkiDroid can't be used. */
    suspend fun send(): Int = lock.withLock {
        read()
        var sent = 0
        for (item in _waiting.value) {
            var result = write(item.card, item.target)
            if (result is AddResult.Failed && result.fix in SETTINGS) { // set up differently by now, perhaps
                val now = currentTarget(item.language)
                if (now != item.target) result = write(item.card, now)
            }
            if (result is AddResult.Failed && result.unavailable) break
            val rest = _waiting.value
            // Also when the app is being closed: the card is in Anki.
            withContext(NonCancellable) {
                if (result is AddResult.Failed) keep(rest.map { if (it.id == item.id) it.copy(problem = result.message) else it })
                else keep(rest.filter { it.id != item.id }).also { sent++ }
            }
        }
        sent
    }

    suspend fun remove(id: Long) = lock.withLock {
        read()
        keep(_waiting.value.filter { it.id != id })
    }

    private suspend fun read() {
        if (loaded) return
        _waiting.value = withContext(io) {
            try {
                if (file.exists()) JSONArray(file.readText()).objects().map(::card) else emptyList()
            } catch (_: JSONException) {
                file.renameTo(File(file.path + ".damaged")) // never write over cards that can't be read
                emptyList()
            }
        }
        loaded = true
    }

    private suspend fun keep(cards: List<WaitingCard>) {
        withContext(io) {
            file.parentFile?.mkdirs()
            val partial = File(file.path + ".part")
            partial.writeText(JSONArray(cards.map(::json)).toString())
            if (!partial.renameTo(file)) throw IOException("${file.name} could not be replaced")
        }
        _waiting.value = cards
    }

    private fun json(item: WaitingCard) = JSONObject().put("id", item.id).put("language", item.language).put("problem", item.problem)
        .put("word", item.card.word).put("sentence", item.card.sentence).put("translation", item.card.translation).put("source", item.card.source)
        .put("start", item.card.wordSpan?.start ?: -1).put("end", item.card.wordSpan?.end ?: -1)
        .put("deck", item.target.deck).put("noteType", item.target.noteType)
        .put("sentenceField", item.target.sentenceField).put("translationField", item.target.translationField)

    private fun card(it: JSONObject) = WaitingCard(
        it.getLong("id"),
        MiningCard(
            it.getString("word"), it.getString("sentence"), it.getString("translation"),
            if (it.getInt("start") >= 0) Span(it.getInt("start"), it.getInt("end")) else null, it.getString("source"),
        ),
        it.getString("language"),
        CardTarget(it.getString("deck"), it.getString("noteType"), it.getString("sentenceField"), it.getString("translationField")),
        it.getString("problem"),
    )

    private companion object {
        val SETTINGS = setOf(Fix.CHOOSE_DECK, Fix.OPEN_SETTINGS)
    }
}
