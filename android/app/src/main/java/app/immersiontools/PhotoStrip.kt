package app.immersiontools

import android.graphics.Bitmap
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectVerticalDragGestures
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.drawscope.withTransform
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.unit.dp
import app.immersiontools.core.PageText
import app.immersiontools.core.Span

/** The picked part of the photo. Tapping it or swiping it down goes back to the whole photo. */
@Composable
fun PhotoStrip(photo: Bitmap, page: PageText, picked: Span, onBack: () -> Unit, modifier: Modifier = Modifier) {
    val image = remember(photo) { photo.asImageBitmap() }
    val quads = remember(page, picked) { page.words.filter { it.span.overlaps(picked) }.map { it.quad } }
    val outlines = remember(quads) { quads.map { it.toPath() } }
    val back by rememberUpdatedState(onBack)
    val colors = LocalPhotoColors.current

    Column(
        modifier.fillMaxWidth()
            .clickable(onClickLabel = "Go back to the photo", onClick = onBack)
            .pointerInput(Unit) {
                var pulled = 0f
                detectVerticalDragGestures(
                    onDragStart = { pulled = 0f },
                    onDragEnd = { if (pulled > 40.dp.toPx()) back() },
                ) { change, amount ->
                    pulled += amount
                    change.consume()
                }
            }
    ) {
        Row(Modifier.heightIn(min = 48.dp).padding(horizontal = 16.dp), verticalAlignment = Alignment.CenterVertically) {
            Icon(painterResource(R.drawable.ic_arrow_back), null, Modifier.padding(end = 16.dp))
            Text("Photo", style = MaterialTheme.typography.titleMedium)
        }
        Canvas(Modifier.fillMaxWidth().height(120.dp).background(Color.Black).clipToBounds()) {
            if (quads.isEmpty()) return@Canvas
            val area = Rect(quads.minOf { it.left }, quads.minOf { it.top }, quads.maxOf { it.right }, quads.maxOf { it.bottom })
            val margin = 16.dp.toPx()
            // Fill the strip with the words, but don't blow a single one up into a blur.
            val zoom = minOf((size.width - margin) / area.width, (size.height - margin) / area.height, density)
            withTransform({
                translate(size.width / 2 - area.center.x * zoom, size.height / 2 - area.center.y * zoom)
                scale(zoom, zoom, Offset.Zero)
            }) {
                drawImage(image)
                outlines.forEach { drawPath(it, colors.picked) }
            }
        }
    }
}
