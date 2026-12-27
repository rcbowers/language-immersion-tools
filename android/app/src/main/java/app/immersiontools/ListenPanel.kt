package app.immersiontools

import android.content.ActivityNotFoundException
import android.content.Intent
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import app.immersiontools.core.book.Narration
import app.immersiontools.core.book.SpeechStyle

private val SLEEP = listOf(null, 10, 20, 30, 45, 60)

/** Below the page until a sentence is tapped to start from. */
@Composable
fun StartPrompt(onTopOfPage: () -> Unit, onCancel: () -> Unit, modifier: Modifier = Modifier) {
    Surface(modifier.fillMaxWidth().pointerInput(Unit) {}, shadowElevation = 8.dp) {
        Row(Modifier.safeBottom().padding(start = 20.dp, end = 8.dp), verticalAlignment = Alignment.CenterVertically) {
            Text("Tap where to start", Modifier.weight(1f), style = MaterialTheme.typography.titleSmall)
            TextButton(onCancel) { Text("Cancel") }
            TextButton(onTopOfPage) { Text("Top of page") }
        }
    }
}

/** What to do while listening is paused. The page above it can still be used. */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun ListenPanel(model: ReaderModel, now: Narration, language: String, modifier: Modifier = Modifier) {
    val style by remember(language) { model.speech(language) }.collectAsState(SpeechStyle())
    val context = LocalContext.current
    LaunchedEffect(language) { model.findVoices() }
    Surface(
        modifier.fillMaxWidth().testTag("listening").pointerInput(Unit) {},
        RoundedCornerShape(topStart = 20.dp, topEnd = 20.dp),
        shadowElevation = 16.dp,
    ) {
        Column(Modifier.safeBottom().padding(start = 20.dp, end = 20.dp, top = 16.dp, bottom = 4.dp), horizontalAlignment = Alignment.CenterHorizontally) {
            Column(Modifier.widthIn(max = 640.dp).fillMaxWidth().verticalScroll(rememberScrollState()), Arrangement.spacedBy(8.dp)) {
                now.problem?.let { problem ->
                    MessageBox(
                        problem.message.orEmpty(), MaterialTheme.colorScheme.errorContainer, MaterialTheme.colorScheme.onErrorContainer,
                        action = "Settings".takeIf { problem.needsVoice },
                    ) {
                        try {
                            context.startActivity(Intent("com.android.settings.TTS_SETTINGS"))
                        } catch (_: ActivityNotFoundException) {
                            context.startActivity(Intent(android.provider.Settings.ACTION_SETTINGS))
                        }
                    }
                }
                Button(model::resumeListening, Modifier.fillMaxWidth().heightIn(min = 52.dp)) {
                    Icon(painterResource(R.drawable.ic_play), null, Modifier.padding(end = 8.dp))
                    Text("Keep playing", style = MaterialTheme.typography.titleMedium)
                }
                if (now.passage != null) {
                    OutlinedButton(model::translateSpoken, Modifier.fillMaxWidth().heightIn(min = 48.dp)) { Text("Translate sentence") }
                }
                Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    OutlinedButton(model::chooseStart, Modifier.weight(1f).heightIn(min = 48.dp), contentPadding = PaddingValues(8.dp)) { Text("Start elsewhere", maxLines = 2) }
                    OutlinedButton(model::returnFromListening, Modifier.weight(1f).heightIn(min = 48.dp), contentPadding = PaddingValues(8.dp)) { Text("Back to where I was", maxLines = 2) }
                }
                FlowRow(Modifier.fillMaxWidth(), Arrangement.SpaceBetween, Arrangement.Center) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        TextButton({ model.setSpeed(style.speed - SpeechStyle.STEP) }, Modifier.semantics { contentDescription = "Slower" }, style.speed > SpeechStyle.SPEEDS.first) { Text("−") }
                        Text("Speed ${style.speed}%", style = MaterialTheme.typography.labelLarge)
                        TextButton({ model.setSpeed(style.speed + SpeechStyle.STEP) }, Modifier.semantics { contentDescription = "Faster" }, style.speed < SpeechStyle.SPEEDS.last) { Text("+") }
                    }
                    Menu(now.sleep?.let { "Sleep in $it min" } ?: "Sleep timer", SLEEP, { if (it == null) "Off" else "$it minutes" }, model.narrator::sleepAfter)
                    if (model.voices.size > 1) {
                        val voice = model.voices.firstOrNull { it.id == style.voice }
                        Menu(voice?.let { "Voice: ${it.label}" } ?: "Voice", model.voices, { it.label }) { model.setVoice(it.id) }
                    }
                    TextButton(model.narrator::stop) { Text("Stop here") }
                }
            }
        }
    }
}

@Composable
private fun <T> Menu(label: String, options: List<T>, name: (T) -> String, onChoose: (T) -> Unit) {
    var open by remember { mutableStateOf(false) }
    Box {
        TextButton({ open = true }) {
            Text(label)
            Icon(painterResource(R.drawable.ic_arrow_drop_down), null)
        }
        DropdownMenu(open, { open = false }, Modifier.noticeTouches()) {
            for (option in options) DropdownMenuItem({ Text(name(option)) }, { open = false; onChoose(option) })
        }
    }
}
