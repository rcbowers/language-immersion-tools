package app.immersiontools

import app.immersiontools.core.languageName
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.unit.dp
import app.immersiontools.core.log.LogFix
import app.immersiontools.core.log.Part

/** What was done since the last log, to be corrected and saved to a note. */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun LogScreen(model: ImmersionModel, onChooseFolder: () -> Unit, onSettings: () -> Unit, onBack: () -> Unit, modifier: Modifier = Modifier) {
    val open = model.log ?: return
    val draft = open.shown
    fun name(of: LogDraft) = (if (of.day == open.today) "Today" else "Yesterday") + " · " + languageName(of.language)
    Column(modifier.fillMaxSize(), horizontalAlignment = Alignment.CenterHorizontally) {
        TopBar(onBack) {
            Text("Log immersion", Modifier.weight(1f).padding(start = 8.dp), style = MaterialTheme.typography.titleLarge)
            ActionIcon(R.drawable.ic_settings, "Settings", onSettings)
        }
        Column(
            Modifier.weight(1f).widthIn(max = 640.dp).fillMaxWidth().verticalScroll(rememberScrollState()).padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(16.dp),
        ) {
            if (draft == null) {
                Hint("There is nothing new to log yet. Read a book or use photos for a while, then come back.")
                return@Column
            }
            if (open.drafts.size > 1) {
                FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    for (other in open.drafts) FilterChip(other === draft, { model.show(other) }, { Text(name(other)) }, enabled = !model.saving)
                }
            } else {
                Text(name(draft), style = MaterialTheme.typography.titleMedium)
            }
            Problem(model, onChooseFolder, onSettings)
            for (box in draft.boxes) Box(box, draft, model)
        }
        if (draft != null) Surface(Modifier.fillMaxWidth(), color = MaterialTheme.colorScheme.surface, shadowElevation = 12.dp) {
            Column(Modifier.padding(16.dp), horizontalAlignment = Alignment.CenterHorizontally) {
                Row(Modifier.widthIn(max = 608.dp).fillMaxWidth(), Arrangement.spacedBy(12.dp)) {
                    OutlinedButton(onBack, Modifier.weight(1f).heightIn(min = 52.dp), enabled = !model.saving) { Text("Cancel") }
                    Button(
                        model::save, Modifier.weight(1f).heightIn(min = 52.dp),
                        enabled = !model.saving && draft.boxes.any { it.savedTo == null && it.text.isNotBlank() },
                    ) { Text(if (model.saving) "Saving…" else if (draft.boxes.any { it.savedTo != null }) "Try again" else "Save") }
                }
            }
        }
    }
}

/** What went wrong when saving, or what is in the way of it. */
@Composable
private fun Problem(model: ImmersionModel, onChooseFolder: () -> Unit, onSettings: () -> Unit) {
    val problem = model.problem ?: when (val vault = model.vaultState) {
        VaultState.NotChosen -> LogProblem("Choose the folder of your Obsidian vault to save this in.", LogFix.CHOOSE_FOLDER)
        is VaultState.Lost -> LogProblem(vault.problem, LogFix.CHOOSE_FOLDER)
        is VaultState.Found, null -> return
    }
    MessageBox(
        problem.text, MaterialTheme.colorScheme.errorContainer, MaterialTheme.colorScheme.onErrorContainer,
        action = when (problem.fix) {
            LogFix.NONE -> null
            LogFix.CHOOSE_FOLDER -> "Choose folder"
            LogFix.OPEN_SETTINGS -> "Settings"
        },
        onAction = if (problem.fix == LogFix.CHOOSE_FOLDER) onChooseFolder else onSettings,
    )
}

@Composable
private fun Box(box: LogBox, draft: LogDraft, model: ImmersionModel) {
    val saved = box.savedTo
    if (saved != null) {
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
            Icon(painterResource(R.drawable.ic_check), null, tint = LocalExtraColors.current.success)
            Text("Added to $saved", style = MaterialTheme.typography.bodyMedium)
        }
        return
    }
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Hint(if (box.part == Part.NOTE) "Goes to ${draft.goesTo}" else "Rows for the table ${box.table}")
        OutlinedTextField(
            box.text, { box.text = it }, Modifier.fillMaxWidth().testTag("log ${box.part}"),
            readOnly = model.saving, textStyle = MaterialTheme.typography.bodyLarge,
        )
    }
}
