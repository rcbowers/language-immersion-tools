package app.immersiontools

import android.app.Activity
import android.content.Intent
import android.net.Uri
import android.provider.Settings.ACTION_APPLICATION_DETAILS_SETTINGS
import androidx.activity.compose.LocalActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts.RequestPermission
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.WindowInsetsSides
import androidx.compose.foundation.layout.only
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier

/** Asks for a permission; once Android no longer shows its question, opens the app's settings instead. */
class PermissionRequest(private val launch: () -> Unit, private val setOpenSettings: (Boolean) -> Unit) {
    fun ask() {
        setOpenSettings(true)
        launch()
    }

    /** Ask, but don't send anyone to settings: they didn't press anything. */
    fun askOnce() {
        setOpenSettings(false)
        launch()
    }
}

@Composable
fun rememberPermission(name: String, onResult: (Boolean) -> Unit): PermissionRequest {
    val activity: Activity? = LocalActivity.current
    val result by rememberUpdatedState(onResult)
    var openSettings by remember { mutableStateOf(false) }
    // Android only offers to explain after a first refusal, and stops for good after the second.
    var couldExplain by remember { mutableStateOf(false) }
    val launcher = rememberLauncherForActivityResult(RequestPermission()) { granted ->
        val canExplain = activity?.shouldShowRequestPermissionRationale(name) == true
        if (!granted && openSettings && !couldExplain && !canExplain) {
            activity?.startActivity(Intent(ACTION_APPLICATION_DETAILS_SETTINGS, Uri.fromParts("package", activity.packageName, null)))
        }
        result(granted)
    }
    return remember(launcher) {
        PermissionRequest(
            {
                couldExplain = activity?.shouldShowRequestPermissionRationale(name) == true
                launcher.launch(name)
            },
            { openSettings = it },
        )
    }
}

@Composable
fun Modifier.safeTop() = windowInsetsPadding(WindowInsets.safeDrawing.only(WindowInsetsSides.Top + WindowInsetsSides.Horizontal))

@Composable
fun Modifier.safeBottom() = windowInsetsPadding(WindowInsets.safeDrawing.only(WindowInsetsSides.Bottom + WindowInsetsSides.Horizontal))
