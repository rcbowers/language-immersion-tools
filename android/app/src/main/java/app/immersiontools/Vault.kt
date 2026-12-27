package app.immersiontools

import android.content.Context
import android.content.Intent
import android.net.Uri
import android.provider.DocumentsContract
import android.provider.DocumentsContract.Document
import androidx.core.net.toUri
import app.immersiontools.core.log.LogException
import app.immersiontools.core.log.LogFix
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.io.FileNotFoundException
import java.io.IOException

/** Something in a folder of the vault. */
data class VaultEntry(val name: String, val isFolder: Boolean)

/**
 * The notes in a folder that was chosen with Android's folder picker, and is given as its address. Paths are
 * the names of the folders and the note within it. If the folder can't be used, a [LogException] says so.
 */
interface Vault {
    /** Keep access to a folder that was just chosen, and give up the [previous] one. */
    suspend fun keep(folder: Uri, previous: String)
    suspend fun nameOf(folder: String): String
    suspend fun list(folder: String, path: List<String>): List<VaultEntry>
    /** Null if there is no such note. */
    suspend fun read(folder: String, path: List<String>): ByteArray?
    /** Replace the note, or make it together with its folders. */
    suspend fun write(folder: String, path: List<String>, data: ByteArray)
}

class PhoneVault(private val context: Context) : Vault {
    private class Item(val id: String, val name: String, val isFolder: Boolean)

    private val files get() = context.contentResolver

    override suspend fun keep(folder: Uri, previous: String) = reach {
        files.takePersistableUriPermission(folder, READ_AND_WRITE)
        if (previous.isNotEmpty() && previous != folder.toString()) try {
            files.releasePersistableUriPermission(previous.toUri(), READ_AND_WRITE)
        } catch (_: SecurityException) {
            // it was lost already
        }
    }

    override suspend fun nameOf(folder: String) = reach { root(folder.toUri()).name }

    override suspend fun list(folder: String, path: List<String>) = reach {
        val tree = folder.toUri()
        val item = find(tree, path) ?: throw LogException("The folder ${path.joinToString("/")} isn't there any more.")
        children(tree, item.id).map { VaultEntry(it.name, it.isFolder) }
    }

    override suspend fun read(folder: String, path: List<String>) = reach {
        val tree = folder.toUri()
        find(tree, path)?.let { item ->
            if (item.isFolder) throw LogException("${path.joinToString("/")} is a folder, not a note.", LogFix.OPEN_SETTINGS)
            read(address(tree, item.id))
        }
    }

    override suspend fun write(folder: String, path: List<String>, data: ByteArray) = reach {
        val tree = folder.toUri()
        var at = root(tree)
        for ((index, name) in path.withIndex()) {
            val isNote = index == path.lastIndex
            at = child(tree, at.id, name) ?: run {
                val type = if (isNote) "text/markdown" else Document.MIME_TYPE_DIR
                val made = DocumentsContract.createDocument(files, address(tree, at.id), type, name) ?: throw IOException("$name could not be made")
                Item(DocumentsContract.getDocumentId(made), name, !isNote)
            }
            if (at.isFolder == isNote) throw LogException("$name is ${if (isNote) "a folder, not a note" else "a file, not a folder"}.", LogFix.OPEN_SETTINGS)
        }
        val note = address(tree, at.id)
        val before = read(note)
        try {
            overwrite(note, data)
            if (!read(note).contentEquals(data)) throw IOException("the note wasn't saved completely")
        } catch (e: IOException) {
            try { overwrite(note, before) } catch (_: IOException) { } // rather the old note than half a new one
            throw e
        }
    }

    private fun read(note: Uri) = (files.openInputStream(note) ?: throw IOException("the note can't be opened")).use { it.readBytes() }

    /** "t" cuts off what is left of a longer note; plain "w" doesn't on all phones. */
    private fun overwrite(note: Uri, data: ByteArray) =
        (files.openOutputStream(note, "wt") ?: throw IOException("the note can't be opened")).use { it.write(data) }

    private fun address(tree: Uri, id: String) = DocumentsContract.buildDocumentUriUsingTree(tree, id)

    private fun find(tree: Uri, path: List<String>): Item? =
        path.fold(root(tree) as Item?) { at, name -> at?.takeIf { it.isFolder }?.let { child(tree, it.id, name) } }

    /** Phones don't tell capitals apart in names. */
    private fun child(tree: Uri, folder: String, name: String): Item? {
        val all = children(tree, folder)
        return all.firstOrNull { it.name == name } ?: all.firstOrNull { it.name.equals(name, ignoreCase = true) }
    }

    private fun root(tree: Uri): Item = try {
        query(address(tree, DocumentsContract.getTreeDocumentId(tree))).first()
    } catch (e: Exception) {
        // Providers report a missing folder in different ways.
        throw LogException("The vault folder can't be opened any more. Choose it again.", LogFix.CHOOSE_FOLDER).apply { initCause(e) }
    }

    private fun children(tree: Uri, folder: String) = query(DocumentsContract.buildChildDocumentsUriUsingTree(tree, folder))

    private fun query(uri: Uri): List<Item> {
        val columns = arrayOf(Document.COLUMN_DOCUMENT_ID, Document.COLUMN_DISPLAY_NAME, Document.COLUMN_MIME_TYPE)
        val cursor = files.query(uri, columns, null, null) ?: throw FileNotFoundException("the folder can't be read")
        return cursor.use {
            buildList { while (it.moveToNext()) add(Item(it.getString(0), it.getString(1), it.getString(2) == Document.MIME_TYPE_DIR)) }
        }
    }

    private suspend fun <T> reach(work: () -> T): T = withContext(Dispatchers.IO) {
        try {
            work()
        } catch (e: SecurityException) {
            throw LogException("The app may no longer use the vault folder. Choose it again.", LogFix.CHOOSE_FOLDER).apply { initCause(e) }
        } catch (e: IllegalArgumentException) {
            throw IOException(e.message, e) // how some providers say that a file is gone
        } catch (e: IllegalStateException) {
            throw IOException(e.message, e)
        }
    }

    private companion object {
        const val READ_AND_WRITE = Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_GRANT_WRITE_URI_PERMISSION
    }
}
