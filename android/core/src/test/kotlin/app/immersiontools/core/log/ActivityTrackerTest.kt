package app.immersiontools.core.log

import app.immersiontools.core.AddResult
import app.immersiontools.core.JAPANESE
import app.immersiontools.core.MiningCard
import app.immersiontools.core.SPANISH
import java.io.File
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.ZoneId
import kotlin.io.path.createTempDirectory
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertTrue

class ActivityTrackerTest {
    private val zone = ZoneId.of("America/Los_Angeles")
    private val today = LocalDate.of(2026, 12, 27)
    private var now = at("2026-12-27T10:00")
    private val book = Place(SPANISH, Material("b1", "Relato de un náufrago"))
    private val photos = Place(SPANISH, Material.PHOTOS)

    private fun at(time: String) = LocalDateTime.parse(time).atZone(zone).toInstant().toEpochMilli()
    private fun tracker() = ActivityTracker({ now }) { zone }
    private fun pass(seconds: Int) { now += seconds * 1000L }

    /** Use the app for a while without ever going idle. */
    private fun ActivityTracker.use(seconds: Int) = repeat(seconds) { pass(1); touch() }
    private fun ActivityTracker.tally(day: LocalDate = today, language: String = SPANISH, part: Part = Part.NOTE): Tally {
        update()
        return remaining(record.value, day, language, part)
    }
    private fun card(word: String, sentence: String = "La balsa.") = MiningCard(word, sentence, "x")
    private val Tally.seconds get() = time / 1000
    private fun Tally.of(place: Place) = materials[place.material!!.id] ?: MaterialTally("")

    @Test
    fun `sessions of up to ten seconds don't count, longer ones count whole`() {
        val t = tracker()
        t.show(); pass(10); t.hide()
        assertEquals(0, t.tally().time)
        t.show(); pass(10); t.update(); assertEquals(0, t.tally().time); pass(1); t.hide()
        assertEquals(11, t.tally().seconds)
        pass(500); t.show(); pass(5); t.hide()
        assertEquals(11, t.tally().seconds) // neither the short one nor the time away
    }

    @Test
    fun `rotating doesn't end a session`() {
        val t = tracker()
        t.show(); pass(6); t.hide(rotating = true); t.show(); pass(6); t.hide()
        assertEquals(12, t.tally().seconds)
        t.show(); pass(6); t.hide(); t.show(); pass(6); t.hide() // leaving does
        assertEquals(12, t.tally().seconds)
    }

    @Test
    fun `sessions are split at midnight`() {
        now = at("2026-12-27T23:59:56")
        val t = tracker()
        t.goTo(book); t.show(); pass(11); t.hide()
        assertEquals(4, t.tally().seconds)
        assertEquals(7, t.tally(today.plusDays(1)).seconds)
        assertEquals(7_000, t.tally(today.plusDays(1)).of(book).time)
    }

    @Test
    fun `the day is the local one, also when the clocks change`() {
        now = at("2026-10-31T23:00")
        val t = tracker().apply { idleAfter = null }
        t.show(); now = at("2026-11-02T00:00"); t.hide()
        assertEquals(3600, t.tally(LocalDate.of(2026, 10, 31)).seconds)
        assertEquals(25 * 3600, t.tally(LocalDate.of(2026, 11, 1)).seconds)
    }

    @Test
    fun `time stops two minutes after the last touch and goes on with the next`() {
        val t = tracker()
        t.show(); pass(30); t.touch(); pass(1000); t.update(); pass(1000); t.touch()
        assertEquals(30 + 120, t.tally().seconds)
        pass(10); t.hide()
        assertEquals(160, t.tally().seconds)
    }

    @Test
    fun `the idle time can be chosen`() {
        for ((minutes, seconds) in listOf(1 to 60, 2 to 120, 5 to 300, 10 to 600, null to 3600)) {
            val t = tracker().apply { idleAfter = minutes?.let { it * 60_000L } }
            t.show(); pass(3600); t.hide()
            assertEquals(seconds.toLong(), t.tally().seconds, "$minutes")
        }
    }

    @Test
    fun `reading aloud is activity while it plays`() {
        val t = tracker()
        t.goTo(book); t.show(); t.play(book, 1); pass(1800)
        assertEquals(1800, t.tally().seconds)
        t.play(null); pass(1000); t.hide()
        assertEquals(1800 + 120, t.tally().of(book).time / 1000)
        assertEquals(0, t.tally().of(book).heardTime)
    }

    @Test
    fun `time goes to the book, the photos, or only the total`() {
        val t = tracker()
        t.show(); t.use(20); t.goTo(book); t.use(60); t.goTo(photos); t.use(30); t.goTo(Place(JAPANESE)); t.use(15); t.hide()
        assertEquals(110, t.tally().seconds)
        assertEquals(60_000, t.tally().of(book).time); assertEquals(30_000, t.tally().of(photos).time)
        assertEquals(15, t.tally(language = JAPANESE).seconds)
    }

    @Test
    fun `a page counts after eight seconds, and skipped ones don't`() {
        val t = tracker()
        t.goTo(book); t.show()
        t.showPages("b1", 1..1); pass(8)
        t.showPages("b1", 2..2); pass(7)
        t.showPages("b1", 50..50); pass(9) // a jump
        t.showPages("b1", 51..51); pass(3); t.showPages("b1", 51..52); pass(5) // 51 went on over two screens
        t.hide()
        assertEquals(setOf(1, 50, 51), t.tally().of(book).pages)
        t.show(); t.use(3)
        assertEquals(setOf(1, 50, 51, 52), t.tally().of(book).pages)
    }

    @Test
    fun `a page that is covered or left alone isn't read`() {
        val t = tracker()
        t.goTo(book); t.show(); t.showPages("b1", 1..1); pass(5)
        t.showPages("b1", null); t.use(60) // searching
        t.showPages("b1", 1..1); pass(2); t.goTo(Place(SPANISH)); t.use(60) // settings
        assertTrue(t.tally().of(book).pages.isEmpty())
        t.goTo(book); pass(1)
        assertEquals(setOf(1), t.tally().of(book).pages)
        pass(118); t.showPages("b1", 2..2); pass(600) // idle a second later
        assertEquals(setOf(1), t.tally().of(book).pages)
    }

    @Test
    fun `listening counts apart while the app isn't on the screen`() {
        val t = tracker()
        t.goTo(book); t.show(); t.showPages("b1", 3..3); t.play(book, 3); pass(60); t.hide()
        t.play(book, 4); pass(7); t.play(book, 5); pass(600)
        t.play(null); pass(600); t.show(); pass(5)
        val tally = t.tally().of(book)
        assertEquals(60_000, tally.time); assertEquals(607_000, tally.heardTime)
        assertEquals(setOf(3), tally.pages); assertEquals(setOf(5), tally.heardPages)
        assertEquals(60, t.tally().seconds)
    }

    @Test
    fun `translated words don't repeat, and belong to their material`() {
        val t = tracker()
        for (word in listOf("Balsa", "remo", "balsa")) t.translateWord(book, word)
        t.translateWord(photos, "remo"); t.addCard(book, card("balsa"), AddResult.Added)
        val summary = summarize(today, "Spanish", t.tally(), ScreenOff.SEPARATE)
        assertEquals(listOf("Balsa", "remo"), summary.translated)
        assertEquals(listOf("balsa"), summary.added)
        assertEquals(listOf("remo"), summary.photos!!.translated)
    }

    @Test
    fun `only cards that are new in Anki count, sentences by their text`() {
        val t = tracker()
        t.addCard(book, card("balsa"), AddResult.Added); t.addCard(book, card("remo"), AddResult.Duplicate)
        t.addCard(photos, card("mar"), AddResult.Failed("no")); t.addCard(photos, card(""), AddResult.Added)
        assertEquals(listOf("balsa", "La balsa."), summarize(today, "Spanish", t.tally(), ScreenOff.SEPARATE).added)
    }

    @Test
    fun `a second log has only what came after the first`() {
        val t = tracker()
        t.goTo(book); t.show(); t.showPages("b1", 1..1); t.use(60)
        val first = t.close()
        t.goTo(Place(SPANISH)); t.use(30); t.translateWord(book, "remo") // while the draft is open
        t.markDone(first.map { it.id }.toSet(), Part.NOTE, setOf(Part.NOTE))
        assertEquals(30, t.tally().seconds)
        t.goTo(book); t.showPages("b1", 1..1); t.use(20) // still on the page that was logged
        t.showPages("b1", 2..2); t.use(10); t.hide()
        assertEquals(60, t.tally().seconds)
        assertEquals(setOf(2), t.tally().of(book).pages)
        assertEquals(listOf("remo"), t.tally().of(book).translated)
    }

    @Test
    fun `a draft that isn't saved leaves everything to be logged`() {
        val t = tracker()
        t.goTo(book); t.show(); t.use(60); t.close(); t.use(30)
        assertEquals(90, t.tally().seconds)
        t.close(); t.use(10); t.close()
        assertEquals(1, t.record.value.size)
        assertEquals(100, t.tally().seconds)
    }

    @Test
    fun `when one of two writes fails only that one is left`() {
        val t = tracker()
        val both = setOf(Part.NOTE, Part.TABLE)
        t.goTo(book); t.show(); t.use(60)
        val ids = t.close().map { it.id }.toSet()
        t.markDone(ids, Part.NOTE, both)
        t.use(30)
        assertEquals(30, t.tally().seconds); assertEquals(90, t.tally(part = Part.TABLE).seconds)
        val all = t.close()
        assertEquals(30, t.tally().seconds); assertEquals(90, t.tally(part = Part.TABLE).seconds)
        val later = all.map { it.id }.toSet()
        t.markDone(later, Part.TABLE, both); assertEquals(30, t.tally().seconds)
        t.markDone(later, Part.NOTE, both); assertTrue(t.record.value.isEmpty())
    }

    @Test
    fun `yesterday and the other language are logged by themselves`() {
        now = at("2026-12-26T12:00")
        val t = tracker()
        t.show(); t.use(60); t.hide()
        now = at("2026-12-27T12:00")
        t.show(); t.use(20); t.goTo(Place(JAPANESE)); t.use(40)
        val spanish = t.close().filter { it.day == today && it.language == SPANISH }.map { it.id }.toSet()
        t.markDone(spanish, Part.NOTE, setOf(Part.NOTE))
        assertEquals(0, t.tally().seconds); assertEquals(40, t.tally(language = JAPANESE).seconds)
        assertEquals(60, t.tally(today.minusDays(1)).seconds)
    }

    @Test
    fun `a clock that is set back adds nothing and doesn't stop the count`() {
        val t = tracker()
        t.show(); t.use(60); pass(-3600); t.update()
        assertEquals(60, t.tally().seconds)
        t.use(20); assertEquals(80, t.tally().seconds)
    }

    @Test
    fun `activity is there again after the app was killed`() {
        val file = ActivityFile(File(createTempDirectory().toFile(), "log/activity.json"))
        assertTrue(file.read().isEmpty())
        val before = tracker()
        before.goTo(book); before.show(); before.showPages("b1", 7..7); before.play(book, 7); before.use(60); before.hide(); pass(60)
        before.addCard(book, card("náufrago"), AddResult.Added); before.addCard(book, card("", "Una \"frase\" entera."), AddResult.Added); before.translateWord(book, "remo"); before.update()
        before.markDone(before.close().map { it.id }.toSet(), Part.NOTE, setOf(Part.NOTE, Part.TABLE))
        before.play(null)
        file.write(before.record.value)

        val after = tracker()
        after.goTo(book); after.show(); after.use(20) // before the file has been read
        after.restore(file.read())
        after.use(10)
        assertEquals(30, after.tally().seconds)
        val table = after.tally(part = Part.TABLE)
        assertEquals(90, table.seconds)
        assertEquals(before.tally(part = Part.TABLE).of(book).copy(time = 90_000), table.of(book))
        assertEquals(listOf("náufrago", "Una \"frase\" entera."), table.of(book).added)
    }

    @Test
    fun `a damaged file and old activity are left behind`() {
        val file = File(createTempDirectory().toFile(), "activity.json").apply { writeText("[{\"day\":") }
        assertTrue(ActivityFile(file).read().isEmpty())
        val t = tracker()
        t.restore(listOf(Unlogged(0, today.minusDays(30), SPANISH, Tally(60_000)), Unlogged(1, today.minusDays(1), SPANISH, Tally(60_000))))
        assertEquals(listOf(today.minusDays(1)), t.record.value.map { it.day })
    }
}
