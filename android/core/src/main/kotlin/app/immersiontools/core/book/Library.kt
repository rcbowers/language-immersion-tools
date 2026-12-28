package app.immersiontools.core.book

import java.io.File
import java.util.Properties
import java.util.UUID

/** A book in the library. [distance] is how many characters have been read, [progress] the same from 0 to 1. */
data class BookInfo(
    val id: String,
    val title: String,
    val fileName: String,
    val language: String,
    val distance: Int = 0,
    val progress: Float = 0f,
    val opened: Long = 0,
)

/** Books in [folder]: one folder each, with the original file, its parsed text, its pictures and where the reader is. */
class Library(private val folder: File) {
    fun folderOf(id: String) = File(folder, id)
    /** The book as it was opened: a PDF or EPUB. */
    fun source(id: String) = File(folderOf(id), "source")
    fun parsed(id: String) = File(folderOf(id), "book")
    /** How often its words were counted; see `CountFile`. */
    fun counted(id: String) = File(folderOf(id), "words")
    fun picture(id: String, name: String) = File(folderOf(id), "pictures/$name")

    /** The book read last comes first. */
    fun books(): List<BookInfo> = folder.listFiles().orEmpty().mapNotNull { load(it.name) }.sortedByDescending { it.opened }

    /** A folder for a new book; it is not in the library until it is [save]d. */
    fun create(): String = UUID.randomUUID().toString().also { File(folderOf(it), "pictures").mkdirs() }

    fun save(info: BookInfo) {
        val values = Properties()
        values["title"] = info.title
        values["file"] = info.fileName
        values["language"] = info.language
        values["distance"] = info.distance.toString()
        values["progress"] = info.progress.toString()
        values["opened"] = info.opened.toString()
        val file = File(folderOf(info.id), INFO)
        if (!file.parentFile!!.isDirectory) return // removed meanwhile
        val partial = File(file.path + ".part")
        partial.outputStream().use { values.store(it, null) }
        partial.renameTo(file)
    }

    fun remove(id: String) {
        require(id.isNotEmpty() && '/' !in id)
        folderOf(id).deleteRecursively()
    }

    /** Leftovers of books that were being added when the app was closed. */
    fun removeUnfinished() = folder.listFiles().orEmpty().filter { !File(it, INFO).exists() }.forEach { it.deleteRecursively() }

    private fun load(id: String): BookInfo? {
        val file = File(folderOf(id), INFO)
        if (!file.exists()) return null
        val values = Properties().apply { file.inputStream().use(::load) }
        fun text(name: String) = values.getProperty(name).orEmpty()
        return BookInfo(
            id, text("title"), text("file"), text("language"), text("distance").toIntOrNull() ?: 0,
            text("progress").toFloatOrNull() ?: 0f, text("opened").toLongOrNull() ?: 0,
        )
    }

    private companion object {
        const val INFO = "info.properties"
    }
}
