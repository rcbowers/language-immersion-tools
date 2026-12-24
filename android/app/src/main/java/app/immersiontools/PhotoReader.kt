package app.immersiontools

import android.content.Context
import android.graphics.Bitmap
import android.graphics.ImageDecoder
import android.net.Uri
import android.os.Build
import android.graphics.BitmapFactory
import android.graphics.Matrix
import app.immersiontools.core.JAPANESE
import app.immersiontools.core.OcrBlock
import app.immersiontools.core.OcrWord
import app.immersiontools.core.PageText
import app.immersiontools.core.Point
import app.immersiontools.core.Quad
import androidx.exifinterface.media.ExifInterface
import com.google.mlkit.vision.common.InputImage
import com.google.mlkit.vision.text.TextRecognition
import com.google.mlkit.vision.text.japanese.JapaneseTextRecognizerOptions
import com.google.mlkit.vision.text.latin.TextRecognizerOptions
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.tasks.await
import kotlinx.coroutines.withContext

private const val MAX_SIDE = 3000

/** The photo upright and small enough to handle, whatever the camera's rotation flag says. */
fun loadPhoto(context: Context, uri: Uri): Bitmap {
    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
        val source = ImageDecoder.createSource(context.contentResolver, uri)
        return ImageDecoder.decodeBitmap(source) { decoder, info, _ ->
            decoder.allocator = ImageDecoder.ALLOCATOR_SOFTWARE
            val scale = MAX_SIDE.toFloat() / maxOf(info.size.width, info.size.height)
            if (scale < 1f) {
                decoder.setTargetSize((info.size.width * scale).toInt(), (info.size.height * scale).toInt())
            }
        }
    }
    val resolver = context.contentResolver
    val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
    resolver.openInputStream(uri).use { BitmapFactory.decodeStream(it, null, bounds) }
    var sample = 1
    while (maxOf(bounds.outWidth, bounds.outHeight) / (sample * 2) >= MAX_SIDE) sample *= 2
    val options = BitmapFactory.Options().apply { inSampleSize = sample }
    val bitmap = resolver.openInputStream(uri).use { BitmapFactory.decodeStream(it, null, options) }
        ?: error("Could not open that photo.")
    val degrees = resolver.openInputStream(uri)!!.use { ExifInterface(it).rotationDegrees }
    if (degrees == 0) return bitmap
    val matrix = Matrix().apply { postRotate(degrees.toFloat()) }
    return Bitmap.createBitmap(bitmap, 0, 0, bitmap.width, bitmap.height, matrix, true)
}

/** The words of a photo and where they are. */
suspend fun readPage(photo: Bitmap, language: String): PageText {
    val recognizer = TextRecognition.getClient(
        if (language == JAPANESE) JapaneseTextRecognizerOptions.Builder().build() else TextRecognizerOptions.DEFAULT_OPTIONS
    )
    val found = try {
        recognizer.process(InputImage.fromBitmap(photo, 0)).await()
    } finally {
        recognizer.close()
    }
    val blocks = found.textBlocks.map { block ->
        OcrBlock(block.lines.map { line ->
            // Japanese has no spaces to go by, so there each character can be picked.
            if (language == JAPANESE) line.elements.flatMap { it.symbols }.mapNotNull { word(it.text, it.cornerPoints) }
            else line.elements.mapNotNull { word(it.text, it.cornerPoints) }
        })
    }
    return withContext(Dispatchers.Default) { PageText.of(blocks, language) }
}

private fun word(text: String, corners: Array<android.graphics.Point>?): OcrWord? {
    if (text.isBlank() || corners == null || corners.size < 3) return null
    return OcrWord(text.trim(), Quad(corners.map { Point(it.x.toFloat(), it.y.toFloat()) }))
}
