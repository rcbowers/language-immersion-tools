package app.immersiontools.core.log

import org.json.JSONArray
import org.json.JSONException
import org.json.JSONObject
import java.io.File
import java.io.IOException
import java.time.LocalDate
import java.time.format.DateTimeParseException

/** What can be learnt from: a book, or photos. */
data class Material(val id: String, val title: String) {
    companion object {
        val PHOTOS = Material("photos", "Photos")
    }
}

/** Where someone is in the app. Without a [material] the time counts only in the total. */
data class Place(val language: String, val material: Material? = null)

/** What was done with one [Material]. Times are in milliseconds. */
data class MaterialTally(
    val title: String,
    val time: Long = 0,
    val pages: Set<Int> = emptySet(),
    /** Read aloud while the app wasn't on the screen: how long, and which pages. */
    val heardTime: Long = 0,
    val heardPages: Set<Int> = emptySet(),
    val added: List<String> = emptyList(),
    val translated: List<String> = emptyList(),
) {
    operator fun plus(later: MaterialTally) = MaterialTally(
        later.title, time + later.time, pages + later.pages, heardTime + later.heardTime, heardPages + later.heardPages,
        added + later.added, withoutRepeats(translated + later.translated),
    )
}

/** [time] is all the time in the app, also on screens without a material. */
data class Tally(val time: Long = 0, val materials: Map<String, MaterialTally> = emptyMap()) {
    operator fun plus(later: Tally): Tally {
        val all = LinkedHashMap(materials)
        for ((id, tally) in later.materials) all[id] = all[id]?.plus(tally) ?: tally
        return Tally(time + later.time, all)
    }
}

/** "Balsa" at the start of a sentence is the same word as "balsa". */
fun withoutRepeats(words: List<String>) = words.distinctBy { it.lowercase() }

/** What a log is written to. */
enum class Part { NOTE, TABLE, LISTENING_TABLE }

/** Activity in one language on one day that isn't logged yet, or only in the parts that are [done]. */
data class Unlogged(val id: Long, val day: LocalDate, val language: String, val tally: Tally, val done: Set<Part> = emptySet())

/** Keeps unlogged activity in [file]. */
class ActivityFile(private val file: File) {
    fun write(record: List<Unlogged>) {
        val all = JSONArray()
        for (item in record) all.put(
            JSONObject().put("day", item.day.toString()).put("language", item.language).put("time", item.tally.time)
                .put("done", JSONArray(item.done.map { it.name }))
                .put("materials", JSONArray(item.tally.materials.map { (id, it) ->
                    JSONObject().put("id", id).put("title", it.title).put("time", it.time).put("pages", JSONArray(it.pages))
                        .put("heardTime", it.heardTime).put("heardPages", JSONArray(it.heardPages))
                        .put("added", JSONArray(it.added)).put("translated", JSONArray(it.translated))
                }))
        )
        file.parentFile?.mkdirs()
        val partial = File(file.path + ".part")
        partial.writeText(all.toString())
        if (!partial.renameTo(file)) throw IOException("${file.name} could not be replaced")
    }

    /** What was written last. The ids are new. */
    fun read(): List<Unlogged> = try {
        JSONArray(file.readText()).objects().mapIndexed { index, item ->
            val materials = item.getJSONArray("materials").objects().associate {
                it.getString("id") to MaterialTally(
                    it.getString("title"), it.getLong("time"), it.getJSONArray("pages").numbers(), it.getLong("heardTime"),
                    it.getJSONArray("heardPages").numbers(), it.getJSONArray("added").texts(), it.getJSONArray("translated").texts(),
                )
            }
            val done = item.getJSONArray("done").texts().mapNotNull { name -> Part.entries.firstOrNull { it.name == name } }.toSet()
            Unlogged(index.toLong(), LocalDate.parse(item.getString("day")), item.getString("language"), Tally(item.getLong("time"), materials), done)
        }
    } catch (_: IOException) {
        emptyList() // nothing has been written yet
    } catch (_: JSONException) {
        emptyList()
    } catch (_: DateTimeParseException) {
        emptyList()
    }
}

internal fun JSONArray.objects() = List(length()) { getJSONObject(it) }
internal fun JSONArray.texts() = List(length()) { getString(it) }
private fun JSONArray.numbers() = List(length()) { getInt(it) }.toSet()
