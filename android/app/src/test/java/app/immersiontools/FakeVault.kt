package app.immersiontools

import android.net.Uri
import app.immersiontools.core.log.LogException
import app.immersiontools.core.log.LogFix
import java.io.IOException

/** A vault in memory: the text of each note by its path. */
class FakeVault : Vault {
    val notes = mutableMapOf<String, String>()
    var lost = false
    /** A note that can't be written. */
    var refused: String? = null

    override suspend fun keep(folder: Uri, previous: String) = Unit
    override suspend fun nameOf(folder: String): String {
        if (lost) throw LogException("The vault folder can't be opened any more. Choose it again.", LogFix.CHOOSE_FOLDER)
        return "My vault"
    }
    override suspend fun list(folder: String, path: List<String>): List<VaultEntry> {
        nameOf(folder)
        val start = path.joinToString("") { "$it/" }
        return notes.keys.filter { it.startsWith(start) }.map { it.removePrefix(start) }
            .map { VaultEntry(it.substringBefore('/'), '/' in it) }.distinct()
    }
    override suspend fun read(folder: String, path: List<String>): ByteArray? {
        nameOf(folder)
        return notes[path.joinToString("/")]?.toByteArray()
    }
    override suspend fun write(folder: String, path: List<String>, data: ByteArray) {
        nameOf(folder)
        val name = path.joinToString("/")
        if (name == refused) throw IOException("storage is full")
        notes[name] = String(data)
    }
}
