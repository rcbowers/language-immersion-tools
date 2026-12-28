package app.immersiontools

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.selection.toggleable
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.produceState
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.unit.dp
import app.immersiontools.core.log.Cell
import app.immersiontools.core.log.CellValue
import app.immersiontools.core.log.DEFAULT_TEMPLATE
import app.immersiontools.core.log.LogTarget
import app.immersiontools.core.log.NotePlace
import app.immersiontools.core.log.NoteTable
import app.immersiontools.core.log.Placeholder
import app.immersiontools.core.log.ScreenOff
import app.immersiontools.core.log.TableTarget
import java.io.IOException

private fun idleName(minutes: Int?) = when (minutes) { null -> "Never"; 1 -> "1 minute"; else -> "$minutes minutes" }

/** The settings for counting time, and for logging it in [language]'s notes. */
@Composable
fun LogSettings(model: ImmersionModel, language: String, onChooseFolder: () -> Unit) {
    val options by model.options.collectAsState(null)
    options?.let { now ->
        Group("Immersion log") {
            Toggle("Log immersion to Obsidian", now.enabled) { on -> model.setOptions { it.copy(enabled = on) } }
            Hint("Writes what you read and heard, how long, and your new words into your notes.")
        }
    }
    if (options?.enabled != true) return
    options?.let { now ->
        Group("Immersion time") {
            Choice("Stop counting after no activity for", idleName(now.idleMinutes), ImmersionOptions.IDLE.map(::idleName)) { name ->
                model.setOptions { it.copy(idleMinutes = ImmersionOptions.IDLE.first { minutes -> idleName(minutes) == name }) }
            }
            Choice("Listening with the screen off", now.screenOff.label, ScreenOff.entries.map { it.label }) { label ->
                model.setOptions { it.copy(screenOff = ScreenOff.entries.first { choice -> choice.label == label }) }
            }
            Hint("Any touch counts as activity, and so does reading aloud.")
        }
    }
    Group("Obsidian") {
        VaultFolder(model.vaultState, onChooseFolder)
        // What is typed is kept here, because saving it takes a moment.
        val saved by produceState<Pair<String, LogTarget>?>(null, language) {
            model.target(language).collect { if (value?.first != language) value = language to it }
        }
        saved?.takeIf { it.first == language }?.let { (_, first) ->
            key(language) {
                var target by remember { mutableStateOf(first) }
                Target(model, target, options?.screenOff ?: ScreenOff.SEPARATE) {
                    target = it
                    model.setTarget(language, it)
                }
            }
        }
    }
}

@Composable
private fun VaultFolder(state: VaultState?, onChoose: () -> Unit) {
    if (state is VaultState.Lost) {
        MessageBox(
            state.problem, MaterialTheme.colorScheme.errorContainer, MaterialTheme.colorScheme.onErrorContainer,
            action = "Choose folder", onAction = onChoose,
        )
        return
    }
    Row(horizontalArrangement = Arrangement.spacedBy(12.dp), verticalAlignment = Alignment.CenterVertically) {
        Column(Modifier.weight(1f)) {
            Text("Vault folder", style = MaterialTheme.typography.labelLarge)
            Hint((state as? VaultState.Found)?.name ?: "Not chosen")
        }
        OutlinedButton(onChoose) { Text(if (state is VaultState.Found) "Change" else "Choose folder") }
    }
}

@Composable
private fun Target(model: ImmersionModel, target: LogTarget, screenOff: ScreenOff, onTarget: (LogTarget) -> Unit) {
    var browsing by remember { mutableStateOf(false) }
    var explaining by remember { mutableStateOf(false) }
    val hasVault = model.vaultState is VaultState.Found
    Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
        OutlinedTextField(
            target.note, { onTarget(target.copy(note = it)) }, Modifier.fillMaxWidth().testTag("note"), label = { Text("Note") }, singleLine = true,
            trailingIcon = { ActionIcon(R.drawable.ic_search, "Find the note", { browsing = true }, enabled = hasVault) },
        )
        Hint("It is made if it doesn't exist. The name can have the date in it, such as Daily/{date:yyyy-MM-dd}.md.")
    }
    Choice("Where in the note", target.place.label, NotePlace.entries.map { it.label }) { label ->
        onTarget(target.copy(place = NotePlace.entries.first { it.label == label }))
    }
    if (target.place == NotePlace.HEADING) {
        OutlinedTextField(target.heading, { onTarget(target.copy(heading = it)) }, Modifier.fillMaxWidth().testTag("heading"), label = { Text("Heading") }, singleLine = true)
        Hint("Logs are added at the end of its section. Headings in the text below should be smaller than this one.")
    }
    Column {
        OutlinedTextField(
            target.template, { onTarget(target.copy(template = it)) }, Modifier.fillMaxWidth().testTag("template"),
            label = { Text("Text format") }, textStyle = MaterialTheme.typography.bodyMedium,
        )
        Row {
            TextButton({ explaining = true }) { Text("Placeholders") }
            TextButton({ onTarget(target.copy(template = DEFAULT_TEMPLATE)) }, enabled = target.template != DEFAULT_TEMPLATE) { Text("Reset to default") }
        }
    }
    HorizontalDivider()
    Toggle("Also add to a table", target.toTable) { onTarget(target.copy(toTable = it)) }
    if (target.toTable) {
        TableFields(model, "Table", target.table, hasVault) { onTarget(target.copy(table = it)) }
        if (screenOff == ScreenOff.SEPARATE && target.table != null) {
            HorizontalDivider()
            Toggle("Another table for listening with the screen off", target.listeningApart) { onTarget(target.copy(listeningApart = it)) }
            if (target.listeningApart) TableFields(model, "Listening table", target.listeningTable, hasVault) { onTarget(target.copy(listeningTable = it)) }
        }
    }
    if (browsing) NoteDialog(model, { browsing = false }) {
        browsing = false
        onTarget(target.copy(note = it))
    }
    if (explaining) PlaceholderDialog { explaining = false }
}

@Composable
private fun Toggle(label: String, on: Boolean, onChange: (Boolean) -> Unit) {
    Row(
        Modifier.fillMaxWidth().heightIn(min = 48.dp).toggleable(on, role = Role.Switch, onValueChange = onChange),
        Arrangement.spacedBy(12.dp), Alignment.CenterVertically,
    ) {
        Text(label, Modifier.weight(1f), style = MaterialTheme.typography.bodyLarge)
        Switch(on, null)
    }
}

/** Which table, and what goes in its columns. */
@Composable
private fun TableFields(model: ImmersionModel, title: String, target: TableTarget?, hasVault: Boolean, onTarget: (TableTarget) -> Unit) {
    var choosing by remember { mutableStateOf(false) }
    Row(horizontalArrangement = Arrangement.spacedBy(12.dp), verticalAlignment = Alignment.CenterVertically) {
        Column(Modifier.weight(1f)) {
            Text(title, style = MaterialTheme.typography.labelLarge)
            Hint(target?.let { "${it.table.name()} in ${it.note}" } ?: if (hasVault) "Not chosen" else "Choose the vault folder first")
        }
        OutlinedButton({ choosing = true }, enabled = hasVault) { Text(if (target == null) "Choose table" else "Change table") }
    }
    if (target != null) {
        Choice("New rows go", place(target.top), listOf(place(false), place(true))) { onTarget(target.copy(top = it == place(true))) }
        target.table.columns.forEachIndexed { index, column ->
            val cell = target.cells.getOrElse(index) { Cell() }
            fun set(new: Cell) = onTarget(target.copy(cells = List(target.table.columns.size) { if (it == index) new else target.cells.getOrElse(it) { Cell() } }))
            Choice(column.ifEmpty { "Column ${index + 1}" }, cell.value.label, CellValue.entries.map { it.label }) { label ->
                set(cell.copy(value = CellValue.entries.first { it.label == label }))
            }
            if (cell.value == CellValue.TEXT) {
                OutlinedTextField(cell.text, { set(cell.copy(text = it)) }, Modifier.fillMaxWidth(), label = { Text("Text for $column") }, singleLine = true)
            }
        }
    }
    if (choosing) TableDialog(model, { choosing = false }) {
        choosing = false
        onTarget(it)
    }
}

private fun place(top: Boolean) = if (top) "At the top" else "At the bottom"
private fun NoteTable.name() = label.ifEmpty { columns.joinToString(" · ") }

// ---- dialogs -------------------------------------------------------------------------

@Composable
private fun Dialog(title: String, onDismiss: () -> Unit, onBack: (() -> Unit)? = null, content: @Composable () -> Unit) = AlertDialog(
    onDismiss, modifier = Modifier.noticeTouches(),
    confirmButton = { TextButton(onDismiss) { Text(if (onBack == null) "Close" else "Cancel") } },
    dismissButton = onBack?.let { { TextButton(it) { Text("Back") } } },
    title = { Text(title) }, text = content,
)

@Composable
private fun PlaceholderDialog(onDismiss: () -> Unit) = Dialog("Placeholders", onDismiss) {
    LazyColumn(verticalArrangement = Arrangement.spacedBy(10.dp)) {
        item { Hint("A line is left out when its placeholders have nothing to say. Lines about a book are repeated for each one.") }
        items(listOf("date" to "The day. {date:d MMMM yyyy} writes it in another way.") + Placeholder.entries.map { it.key to it.meaning }) { (key, meaning) ->
            Text("{$key}", style = MaterialTheme.typography.titleSmall)
            Hint(meaning)
        }
    }
}

/** What was asked for, or why there is no answer; null while waiting. */
@Composable
private fun <T> ask(key: Any?, question: suspend () -> T): Result<T>? {
    var answer by remember(key) { mutableStateOf<Result<T>?>(null) }
    LaunchedEffect(key) {
        answer = try { Result.success(question()) } catch (e: IOException) { Result.failure(e) }
    }
    return answer
}

@Composable
private fun <T> Answer(result: Result<T>?, content: @Composable (T) -> Unit) {
    if (result == null) Text("Looking in the vault…")
    else result.fold({ content(it) }) { Text(it.message.orEmpty(), color = MaterialTheme.colorScheme.error) }
}

@Composable
private fun NoteDialog(model: ImmersionModel, onDismiss: () -> Unit, onNote: (String) -> Unit) {
    var folder by remember { mutableStateOf(emptyList<String>()) }
    val entries = ask(folder) { model.browse(folder) }
    Dialog(folder.lastOrNull() ?: "Choose a note", onDismiss, { folder = folder.dropLast(1) }.takeIf { folder.isNotEmpty() }) {
        Answer(entries) { found -> Entries(found, { folder = folder + it }) { onNote((folder + it).joinToString("/")) } }
    }
}

@Composable
private fun Entries(found: List<VaultEntry>, onFolder: (String) -> Unit, onNote: (String) -> Unit) {
    if (found.isEmpty()) return Text("There are no notes in this folder.")
    LazyColumn {
        items(found) { entry ->
            Row(
                Modifier.fillMaxWidth().clickable { if (entry.isFolder) onFolder(entry.name) else onNote(entry.name) }.heightIn(min = 48.dp),
                Arrangement.spacedBy(12.dp), Alignment.CenterVertically,
            ) {
                Icon(painterResource(if (entry.isFolder) R.drawable.ic_folder else R.drawable.ic_note), if (entry.isFolder) "Folder" else null)
                Text(if (entry.isFolder) entry.name else entry.name.dropLast(3), style = MaterialTheme.typography.bodyLarge)
            }
        }
    }
}

@Composable
private fun TableDialog(model: ImmersionModel, onDismiss: () -> Unit, onTable: (TableTarget) -> Unit) {
    var note by remember { mutableStateOf<String?>(null) }
    val chosen = note ?: return NoteDialog(model, onDismiss) { note = it }
    val tables = ask(chosen) { model.tables(chosen) }
    Dialog("Choose a table", onDismiss, { note = null }) {
        Answer(tables) { found ->
            if (found.isEmpty()) Text("There are no tables in this note.")
            else LazyColumn {
                items(found) { table ->
                    val single = found.count { it == table } == 1
                    Column(
                        Modifier.fillMaxWidth().clickable(enabled = single) { onTable(TableTarget.of(chosen, table)) }.heightIn(min = 48.dp).padding(vertical = 8.dp),
                        Arrangement.spacedBy(2.dp),
                    ) {
                        Text(table.label.ifEmpty { "Table without a label" }, style = MaterialTheme.typography.titleSmall)
                        Hint(if (single) table.columns.joinToString(" · ") else "Another table has the same label and columns. Give this one a label of its own first.")
                    }
                }
            }
        }
    }
}
