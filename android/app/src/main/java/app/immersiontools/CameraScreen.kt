package app.immersiontools

import android.Manifest
import android.content.pm.PackageManager
import android.net.Uri
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts.PickVisualMedia
import androidx.activity.result.contract.ActivityResultContracts.RequestPermission
import androidx.camera.core.CameraSelector
import androidx.camera.core.ImageCapture
import androidx.camera.core.ImageCaptureException
import androidx.camera.view.CameraController
import androidx.camera.view.LifecycleCameraController
import androidx.camera.view.PreviewView
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.core.content.ContextCompat
import androidx.lifecycle.compose.LocalLifecycleOwner
import java.io.File

@Composable
fun CameraScreen(onPhoto: (Uri) -> Unit, modifier: Modifier = Modifier) {
    val context = LocalContext.current
    val owner = LocalLifecycleOwner.current
    var allowed by remember {
        mutableStateOf(ContextCompat.checkSelfPermission(context, Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED)
    }
    var message by remember { mutableStateOf<String?>(null) }
    var taking by remember { mutableStateOf(false) }
    val ask = rememberLauncherForActivityResult(RequestPermission()) { allowed = it }
    val gallery = rememberLauncherForActivityResult(PickVisualMedia()) { it?.let(onPhoto) }
    LaunchedEffect(Unit) { if (!allowed) ask.launch(Manifest.permission.CAMERA) }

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

    fun shoot() {
        taking = true
        message = null
        val file = File(context.cacheDir, "photo.jpg")
        camera.takePicture(
            ImageCapture.OutputFileOptions.Builder(file).build(),
            ContextCompat.getMainExecutor(context),
            object : ImageCapture.OnImageSavedCallback {
                override fun onImageSaved(output: ImageCapture.OutputFileResults) {
                    taking = false
                    onPhoto(Uri.fromFile(file))
                }

                override fun onError(error: ImageCaptureException) {
                    taking = false
                    message = "Could not take the photo: ${error.message}"
                }
            },
        )
    }

    Column(modifier.fillMaxSize()) {
        Box(Modifier.weight(1f).fillMaxWidth(), contentAlignment = Alignment.Center) {
            if (allowed) {
                AndroidView({ PreviewView(it).apply { controller = camera } }, Modifier.fillMaxSize())
            } else {
                Column(Modifier.padding(24.dp), horizontalAlignment = Alignment.CenterHorizontally) {
                    Text("Photo Miner needs the camera to take photos of text. You can also choose one from the gallery.")
                    TextButton({ ask.launch(Manifest.permission.CAMERA) }) { Text("Allow camera") }
                    Text(
                        "If nothing happens, allow it in Android's settings for this app.",
                        style = MaterialTheme.typography.bodySmall,
                    )
                }
            }
        }
        message?.let { Text(it, Modifier.padding(12.dp), color = MaterialTheme.colorScheme.error) }
        Row(
            Modifier.fillMaxWidth().padding(16.dp),
            horizontalArrangement = Arrangement.spacedBy(16.dp, Alignment.CenterHorizontally),
        ) {
            TextButton({ gallery.launch(PickVisualMediaRequest(PickVisualMedia.ImageOnly)) }) { Text("Gallery") }
            Button(::shoot, enabled = allowed && !taking) { Text(if (taking) "Hold still…" else "Take photo") }
        }
    }
}
