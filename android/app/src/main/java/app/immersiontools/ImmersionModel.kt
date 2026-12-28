package app.immersiontools

import app.immersiontools.core.languageName
import android.net.Uri
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import app.immersiontools.core.log.ActivityFile
import app.immersiontools.core.log.ActivityTracker
import app.immersiontools.core.log.LogException
import app.immersiontools.core.log.LogFix
import app.immersiontools.core.log.LogTarget
import app.immersiontools.core.log.NotePlace
import app.immersiontools.core.log.NoteTable
import app.immersiontools.core.log.Part
import app.immersiontools.core.log.Place
import app.immersiontools.core.log.ScreenOff
import app.immersiontools.core.log.Summary
import app.immersiontools.core.log.Unlogged
import app.immersiontools.core.log.addRows
import app.immersiontools.core.log.addToNote
import app.immersiontools.core.log.decodeNote
import app.immersiontools.core.log.draftOf
import app.immersiontools.core.log.fillDate
import app.immersiontools.core.log.newNote
import app.immersiontools.core.log.notePath
import app.immersiontools.core.log.remaining
import app.immersiontools.core.log.summarize
import app.immersiontools.core.log.tablesIn
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import java.io.File
import java.io.IOException
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId

/** One of the boxes of a draft. [text] can be edited, [written] stays as it was made. [table] is the name of its table. */
class LogBox(val part: Part, val written: String, val table: String = "") {
    var text by mutableStateOf(written)
    /** The note it was added to, once that has happened. */
    var savedTo by mutableStateOf<String?>(null)
}

/** What can be logged for a language on a day. [goesTo] is the note. */
class LogDraft(val day: LocalDate, val language: String, val goesTo: String, val boxes: List<LogBox>)

/** The open log screen. */
class OpenLog(val today: LocalDate, val covers: List<Unlogged>, val drafts: List<LogDraft>, val shown: LogDraft?)

/** Keeps track of what is done in the app, and writes it to notes. */
class ImmersionModel(
    private val scope: CoroutineScope,
    private val vault: Vault,
    private val settings: Settings,
    private val folder: File,
    private val clock: () -> Long = System::currentTimeMillis,
) {
    val tracker = ActivityTracker(clock)
    private val file = ActivityFile(File(folder, "activity.json"))
    private val disk = Mutex()
    private var kept: List<Unlogged>? = null // null until the file has been read
    private var counting: Job? = null

    val options: Flow<ImmersionOptions> = settings.immersion
    /** Minutes not logged yet; null if there is nothing to log at all. */
    val waiting: Flow<Int?> = combine(tracker.record, settings.immersion, settings.logTargets) { record, options, targets ->
        val left = loggable(record).flatMap { (day, language) ->
            val parts = (targets[language] ?: LogTarget()).parts(options.screenOff)
            parts.map { it to summary(record, day, language, it, options.screenOff) }
        }
        if (left.all { (_, what) -> what.isEmpty }) null
        else left.filter { (part) -> part == Part.NOTE }.sumOf { (_, what) -> what.minutes + what.listeningMinutes }
    }.distinctUntilChanged()

    var log by mutableStateOf<OpenLog?>(null)
        private set
    var saving by mutableStateOf(false)
        private set
    var problem by mutableStateOf<LogProblem?>(null)
        private set
    /** Said once, after saving. */
    var message by mutableStateOf<String?>(null)
    var vaultState by mutableStateOf<VaultState?>(null)
        private set

    init {
        scope.launch {
            val saved = withContext(Dispatchers.IO) { file.read() }
            tracker.restore(saved)
            kept = saved
            keep()
        }
        scope.launch { settings.immersion.collect { tracker.idleAfter = it.idleMinutes?.let { minutes -> minutes * 60_000L } } }
        checkVault()
    }

    // ---- activity ----------------------------------------------------------------

    fun appShown() {
        tracker.show()
        count()
    }

    fun appHidden(rotating: Boolean) {
        tracker.hide(rotating)
        keep()
    }

    /** The book being read aloud and the page the voice is on, or null. */
    fun play(book: Place?, page: Int?) {
        tracker.play(book, page)
        if (book != null) count()
    }

    /** Count and keep the time while it passes. */
    private fun count() {
        if (counting?.isActive == true) return
        counting = scope.launch {
            while (tracker.counting) {
                delay(KEEP_EVERY_MS)
                keep()
            }
        }
    }

    /** Write down what has been done until now. */
    fun keep() {
        tracker.update()
        if (kept == null) return
        scope.launch {
            // Also when the app is being closed.
            withContext(NonCancellable) {
                disk.withLock {
                    val record = tracker.record.value
                    if (record === kept) return@withLock
                    try {
                        withContext(Dispatchers.IO) { file.write(record) }
                        kept = record
                    } catch (_: IOException) {
                        // Storage is full, perhaps; it is tried again soon.
                    }
                }
            }
        }
    }

    // ---- the draft ------------------------------------------------------------------

    private fun today(): LocalDate = Instant.ofEpochMilli(clock()).atZone(ZoneId.systemDefault()).toLocalDate()

    private fun loggable(record: List<Unlogged>): List<Pair<LocalDate, String>> {
        val yesterday = today().minusDays(1)
        return record.filter { it.day >= yesterday }.map { it.day to it.language }.distinct().sortedByDescending { it.first }
    }

    private fun summary(record: List<Unlogged>, day: LocalDate, language: String, part: Part, screenOff: ScreenOff): Summary =
        summarize(day, languageName(language), remaining(record, day, language, part), screenOff)

    /** Open the log screen, with the draft for [language] first if there is one. */
    fun openLog(language: String) {
        val covers = tracker.close()
        problem = null
        message = null
        scope.launch {
            val drafts = drafts(covers)
            log = OpenLog(today(), covers, drafts, drafts.firstOrNull { it.day == today() && it.language == language } ?: drafts.firstOrNull())
            refreshVault()
        }
    }

    /** The settings may have changed. What was typed stays. */
    fun refreshLog() {
        scope.launch {
            val open = log ?: return@launch
            val drafts = drafts(open.covers).map { new ->
                val old = open.drafts.firstOrNull { it.day == new.day && it.language == new.language } ?: return@map new
                LogDraft(new.day, new.language, new.goesTo, new.boxes.map { box ->
                    old.boxes.firstOrNull { it.part == box.part }?.takeIf { it.savedTo != null || it.text != it.written } ?: box
                })
            }
            val shown = open.shown
            log = OpenLog(open.today, open.covers, drafts, drafts.firstOrNull { it.day == shown?.day && it.language == shown.language } ?: drafts.firstOrNull())
            problem = null
            refreshVault()
        }
    }

    private suspend fun drafts(covers: List<Unlogged>): List<LogDraft> {
        val screenOff = settings.immersion.first().screenOff
        return loggable(covers).mapNotNull { (day, language) ->
            val target = settings.logTarget(language).first()
            val boxes = target.parts(screenOff).mapNotNull { part ->
                val summary = summary(covers, day, language, part, screenOff)
                draftOf(part, target, summary, screenOff).takeIf { it.isNotEmpty() }
                    ?.let { LogBox(part, it, target.tableFor(part)?.run { "${table.label} in $note".trim() }.orEmpty()) }
            }
            LogDraft(day, language, fillDate(target.note, day), boxes).takeIf { boxes.isNotEmpty() }
        }
    }

    fun show(draft: LogDraft) {
        log = log?.let { OpenLog(it.today, it.covers, it.drafts, draft) }
        problem = null
    }

    /** Leave without saving. */
    fun closeLog() {
        if (saving) return
        log = null
        problem = null
        keep()
    }

    /** Write what is in the boxes that aren't written yet. */
    fun save() {
        val open = log ?: return
        val draft = open.shown ?: return
        if (saving) return
        saving = true
        problem = null
        scope.launch {
            try {
                val target = settings.logTarget(draft.language).first()
                val options = settings.immersion.first()
                val needed = target.parts(options.screenOff)
                val ids = open.covers.filter { it.day == draft.day && it.language == draft.language }.map { it.id }.toSet()
                val problems = mutableListOf<LogProblem>()
                for (box in draft.boxes) {
                    if (box.savedTo != null || box.part !in needed) continue
                    try {
                        // Once a note is being written it is also marked as such, even if the app is closed now.
                        withContext(NonCancellable) {
                            if (box.text.isNotBlank()) box.savedTo = write(box, target, draft.day, options.vault)
                            tracker.markDone(ids, box.part, needed)
                        }
                    } catch (e: LogException) {
                        problems += LogProblem(e.message.orEmpty(), e.fix)
                    } catch (e: IOException) {
                        problems += LogProblem("Could not write to ${target.tableFor(box.part)?.note ?: draft.goesTo}: ${e.message}", LogFix.NONE)
                    }
                }
                val saved = draft.boxes.mapNotNull { it.savedTo }.distinct()
                if (problems.isEmpty()) {
                    // Nothing to write there, now or later.
                    for (part in needed - draft.boxes.map { it.part }.toSet()) tracker.markDone(ids, part, needed)
                    message = if (saved.isEmpty()) null else "Added to ${saved.joinToString(" and ")}"
                    log = null
                } else {
                    problem = LogProblem(problems.map { it.text }.distinct().joinToString("\n"), problems.firstNotNullOfOrNull { p -> p.fix.takeIf { it != LogFix.NONE } } ?: LogFix.NONE)
                }
                keep()
            } finally {
                saving = false
            }
        }
    }

    /** Add a box to its note; gives the path of that. */
    private suspend fun write(box: LogBox, target: LogTarget, day: LocalDate, vaultFolder: String): String {
        if (vaultFolder.isEmpty()) throw LogException("Choose your vault folder first.", LogFix.CHOOSE_FOLDER)
        val table = target.tableFor(box.part)
        if (box.part != Part.NOTE && table == null) throw LogException("Choose a table first.", LogFix.OPEN_SETTINGS)
        val path = notePath(if (table == null) fillDate(target.note, day) else table.note)
        val name = path.joinToString("/")
        if (table == null && "{date" in name) throw LogException("The date in $name isn't written in a way the app knows.", LogFix.OPEN_SETTINGS)
        vault.nameOf(vaultFolder) // or it says what is wrong with the folder
        val before = vault.read(vaultFolder, path)
        val after = try {
            val note = before?.let(::decodeNote)
            when {
                table != null -> addRows(note ?: throw LogException("This note isn't in the vault any more.", LogFix.OPEN_SETTINGS), table.table, box.text, table.top)
                note == null || (note.isBlank() && target.place == NotePlace.HEADING) -> newNote(box.text, target.place, target.heading)
                else -> addToNote(note, box.text, target.place, target.heading)
            }
        } catch (e: LogException) {
            throw LogException("$name: ${e.message}", e.fix)
        }
        if (before != null) withContext(Dispatchers.IO) { keepCopy(path.last(), before) }
        vault.write(vaultFolder, path, after.toByteArray())
        return name
    }

    /** Notes as they were before the app changed them. */
    private fun keepCopy(name: String, data: ByteArray) {
        val copies = File(folder, "copies").apply { mkdirs() }
        val copy = generateSequence(clock()) { it + 1 }.map { File(copies, "%015d %s".format(it, name)) }.first { !it.exists() }
        copy.writeBytes(data)
        copies.listFiles().orEmpty().sortedByDescending { it.name }.drop(COPIES).forEach { it.delete() }
    }

    // ---- settings ---------------------------------------------------------------------

    fun setOptions(change: (ImmersionOptions) -> ImmersionOptions) {
        scope.launch { settings.setImmersion(change) }
    }

    fun target(language: String): Flow<LogTarget> = settings.logTarget(language)

    fun setTarget(language: String, target: LogTarget) {
        scope.launch { settings.setLogTarget(language, target) }
    }

    fun chooseFolder(uri: Uri) {
        scope.launch {
            try {
                vault.keep(uri, settings.immersion.first().vault)
                settings.setImmersion { it.copy(vault = uri.toString()) }
                problem = null
            } catch (e: IOException) {
                vaultState = VaultState.Lost(e.message.orEmpty())
                return@launch
            }
            refreshVault()
        }
    }

    fun checkVault() {
        scope.launch { refreshVault() }
    }

    private suspend fun refreshVault() {
        val chosen = settings.immersion.first().vault
        vaultState = if (chosen.isEmpty()) VaultState.NotChosen else try {
            VaultState.Found(vault.nameOf(chosen))
        } catch (e: IOException) {
            VaultState.Lost(e.message.orEmpty())
        }
    }

    /** Folders and Markdown notes, folders first. */
    suspend fun browse(path: List<String>): List<VaultEntry> = vault.list(settings.immersion.first().vault, path)
        .filter { if (it.isFolder) !it.name.startsWith(".") else it.name.endsWith(".md", ignoreCase = true) }
        .sortedWith(compareBy<VaultEntry> { !it.isFolder }.thenBy(String.CASE_INSENSITIVE_ORDER) { it.name })

    suspend fun tables(note: String): List<NoteTable> {
        val data = vault.read(settings.immersion.first().vault, notePath(note)) ?: throw LogException("$note isn't in the vault any more.")
        return withContext(Dispatchers.Default) {
            tablesIn(decodeNote(data))
        }
    }

    private companion object {
        const val KEEP_EVERY_MS = 15_000L
        const val COPIES = 50
    }
}

class LogProblem(val text: String, val fix: LogFix)

/** The vault folder: whether there is one, and whether it can still be used. */
sealed interface VaultState {
    data object NotChosen : VaultState
    data class Found(val name: String) : VaultState
    data class Lost(val problem: String) : VaultState
}
