package app.immersiontools.core.log

import app.immersiontools.core.AddResult
import app.immersiontools.core.MiningCard
import app.immersiontools.core.SPANISH
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId

/**
 * Measures how the app is used. It is told what happens, and works out from [clock] what that adds up to.
 * To be used from one thread, like [app.immersiontools.core.MiningSession].
 */
class ActivityTracker(private val clock: () -> Long, private val zone: () -> ZoneId = ZoneId::systemDefault) {
    private class Stretch(val place: Place, val from: Long, val to: Long)

    private val _record = MutableStateFlow<List<Unlogged>>(emptyList())
    /** Everything that hasn't been logged. */
    val record: StateFlow<List<Unlogged>> = _record.asStateFlow()

    /** Time stops counting this long after the last activity, in milliseconds; null for never. */
    var idleAfter: Long? = 2 * 60_000L
        set(value) {
            update()
            field = value
        }

    /** Counted until here. */
    private var last = clock()
    private var touchedAt = last
    private var shownAt: Long? = null
    /** Time in a session that may still turn out too short to count. */
    private val held = mutableListOf<Stretch>()
    private var place = Place(SPANISH)
    /** The book being read aloud. */
    private var playing: Place? = null
    private val onScreen = PageTimer()
    private val heard = PageTimer()
    private var nextId = 0L
    /** What has a lower id is in a draft, or was; new activity isn't added to it. */
    private var firstOpen = 0L

    /** Whether time can be passing, so that [update] is worth calling now and then. */
    val counting get() = shownAt != null || playing != null

    /** The app came on the screen. */
    fun show() {
        update()
        if (shownAt != null) return // it was only rotated
        shownAt = last
        touchedAt = last
    }

    /** The app left the screen; when [rotating] it comes back at once. */
    fun hide(rotating: Boolean = false) {
        update()
        if (rotating) return
        shownAt = null
        held.clear()
    }

    fun touch() {
        update()
        touchedAt = last
    }

    fun goTo(place: Place) {
        if (place == this.place) return
        update()
        this.place = place
    }

    /** The [pages] of a book on the screen; null when something covers them. */
    fun showPages(book: String, pages: IntRange?) {
        update()
        onScreen.show(book, pages)
    }

    /** The book being read aloud, and the page the voice is on; null when it is silent. */
    fun play(book: Place?, page: Int? = null) {
        update()
        playing = book
        heard.show(book?.material?.id, page?.let { it..it })
    }

    /** A card was made; it only counts if it is new in Anki, or will be. Without a word it is about the sentence. */
    fun addCard(place: Place, card: MiningCard, result: AddResult) {
        if (result == AddResult.Added || result is AddResult.Kept) note(place) { it.copy(added = it.added + card.word.ifEmpty { card.sentence }) }
    }

    fun translateWord(place: Place, word: String) = note(place) { it.copy(translated = withoutRepeats(it.translated + word)) }

    /** Count the time until now. */
    fun update() {
        val from = last
        val now = clock()
        last = now
        if (now <= from) { // at the same moment, or the clock was set back
            touchedAt = minOf(touchedAt, now)
            shownAt = shownAt?.let { minOf(it, now) }
            return
        }
        val playing = playing
        val shownAt = shownAt
        if (shownAt == null) {
            if (playing == null) return
            count(Stretch(playing, from, now), heard = true)
            countPages(heard, playing, from, now) { tally, page -> tally.copy(heardPages = tally.heardPages + page) }
            return
        }
        val until = if (playing != null) now else minOf(now, idleAfter?.let { touchedAt + it } ?: now)
        if (playing != null) touchedAt = now // reading aloud is activity all the while
        if (until > from) {
            held += Stretch(place, from, until)
            countPages(onScreen, place, from, until) { tally, page -> tally.copy(pages = tally.pages + page) }
        }
        if (now - shownAt > SHORTEST_SESSION) {
            held.forEach { count(it, heard = false) }
            held.clear()
        }
    }

    // ---- logging ---------------------------------------------------------------

    /** Everything until now, for a draft. What happens from here on is kept apart from it. */
    fun close(): List<Unlogged> {
        update()
        _record.value = tidy(_record.value)
        firstOpen = nextId
        return _record.value
    }

    /** The activity in [ids] was written to [part]. It is forgotten once that is so for all that are [needed]. */
    fun markDone(ids: Set<Long>, part: Part, needed: Set<Part>) {
        _record.value = _record.value.mapNotNull { item ->
            if (item.id !in ids) return@mapNotNull item
            item.copy(done = item.done + part).takeUnless { it.done.containsAll(needed) }
        }
    }

    /** Take back what was kept when the app was closed. */
    fun restore(kept: List<Unlogged>) {
        val now = _record.value
        val old = tidy(kept)
        firstOpen = nextId
        _record.value = old + now.map { it.copy(id = nextId++) }
    }

    /** One item for all that belongs together, without what is too old to be logged. */
    private fun tidy(record: List<Unlogged>): List<Unlogged> {
        val oldest = day(clock()).minusDays(KEPT_DAYS)
        return record.filter { it.day >= oldest }.groupBy { Triple(it.day, it.language, it.done) }.values.map { same ->
            same.first().copy(id = nextId++, tally = same.map { it.tally }.reduce(Tally::plus))
        }
    }

    // ---- counting ---------------------------------------------------------------

    private fun day(time: Long): LocalDate = Instant.ofEpochMilli(time).atZone(zone()).toLocalDate()

    private fun count(stretch: Stretch, heard: Boolean) {
        var from = stretch.from
        while (from < stretch.to) {
            val day = day(from)
            val midnight = day.plusDays(1).atStartOfDay(zone()).toInstant().toEpochMilli()
            val time = minOf(stretch.to, midnight) - from
            val material = stretch.place.material
            add(day, stretch.place.language, if (heard) 0 else time, material?.let {
                it.id to if (heard) MaterialTally(it.title, heardTime = time) else MaterialTally(it.title, time)
            })
            from += time
        }
    }

    private fun countPages(timer: PageTimer, place: Place, from: Long, to: Long, record: (MaterialTally, Int) -> MaterialTally) {
        val material = place.material ?: return
        for ((page, at) in timer.pass(material.id, from, to)) {
            add(day(at), place.language, 0, material.id to record(MaterialTally(material.title), page))
        }
    }

    private fun note(place: Place, change: (MaterialTally) -> MaterialTally) {
        val material = place.material ?: return
        add(day(clock()), place.language, 0, material.id to change(MaterialTally(material.title)))
    }

    private fun add(day: LocalDate, language: String, time: Long, material: Pair<String, MaterialTally>?) {
        val more = Tally(time, listOfNotNull(material).toMap())
        val open = _record.value.firstOrNull { it.id >= firstOpen && it.day == day && it.language == language }
        _record.value = if (open == null) _record.value + Unlogged(nextId++, day, language, more)
        else _record.value.map { if (it === open) it.copy(tally = it.tally + more) else it }
    }

    private companion object {
        const val SHORTEST_SESSION = 10_000L
        /** Only today and yesterday can be logged. */
        const val KEPT_DAYS = 7L
    }
}

/** How long each page has been there. Coming back to the same page goes on where it was, and counts it only once. */
private class PageTimer {
    private var book: String? = null
    private var visible = false
    private val times = mutableMapOf<Int, Long>()

    fun show(book: String?, pages: IntRange?) {
        visible = pages != null
        if (pages == null) return
        if (book != this.book) times.clear()
        this.book = book
        times.keys.retainAll { it in pages }
        for (page in pages) times.putIfAbsent(page, 0)
    }

    /** Let time pass; gives the pages that now count, and since when. */
    fun pass(book: String, from: Long, to: Long): List<Pair<Int, Long>> {
        if (!visible || book != this.book) return emptyList()
        return times.keys.toList().mapNotNull { page ->
            val before = times.getValue(page)
            times[page] = before + to - from
            if (before < LEAST && before + to - from >= LEAST) page to from + LEAST - before else null
        }
    }

    private companion object {
        const val LEAST = 8_000L
    }
}
