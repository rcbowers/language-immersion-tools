package app.immersiontools

import androidx.annotation.DrawableRes
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.RowScope
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.selection.selectable
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LocalContentColor
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.ButtonDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.input.pointer.PointerEventPass
import androidx.compose.ui.input.pointer.PointerEventType
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import app.immersiontools.core.Fix
import app.immersiontools.core.JAPANESE
import app.immersiontools.core.SPANISH

val LANGUAGES = listOf(SPANISH, JAPANESE)
fun languageName(code: String) = if (code == JAPANESE) "Japanese" else "Spanish"

@Composable
fun ActionIcon(@DrawableRes icon: Int, label: String, onClick: () -> Unit, modifier: Modifier = Modifier, enabled: Boolean = true) {
    IconButton(onClick, modifier, enabled = enabled) { Icon(painterResource(icon), label) }
}

@Composable
fun LanguagePicker(language: String, onLanguage: (String) -> Unit) {
    var open by remember { mutableStateOf(false) }
    Box {
        TextButton(
            { open = true },
            Modifier.semantics { contentDescription = "Language: ${languageName(language)}" },
            colors = ButtonDefaults.textButtonColors(contentColor = LocalContentColor.current),
        ) {
            Text(languageName(language), style = MaterialTheme.typography.titleMedium)
            Icon(painterResource(R.drawable.ic_arrow_drop_down), null)
        }
        DropdownMenu(open, { open = false }, Modifier.noticeTouches()) {
            for (code in LANGUAGES) {
                DropdownMenuItem(
                    { Text(languageName(code)) },
                    { open = false; onLanguage(code) },
                    trailingIcon = { if (code == language) Icon(painterResource(R.drawable.ic_check), "Selected") },
                )
            }
        }
    }
}

/** Told about every touch, also in dialogs and menus. */
val LocalOnTouch = staticCompositionLocalOf { {} }

/** Notice touches without taking them away from what is touched. */
@Composable
fun Modifier.noticeTouches(): Modifier {
    val onTouch by rememberUpdatedState(LocalOnTouch.current)
    return pointerInput(Unit) {
        awaitPointerEventScope {
            while (true) {
                val event = awaitPointerEvent(PointerEventPass.Initial)
                if (event.type == PointerEventType.Press || event.type == PointerEventType.Release) onTouch()
            }
        }
    }
}

/** Back (if there is somewhere to go), then [content]. */
@Composable
fun TopBar(onBack: (() -> Unit)? = null, content: @Composable RowScope.() -> Unit) {
    Row(Modifier.fillMaxWidth().heightIn(min = 56.dp).padding(horizontal = 4.dp), verticalAlignment = Alignment.CenterVertically) {
        if (onBack != null) ActionIcon(R.drawable.ic_arrow_back, "Back", onBack)
        content()
    }
}

/** The bar of the camera and photo screens. */
@Composable
fun MainBar(language: String, onLanguage: (String) -> Unit, onSettings: () -> Unit, onBack: (() -> Unit)? = null) = TopBar(onBack) {
    LanguagePicker(language, onLanguage)
    Spacer(Modifier.weight(1f))
    ActionIcon(R.drawable.ic_settings, "Settings", onSettings)
}

/** A message that stays until it is dealt with. */
@Composable
fun MessageBox(text: String, container: Color, content: Color, modifier: Modifier = Modifier, action: String? = null, onAction: () -> Unit = {}) {
    Surface(modifier.fillMaxWidth(), MaterialTheme.shapes.medium, container, content) {
        Row(Modifier.padding(start = 16.dp, end = 4.dp), verticalAlignment = Alignment.CenterVertically) {
            Text(
                text,
                Modifier.weight(1f).padding(vertical = 14.dp).semantics { liveRegion = LiveRegionMode.Polite },
                style = MaterialTheme.typography.bodyMedium,
            )
            if (action != null) {
                TextButton(onAction, colors = ButtonDefaults.textButtonColors(contentColor = content)) { Text(action) }
            } else {
                Spacer(Modifier.padding(end = 12.dp))
            }
        }
    }
}

fun fixLabel(fix: Fix): String? = when (fix) {
    Fix.NONE -> null
    Fix.GRANT_PERMISSION -> "Allow"
    Fix.CHOOSE_DECK -> "Choose deck"
    Fix.OPEN_SETTINGS -> "Settings"
    Fix.INSTALL_ANKI -> "Get AnkiDroid"
    Fix.OPEN_ANKI -> "Open AnkiDroid"
}

@Composable
fun DeckDialog(language: String, current: String, anki: AnkiLookup, onDeck: (String) -> Unit, onFix: (Fix) -> Unit, onDismiss: () -> Unit) {
    AlertDialog(
        onDismiss, modifier = Modifier.noticeTouches(),
        confirmButton = {
            (anki as? AnkiLookup.Problem)?.let { problem -> fixLabel(problem.fix)?.let { TextButton({ onFix(problem.fix) }) { Text(it) } } }
        },
        dismissButton = { TextButton(onDismiss) { Text("Cancel") } },
        title = { Text("Deck for ${languageName(language)} cards") },
        text = {
            when (anki) {
                AnkiLookup.Loading -> Text("Asking AnkiDroid…")
                is AnkiLookup.Problem -> Text(anki.message)
                is AnkiLookup.Found -> LazyColumn {
                    items(anki.choices.decks) { deck ->
                        Row(
                            Modifier.fillMaxWidth().heightIn(min = 48.dp)
                                .selectable(deck == current, role = Role.RadioButton) { onDeck(deck) },
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            RadioButton(deck == current, null, Modifier.padding(end = 12.dp))
                            Text(deck, style = MaterialTheme.typography.bodyLarge)
                        }
                    }
                }
            }
        },
    )
}
