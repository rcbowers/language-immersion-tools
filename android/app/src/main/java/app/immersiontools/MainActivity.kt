package app.immersiontools

import android.graphics.Color
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts.RequestPermission
import androidx.activity.viewModels
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.material3.FilterChip
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LifecycleEventEffect
import app.immersiontools.core.Fix
import app.immersiontools.core.JAPANESE
import app.immersiontools.core.SPANISH

fun languageName(code: String) = if (code == JAPANESE) "Japanese" else "Spanish"

class MainActivity : ComponentActivity() {
    private val model: MinerViewModel by viewModels()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val bars = SystemBarStyle.light(Color.TRANSPARENT, Color.TRANSPARENT) // the app has no dark theme
        enableEdgeToEdge(bars, bars)
        setContent { AppTheme { Surface(Modifier.fillMaxSize()) { App(model) } } }
    }
}

@Composable
private fun App(model: MinerViewModel) {
    val language by model.language.collectAsState()
    val photo by model.photo.collectAsState()
    val mining by model.session.state.collectAsState()
    val downloading by model.translator.downloading.collectAsState()
    var inSettings by rememberSaveable { mutableStateOf(false) }
    var refresh by remember { mutableIntStateOf(0) }
    val askAnki = rememberLauncherForActivityResult(RequestPermission()) { granted ->
        refresh++
        if (granted && !inSettings) model.session.addCard()
    }
    LifecycleEventEffect(Lifecycle.Event.ON_RESUME) { refresh++ } // AnkiDroid may have been set up meanwhile

    Column(Modifier.fillMaxSize().safeDrawingPadding()) {
        Row(
            Modifier.fillMaxWidth().padding(horizontal = 8.dp),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            for (code in listOf(SPANISH, JAPANESE)) {
                FilterChip(language == code, { model.setLanguage(code) }, { Text(languageName(code)) })
            }
            Spacer(Modifier.weight(1f))
            if (!inSettings) {
                if (photo.photo != null) TextButton(model::closePhoto) { Text("New photo") }
                TextButton({ inSettings = true }) { Text("Settings") }
            }
        }
        val bitmap = photo.photo
        when {
            inSettings -> SettingsScreen(
                model, language, refresh, { askAnki.launch(ANKI_PERMISSION) }, { inSettings = false }, Modifier.weight(1f)
            )
            bitmap == null -> {
                val message = photo.error ?: if (photo.reading) "Opening the photo…" else null
                message?.let { Text(it, Modifier.padding(12.dp)) }
                CameraScreen({ model.open(it) }, Modifier.weight(1f))
            }
            else -> {
                BackHandler { if (photo.picked != null) model.unpick() else model.closePhoto() }
                val hint = photo.error ?: when {
                    photo.reading -> "Reading text…"
                    photo.picked == null -> "Tap a sentence, or drag across the words you want."
                    else -> null
                }
                hint?.let { Text(it, Modifier.padding(horizontal = 12.dp, vertical = 6.dp), style = MaterialTheme.typography.bodyMedium) }
                PhotoView(
                    bitmap, photo.page, photo.picked,
                    onTapWord = { model.pickSentence(it) },
                    onDragWords = { first, last -> model.pickWords(first, last) },
                    onTapEmpty = model::unpick,
                    modifier = Modifier.weight(1f),
                )
                if (mining.line.isNotEmpty()) {
                    MiningSheet(
                        mining, downloading,
                        onTapWord = model.session::tap,
                        onExtend = model.session::extend,
                        onEdited = { model.session.setLine(it, mining.language) },
                        onAdd = model.session::addCard,
                        onFix = { if (it == Fix.GRANT_PERMISSION) askAnki.launch(ANKI_PERMISSION) else inSettings = true },
                        onClose = model::unpick,
                    )
                }
            }
        }
    }
}
