package app.immersiontools

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.net.Uri
import android.provider.OpenableColumns
import androidx.core.graphics.createBitmap
import app.immersiontools.core.book.BookException
import app.immersiontools.core.book.Box
import app.immersiontools.core.book.PdfItem
import app.immersiontools.core.book.PdfLine
import app.immersiontools.core.book.PdfPage
import app.immersiontools.core.book.PdfPicture
import app.immersiontools.core.book.PdfSource
import app.immersiontools.core.book.PdfText
import app.immersiontools.core.book.PdfTitle
import app.immersiontools.core.book.PictureBlock
import app.immersiontools.core.book.PictureStore
import com.artifex.mupdf.fitz.Document
import com.artifex.mupdf.fitz.Font
import com.artifex.mupdf.fitz.Image
import com.artifex.mupdf.fitz.Matrix
import com.artifex.mupdf.fitz.Outline
import com.artifex.mupdf.fitz.Point
import com.artifex.mupdf.fitz.Quad
import com.artifex.mupdf.fitz.Rect
import com.artifex.mupdf.fitz.SeekableInputStream
import com.artifex.mupdf.fitz.SeekableStream
import com.artifex.mupdf.fitz.StructuredTextWalker
import com.artifex.mupdf.fitz.android.AndroidDrawDevice
import java.io.ByteArrayOutputStream
import java.io.File
import java.io.IOException
import java.io.RandomAccessFile
import kotlin.math.abs
import kotlin.math.min

/** Copy the file at [uri] to [target]; gives its name. */
fun copyBook(context: Context, uri: Uri, target: File): String {
    val input = context.contentResolver.openInputStream(uri) ?: throw IOException("the file can't be opened")
    input.use { from -> target.outputStream().use { from.copyTo(it) } }
    val name = context.contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use {
        if (it.moveToFirst()) it.getString(0) else null
    }
    return name ?: uri.lastPathSegment?.substringAfterLast('/') ?: "Book"
}

/** Keeps pictures in [folder]. Specks and decorations are left out. */
class PictureFolder(private val folder: File) : PictureStore {
    private var count = 0

    override fun save(data: ByteArray): PictureBlock? {
        val size = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        BitmapFactory.decodeByteArray(data, 0, data.size, size)
        if (size.outWidth < SMALLEST || size.outHeight < SMALLEST) return null // or not a picture Android can show
        val name = "${count++}"
        folder.mkdirs()
        File(folder, name).writeBytes(data)
        return PictureBlock(name, size.outWidth, size.outHeight)
    }

    private companion object {
        const val SMALLEST = 24
    }
}

/** A picture no larger than needed for [width]. */
fun loadPicture(file: File, width: Int): Bitmap? {
    val options = BitmapFactory.Options().apply { inJustDecodeBounds = true }
    BitmapFactory.decodeFile(file.path, options)
    var sample = 1
    while (options.outWidth / (sample * 2) >= width) sample *= 2
    return BitmapFactory.decodeFile(file.path, BitmapFactory.Options().apply { inSampleSize = sample })
}

/** Reads PDFs with MuPDF, like the desktop app. To be used from one thread at a time. */
class MuPdfSource(file: File) : PdfSource {
    private val stream = FileStream(file)
    private val document: Document = damaged { Document.openDocument(stream, "application/pdf") }

    init {
        if (document.needsPassword()) {
            close()
            throw BookException("This PDF is password-protected. Save a copy without the password first.")
        }
    }

    override val pageCount = damaged { document.countPages() }

    override val contents: List<PdfTitle> = buildList {
        fun add(entries: Array<Outline>?, depth: Int) {
            for (entry in entries.orEmpty()) {
                val page = try {
                    document.pageNumberFromLocation(document.resolveLink(entry))
                } catch (_: RuntimeException) {
                    -1 // leads nowhere
                }
                val title = entry.title.orEmpty().trim()
                if (page in 0 until pageCount && title.isNotEmpty()) add(PdfTitle(title, page, depth))
                add(entry.down, depth + 1)
            }
        }
        try {
            add(document.loadOutline(), 0)
        } catch (_: RuntimeException) {
            Unit // the book can be read without
        }
    }

    override fun page(index: Int): PdfPage = damaged {
        val page = document.loadPage(index)
        try {
            val bounds = page.bounds
            val text = page.toStructuredText("preserve-whitespace,preserve-images,clip")
            val reader = PageWalker { box -> { draw(index, box) } }
            try {
                text.walk(reader)
            } finally {
                text.destroy()
            }
            PdfPage(bounds.x1 - bounds.x0, bounds.y1 - bounds.y0, reader.items)
        } finally {
            page.destroy()
        }
    }

    /** Part of a page as a picture. Unlike the picture in the file it has its mask, colours and labels. */
    private fun draw(index: Int, box: Box): ByteArray? = try {
        val page = document.loadPage(index)
        try {
            val scale = min(PICTURE_WIDTH / box.width, PICTURE_HEIGHT / box.height).coerceAtMost(MAX_SCALE)
            val bitmap = createBitmap((box.width * scale).toInt().coerceAtLeast(1), (box.height * scale).toInt().coerceAtLeast(1))
            bitmap.eraseColor(android.graphics.Color.WHITE)
            val device = AndroidDrawDevice(bitmap, (box.x0 * scale).toInt(), (box.y0 * scale).toInt())
            page.run(device, Matrix(scale, scale))
            device.close()
            device.destroy()
            ByteArrayOutputStream().also { bitmap.compress(Bitmap.CompressFormat.JPEG, 88, it) }.toByteArray().also { bitmap.recycle() }
        } finally {
            page.destroy()
        }
    } catch (_: RuntimeException) {
        null // one unreadable picture must not lose the text
    }

    override fun close() {
        document.destroy()
        stream.close()
    }

    private companion object {
        const val PICTURE_WIDTH = 1200f
        const val PICTURE_HEIGHT = 1800f
        const val MAX_SCALE = 4f

        /** MuPDF reports all problems as RuntimeExceptions. */
        fun <T> damaged(work: () -> T): T = try {
            work()
        } catch (_: RuntimeException) {
            throw BookException("This PDF is damaged and can't be read.")
        }
    }
}

/** For MuPDF, so that large books aren't read into memory. */
private class FileStream(file: File) : SeekableInputStream {
    private val data = RandomAccessFile(file, "r")

    override fun read(into: ByteArray) = data.read(into)
    override fun position() = data.filePointer
    override fun seek(offset: Long, whence: Int): Long {
        val from = when (whence) {
            SeekableStream.SEEK_CUR -> data.filePointer
            SeekableStream.SEEK_END -> data.length()
            else -> 0
        }
        data.seek(from + offset)
        return data.filePointer
    }

    fun close() = data.close()
}

private class PageWalker(private val load: (Box) -> () -> ByteArray?) : StructuredTextWalker {
    val items = mutableListOf<PdfItem>()
    private var lines = mutableListOf<PdfLine>()
    private val text = StringBuilder()
    /** How much text there is of each size. */
    private val sizes = mutableMapOf<Float, Int>()
    private var box = Box(0f, 0f, 0f, 0f)
    private var rotated = false

    private fun Rect.box() = Box(x0, y0, x1, y1)

    override fun onImageBlock(bbox: Rect, transform: Matrix, image: Image) {
        val box = bbox.box()
        items += PdfPicture(box, load(box))
    }

    override fun beginTextBlock(bbox: Rect, flags: Int) {
        lines = mutableListOf()
    }

    override fun endTextBlock() {
        if (lines.isNotEmpty()) items += PdfText(lines)
    }

    override fun beginLine(bbox: Rect, wmode: Int, dir: Point) {
        text.clear()
        sizes.clear()
        box = bbox.box()
        rotated = abs(dir.y) > 0.1f
    }

    override fun onChar(c: Int, origin: Point, font: Font, size: Float, quad: Quad, argb: Int, flags: Int, bidi: Int) {
        text.appendCodePoint(c)
        if (!Character.isWhitespace(c)) sizes.merge(size, 1, Int::plus)
    }

    override fun endLine() {
        lines += PdfLine(text.toString(), box, sizes.maxByOrNull { it.value }?.key ?: 0f, rotated)
    }

    override fun beginStruct(standard: String?, raw: String?, index: Int) = Unit
    override fun endStruct() = Unit
    override fun onVector(bbox: Rect, info: StructuredTextWalker.VectorInfo, argb: Int) = Unit
}

private const val LARGEST_LIST = 20_000_000

/** A small text file, in UTF-8 or the old Windows encoding. */
fun readText(context: Context, uri: Uri): String = reporting {
    val bytes = context.contentResolver.openInputStream(uri)?.use { input -> input.readBytes() } ?: throw IOException("the file can't be opened")
    if (bytes.size > LARGEST_LIST) throw IOException("it is too large to be a list of words")
    String(bytes, Charsets.UTF_8).takeIf { '\uFFFD' !in it } ?: String(bytes, Charsets.ISO_8859_1)
}

fun writeText(context: Context, uri: Uri, text: String) = reporting {
    // "wt": a file that is written over doesn't keep the end of a longer one.
    context.contentResolver.openOutputStream(uri, "wt")?.use { it.write(text.toByteArray()) } ?: throw IOException("the file can't be written")
}

/** Other apps' files can also be refused with a SecurityException. */
private fun <T> reporting(work: () -> T): T = try {
    work()
} catch (e: SecurityException) {
    throw IOException("the app may not use this file", e)
}
