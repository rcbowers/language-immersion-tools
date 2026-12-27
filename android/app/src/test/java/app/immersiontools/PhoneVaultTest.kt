package app.immersiontools

import android.content.pm.ProviderInfo
import android.database.Cursor
import android.database.MatrixCursor
import android.net.Uri
import android.os.CancellationSignal
import android.os.ParcelFileDescriptor
import android.provider.DocumentsContract
import android.provider.DocumentsContract.Document
import android.provider.DocumentsProvider
import app.immersiontools.core.log.LogException
import app.immersiontools.core.log.LogFix
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RobolectricTestRunner
import org.robolectric.RuntimeEnvironment
import org.robolectric.annotation.Config
import java.io.File
import java.io.FileNotFoundException

private lateinit var base: File

/** Shows a folder on the computer the way Android shows one on the phone. */
class FolderProvider : DocumentsProvider() {
    private fun file(id: String) = File(base, id).also { if (!it.exists()) throw FileNotFoundException("no $id") }
    private fun MatrixCursor.add(id: String) = file(id).let {
        addRow(arrayOf(id, it.name, if (it.isDirectory) Document.MIME_TYPE_DIR else "text/markdown"))
    }
    private fun cursor() = MatrixCursor(arrayOf(Document.COLUMN_DOCUMENT_ID, Document.COLUMN_DISPLAY_NAME, Document.COLUMN_MIME_TYPE))

    override fun onCreate() = true
    override fun queryRoots(projection: Array<String>?): Cursor = cursor()
    override fun queryDocument(id: String, projection: Array<String>?): Cursor = cursor().apply { add(id) }
    override fun queryChildDocuments(id: String, projection: Array<String>?, order: String?): Cursor =
        cursor().apply { file(id).list()!!.forEach { add("$id/$it") } }
    override fun isChildDocument(parent: String, id: String) = id.startsWith(parent)
    override fun openDocument(id: String, mode: String, signal: CancellationSignal?): ParcelFileDescriptor =
        ParcelFileDescriptor.open(file(id), ParcelFileDescriptor.parseMode(mode))
    override fun createDocument(parent: String, type: String, name: String): String {
        val made = File(file(parent), name)
        check(if (type == Document.MIME_TYPE_DIR) made.mkdir() else made.createNewFile())
        return "$parent/$name"
    }
}

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [36])
class PhoneVaultTest {
    @get:Rule
    val temporary = TemporaryFolder()
    private val folder = DocumentsContract.buildTreeDocumentUri("test.documents", "vault").toString()
    private lateinit var vault: Vault

    @Before
    fun setUp() {
        base = temporary.root
        File(base, "vault/Hobbies").mkdirs()
        Robolectric.buildContentProvider(FolderProvider::class.java).create(ProviderInfo().apply {
            authority = "test.documents"; exported = true; grantUriPermissions = true
            readPermission = "android.permission.MANAGE_DOCUMENTS"; writePermission = "android.permission.MANAGE_DOCUMENTS"
        })
        vault = PhoneVault(RuntimeEnvironment.getApplication())
    }

    private fun note(path: String) = File(base, "vault/$path")

    @Test
    fun `notes are read, replaced and made`() = runBlocking {
        note("Hobbies/Log.md").writeText("a long note that gets shorter")
        assertEquals("vault", vault.nameOf(folder))
        assertEquals(listOf(VaultEntry("Hobbies", true)), vault.list(folder, emptyList()))
        assertEquals(listOf(VaultEntry("Log.md", false)), vault.list(folder, listOf("Hobbies")))
        assertArrayEquals("a long note that gets shorter".toByteArray(), vault.read(folder, listOf("Hobbies", "Log.md")))
        vault.write(folder, listOf("Hobbies", "log.md"), "ñ\r\n".toByteArray()) // the same note to a phone
        assertEquals("ñ\r\n", note("Hobbies/Log.md").readText())
        assertNull(vault.read(folder, listOf("Daily", "2026", "x.md")))
        vault.write(folder, listOf("Daily", "2026", "x.md"), "new".toByteArray())
        assertEquals("new", note("Daily/2026/x.md").readText())
    }

    @Test
    fun `a folder that is gone says so`() {
        temporary.root.listFiles()!!.forEach { it.deleteRecursively() }
        for (work in listOf<suspend () -> Any?>({ vault.nameOf(folder) }, { vault.read(folder, listOf("a.md")) }, { vault.write(folder, listOf("a.md"), ByteArray(1)) })) {
            val problem = assertThrows(LogException::class.java) { runBlocking { work() } }
            assertEquals(LogFix.CHOOSE_FOLDER, problem.fix)
        }
        val other = Uri.parse("content://nobody/tree/x").toString()
        assertEquals(LogFix.CHOOSE_FOLDER, assertThrows(LogException::class.java) { runBlocking { vault.nameOf(other) } }.fix)
    }
}
