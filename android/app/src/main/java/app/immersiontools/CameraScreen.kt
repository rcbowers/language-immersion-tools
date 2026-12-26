package app.immersiontools

import android.Manifest
import android.content.pm.PackageManager
import android.net.Uri
import androidx.camera.core.CameraSelector
import androidx.camera.core.ImageCapture
import androidx.camera.core.ImageCaptureException
import androidx.camera.view.CameraController
import androidx.camera.view.LifecycleCameraController
import androidx.camera.view.PreviewView
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LocalContentColor
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.ButtonDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.core.content.ContextCompat
import androidx.lifecycle.compose.LocalLifecycleOwner
import java.io.File

@Composable
fun CameraScreen(
    language: String,
    problem: String?,
    opening: Boolean,
    onLanguage: (String) -> Unit,
    onPhoto: (Uri, fast: Boolean) -> Unit,
    onGallery: () -> Unit,
    onSettings: () -> Unit,
    onBack: () -> Unit,
) {
    val context = LocalContext.current
    val owner = LocalLifecycleOwner.current
    var allowed by remember {
        mutableStateOf(ContextCompat.checkSelfPermission(context, Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED)
    }
    var failure by remember { mutableStateOf<String?>(null) }
    var taking by remember { mutableStateOf(false) }
    var fast by remember { mutableStateOf(false) }
    var light by remember { mutableStateOf(false) }
    val permission = rememberPermission(Manifest.permission.CAMERA) { allowed = it }
    LaunchedEffect(Unit) { if (!allowed) permission.askOnce() }

    val camera = remember {
        LifecycleCameraController(context).apply {
            cameraSelector = CameraSelector.DEFAULT_BACK_CAMERA
            setEnabledUseCases(CameraController.IMAGE_CAPTURE)
            imageCaptureMode = ImageCapture.CAPTURE_MODE_MAXIMIZE_QUALITY // small print has to be sharp
        }
    }
    if (allowed) {
        DisposableEffect(owner) {
            camera.bindToLifecycle(owner)
            onDispose { camera.unbind() }
        }
    }

    fun shoot(readFast: Boolean) {
        fast = readFast
        taking = true
        failure = null
        val file = File(context.cacheDir, "photo.jpg")
        camera.takePicture(
            ImageCapture.OutputFileOptions.Builder(file).build(),
            ContextCompat.getMainExecutor(context),
            object : ImageCapture.OnImageSavedCallback {
                override fun onImageSaved(output: ImageCapture.OutputFileResults) {
                    taking = false
                    onPhoto(Uri.fromFile(file), readFast)
                }

                override fun onError(error: ImageCaptureException) {
                    taking = false
                    failure = "Could not take the photo: ${error.message}"
                }
            },
        )
    }

    CameraLayout(
        language, allowed, busy = taking || opening, fast, light, failure ?: problem,
        onLanguage, ::shoot, onGallery, onSettings, onBack,
        onLight = { light = !light; camera.enableTorch(light) },
        onAllow = permission::ask,
    ) { AndroidView({ PreviewView(it).apply { controller = camera } }, Modifier.fillMaxSize()) }
}

@Composable
fun CameraLayout(
    language: String,
    allowed: Boolean,
    busy: Boolean,
    /** Which of the two shutters is busy. */
    fast: Boolean,
    light: Boolean,
    problem: String?,
    onLanguage: (String) -> Unit,
    onShoot: (fast: Boolean) -> Unit,
    onGallery: () -> Unit,
    onSettings: () -> Unit,
    onBack: () -> Unit,
    onLight: () -> Unit,
    onAllow: () -> Unit,
    preview: @Composable () -> Unit,
) {
    Box(Modifier.fillMaxSize().background(Color.Black)) {
        if (allowed) preview()
        CompositionLocalProvider(LocalContentColor provides Color.White) {
            Column(Modifier.fillMaxSize()) {
                Column(Modifier.fillMaxWidth().background(Color(0x99000000))) {
                    Box(Modifier.safeTop()) { MainBar(language, onLanguage, onSettings, onBack) }
                }
                Box(Modifier.weight(1f).fillMaxWidth(), Alignment.Center) {
                    if (!allowed) {
                        Column(Modifier.padding(32.dp), Arrangement.spacedBy(16.dp), Alignment.CenterHorizontally) {
                            Icon(painterResource(R.drawable.ic_photo_camera), null, Modifier.size(48.dp))
                            Text("Photograph text to mine it", style = MaterialTheme.typography.titleLarge, textAlign = TextAlign.Center)
                            Text(
                                "Immersion Tools needs your camera. You can also use photos you already have.",
                                style = MaterialTheme.typography.bodyLarge,
                                textAlign = TextAlign.Center,
                            )
                            Button(onAllow) { Text("Allow camera") }
                            TextButton(onGallery, colors = ButtonDefaults.textButtonColors(contentColor = Color.White)) {
                                Text("Choose a photo")
                            }
                        }
                    }
                    problem?.let {
                        MessageBox(
                            it, MaterialTheme.colorScheme.errorContainer, MaterialTheme.colorScheme.onErrorContainer,
                            Modifier.align(Alignment.BottomCenter).padding(16.dp),
                        )
                    }
                }
                if (allowed) {
                    Row(
                        Modifier.fillMaxWidth().background(Color(0x99000000)).safeBottom().padding(vertical = 20.dp),
                        Arrangement.SpaceEvenly,
                        Alignment.Top,
                    ) {
                        RoundAction(R.drawable.ic_photo_library, "Choose a photo", onGallery)
                        Shutter("Fast", !busy, busy && fast) { onShoot(true) }
                        Shutter("Accurate", !busy, busy && !fast) { onShoot(false) }
                        RoundAction(
                            if (light) R.drawable.ic_flash_on else R.drawable.ic_flash_off,
                            if (light) "Turn light off" else "Turn light on",
                            onLight,
                        )
                    }
                }
            }
        }
    }
}

@Composable
private fun RoundAction(icon: Int, label: String, onClick: () -> Unit) {
    // Level with the middle of the shutters, which have a label below.
    IconButton(onClick, Modifier.padding(top = 10.dp).size(56.dp).clip(CircleShape).background(Color(0x40FFFFFF))) { Icon(painterResource(icon), label) }
}

/** Takes a photo to be read the way [label] says. */
@Composable
private fun Shutter(label: String, enabled: Boolean, busy: Boolean, onClick: () -> Unit) {
    Column(
        Modifier.clip(MaterialTheme.shapes.medium).clickable(enabled, role = Role.Button, onClick = onClick)
            .semantics(mergeDescendants = true) { contentDescription = "Take photo" },
        Arrangement.spacedBy(8.dp),
        Alignment.CenterHorizontally,
    ) {
        Box(Modifier.size(76.dp).border(4.dp, Color.White, CircleShape), Alignment.Center) {
            Box(Modifier.size(58.dp).clip(CircleShape).background(if (enabled) Color.White else Color.Gray))
            if (busy) CircularProgressIndicator(Modifier.size(38.dp), Color.White)
        }
        Text(label, style = MaterialTheme.typography.labelLarge)
    }
}
