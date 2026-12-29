# Quick-Start Agent Guide

This codebase is for Language Immersion Tools, a custom-written app for active immersion in foreign language content and mining unknown words into Anki cards.

## ⚠ Binding Contract

The file `docs/architecture_design_readme.md` is a **binding architectural contract**. All code changes MUST follow its rules. This guide provides quick reference to the most critical patterns.

---

## 🏗 Quick Architecture Reference

### 4-Layer Dependency Rules

```
┌─────────────────┐
│   GUI Layer     │ ──┐
│ (Widgets, UI)   │   │
└─────────────────┘   │
                      ├──> Core Layer (State, Services)
┌─────────────────┐   │     • NO Qt GUI imports
│ Integrations    │ ──┤     • Pure business logic
│ (Anki, APIs)    │   │     • Single source of truth
└─────────────────┘   │
                      │
┌─────────────────┐   │
│   Media Layer   │ ──┘
│ (Parsers, SRT)  │
└─────────────────┘

```

### What Goes Where

| Layer | Path | Contains | Can Import | CANNOT Have |
|-------|------|----------|------------|-------------|
| **Core** | `src/immersion_app/core/` | State managers, services, domain logic | Pure Python, QObject/Signal only | ❌ QWidget, QLabel, any GUI |
| **GUI** | `src/immersion_app/gui/` | Widgets, windows, controllers, theme | Core layer | ❌ Business logic, direct service calls |
| **Integrations** | `src/immersion_app/integrations/` | External APIs (Anki, translation) | Core models | ❌ GUI imports |
| **Media** | `src/immersion_app/media/` | Parsers (SRT, PDF utils) | Core models | ❌ GUI imports |

**Reference:** `docs/architecture_design_readme.md`, *Layer Architecture*

---

## ✅ Critical Rules Checklist

### State Management

- [ ] State lives in Core layer state managers (NOT in widgets)
- [ ] State managers emit signals when state changes
- [ ] Widgets listen to state changes, never store state
- [ ] Single source of truth for every piece of data

**Anti-pattern:**
```python
# ❌ BAD: Widget storing state
class MyWidget(QWidget):
    def __init__(self):
        self._current_mode = "pdf"  # State duplication!
```

**Correct pattern:**
```python
# ✓ GOOD: Widget reads from state manager
class MyWidget(QWidget):
    def __init__(self, mode_manager: ModeManager):
        self.mode_manager = mode_manager
        self.mode_manager.mode_changed.connect(self._on_mode_changed)
```

**Reference:** `docs/architecture_design_readme.md`, *State Management Rules*

### Widget Design

- [ ] Widgets are pure presentation (no business logic)
- [ ] Widgets emit signals for user actions
- [ ] Widgets expose public methods for display configuration
- [ ] Widgets use Theme for ALL styling (no hardcoded values)
- [ ] Widgets don't know about other widgets (use signals)

**Reference:** `docs/architecture_design_readme.md`, *Widget Design Contract*

### Styling (Theme System)

- [ ] ALL colors come from `Theme` constants
- [ ] ALL fonts use `Theme.FONT_*` constants
- [ ] ALL spacing uses `Theme.*_HEIGHT` or `Theme.*_WIDTH`
- [ ] Use `Theme.get_button_style()` for buttons
- [ ] Use `Theme.get_label_style()` for labels
- [ ] Icons on buttons come from `button_icon()` (`gui/widgets/line_icons.py`), not from characters: Windows shows many as coloured emoji. Ticks and dropdown arrows are pictures made by `tools/draw_control_images.py`
- [ ] Every window must fit 1280 x 670: open larger dialogs with `resize_to_fit()`, and let bars give way (`CommandBar._fit`)

### Async Operations

- [ ] All I/O and network calls use QRunnable workers
- [ ] Workers emit signals on completion/error
- [ ] Never block UI thread
- [ ] Never call `QApplication.processEvents()`

**Reference:** `docs/architecture_design_readme.md`, *Async Operations*

### Testing

- [ ] ALL new code has tests
- [ ] State managers: pure Python unit tests
- [ ] Services: mock external dependencies
- [ ] Widgets: test signal emission (use pytest-qt)
- [ ] Controllers: integration tests with mocked services

**Reference:** `docs/architecture_design_readme.md`, *Testing Requirements*

---

## 📚 Exemplar Files (Study These First)

Before implementing similar functionality, study these exemplar files:

| What You're Building | Study This File | What It Demonstrates |
|---------------------|-----------------|---------------------|
| State manager | `src/immersion_app/core/mode.py` | Perfect state management, validation, signals |
| Widget | `src/immersion_app/gui/widgets/command_bar.py` | Signal-based communication, no business logic |
| Theme/styling | `src/immersion_app/gui/theme.py` | Centralized design tokens, no magic numbers |
| Tests | `tests/test_mode_manager.py` | Unit testing, signal capture, state transitions |

### ⚠ Main window: keep it small

**`src/immersion_app/gui/main_window.py`** (~640 lines) only builds things, in a fixed order: `_build_ui()` creates the widgets, `__init__` creates the controllers, and `_connect_widgets()` connects them. So nothing needs `hasattr`.
- New logic goes to a service or controller, new widgets to `gui/widgets/`. Connect them in `_connect_widgets()`
- `PdfPage` and `VideoPage` are the pages; `PlayerController` owns the media player, `PopoverController` the translation popover, `WordHighlightController` the highlighted words

**Reference:** `docs/architecture_design_readme.md`, *Refactoring Mandate*

---

## Domain Services

These services have been extracted from `main_window.py` and exist in `core/`:

- ✅ `TranslationService` - Translation cache, backends, async requests
- ✅ `AnkiService` - Anki connection, card queue, add/process operations
- ✅ `PDFService` - PDF **and EPUB** documents (`doc_kind`, reflow layout for EPUB, TOC, chapter locations, rendering, word extraction, context)
- ✅ `VideoService` - Subtitle management, timing, context

**If your feature needs one of these**, extend the service and its tests.

**Reference:** `docs/architecture_design_readme.md`, *Service Layer Pattern*

### Unified immersion workspace

- The main app always opens to the launcher. `WorkspaceMode.SCREEN` and `WorkspaceMode.LOOKUP` need no loaded media. Recent files and the library resume saved positions.
- `TranslationService` owns the backends and the cache. All modes (`auto`, `offline`, `online`) go through `AutomaticBackend`; the side that isn't wanted is `None`. Workers capture the language pair when starting a translation.
- Background translation over the internet goes only through `core/online_prefetch.py` (newest page, batches, back-off). Never send words one by one. It waits until the Google note was shown.
- Offline packs: `integrations/language_packs.py` downloads files pinned by commit and hash in `language_pack_catalogue.py` into the folders `MarianMTTranslationBackend` uses. Before adding a pack, check its translations of single words, not only sentences. `TranslationSetupController` handles packs, mode, DeepL key and the Google note for both Settings dialogs.
- `MiningCard` in `core/mining_card.py` is the shared card model. `AnkiService.submit_card_async()` implements add, queue fallback and explicit queueing with origin-tagged outcomes. `MiningController` records successful additions across all modes.
- Lookup uses `lookup_service.py`, `lookup_state.py`, `lookup_recent.py`, `lookup_tasks.py`, `word_suggestions.py`, `LookupController` and `LookupPanel`. Reference translations are separate from card drafts, and reading position determines the nearest match.
- Screen Miner uses `ScreenWorkspaceController` for the floating window and hotkey lifecycle, `ScreenMinerController` for capture/mining, `screen_miner_service.py` for context and card building, `screen_miner_state.py`, `screen_miner_settings.py`, `tokenizer.py` and `integrations/ocr_backends.py`. Only hotkey, geometry and the invisible color scheme have their own settings file.
- OCR is `ScreenOcr`: `NeuralOcr` (RapidOCR, for pixel fonts) with `TesseractOcr` as fallback. Keep the detector's `limit_type=max`; the default takes seconds on small captures.
- `TranslationService.word_translator(blocks)` translates a word as its sentence uses it (`core/word_in_context.py` picks among the offline translator's alternatives). Pasted text goes through `pasted_line`; only typed line breaks are kept.
- `GlobalHotkey` uses `RegisterHotKey` on Windows and an X11 grab on Linux. `core/capture_support.capture_problem()` says where capturing can't work; ask it, not `sys.platform`. The PyInstaller spec downloads the OCR models (`NeuralOcr.load_all`) and bundles them.
- `immerse <mode>` is parsed in `app.parse_args` and opened by `gui/controllers/startup.py`. Collapsed state lives in `ScreenMinerState.collapsed`; `ScreenMinerTab` is the edge tab.
- `run_immersion.sh` sets `IMMERSION_DETACH=1`; `core/detach.py` then frees the terminal and sends raw output to `logs/launcher.log`. Use `--terminal` to see the log live. `scripts/install_menu_entry.sh` writes the Linux menu entry; its `StartupWMClass` must equal the application name set in `app.main`.
- Worker signals connect to methods of long-lived QObjects. The offline queue has short write locks and a separate batch processing lock, so cards appended during processing are preserved.

### Messages to the user

- `StatusState` (core) holds the one current status message; `window._set_status(message, level)` sets it. `FeedbackController` shows it, and the card toast, in tool windows, because a video covers child widgets.
- Errors shown to the user go through `core/user_messages.py`, which turns technical text into plain sentences. `SelectionState.translation_error` / `translation_pending` say what state a translation is in; don't compare its text.

### Anki setup, queue and Undo

- `core/anki_guide.py` turns an `AnkiSetupStatus` into an `AnkiGuide`: the state, its text and the one action that fixes it. `AnkiSetupController` publishes it (`guide_changed`) and runs the action (`fix()`). Show Anki's state from the guide only; `is_connected` means "ready for cards", not "Anki is open".
- `AnkiService` looks for Anki every 10 seconds while it isn't ready (`start_watching`). These quiet checks only emit signals when something changed.
- Queue entries may carry `auto_send` (meant for Anki right away, so sent once Anki is ready) and `error` (why it wasn't sent). `queue_store.same_card()` ignores both. `QueueController` owns the queue window; don't change entries while `processing_queue` is true.
- *Undo* goes through `AnkiService.undo_card_async(payload)`: it deletes the note with the payload's `note_id`, or else the queue entry.

### Keeping data safe

- `core/data_backup.py` keeps rolling copies of the state file in `state/backups`, restores the newest good one when the file is damaged, and makes and applies export files. Never fall back to defaults for a file that exists but can't be read: set it aside first (`is_damaged`, `recover`).
- Restoring an export only prepares it; `apply_pending_restore()` swaps the files at the next start, before anything is in memory. New JSON files in `state/` or `queue/` are included by themselves.
- `gui/single_instance.py` holds one lock per data folder. A second start sends its mode and file to the first (`startup.open_again`).

### Video

- `SRTParser` in `media/subtitle_parser.py` reads every subtitle format (`SUBTITLE_SUFFIXES`) and guesses the encoding; read subtitle files only through it.
- Pausing has two owners in `VideoController`: `_resume_after_lookup` (a clicked word, ended by the popover's `closed` signal) and `_resume_after_edit` (the card dialog). Playing or pausing by hand clears the first.
- Speed and volume live in the preferences; change them with `VideoController.set_speed/set_volume`.
- `SubtitleGenerationController` runs Whisper. Progress and cancelling work through a stand-in for the `tqdm` bar in Whisper's own modules.

### Switching modes

- `ModeSwitchController.switch_to(mode)` is the entry point for user-requested mode changes (`ModeSwitchButton` and Ctrl+1-4, listed in `MODE_CHOICES`). Reading and video stay loaded in the background and are resumed; without an open file the file dialog opens.
- Clean-up on leaving a mode hangs off `ModeManager.mode_changed`, so it also runs when a file is opened from another mode. Background PDF renders and video position updates must not touch shared source state (`current_source_*`, page controls).

### Counting words

- `src/immersion_app/words/<language>.txt.gz` gives each word's base form and rank. `tools/build_word_lists.py` makes the lists (its header says what it needs); fix a wrong base form in its `CORRECTIONS`, never in the lists. `core/word_forms.py` reads them: loading takes up to a second, so not on the UI thread.
- `core/word_count_job.py` counts in a process of its own and talks to the window through files in `word-counts/`, a cache that may be deleted. Raise its `VERSION` when counting changes. `media/text_sections.py` reads sources by section, `core/word_count.py` counts.
- `WordCountService` runs the job and restarts it without the section that crashed it. `KnownWordsState` holds choices, marks and cards for each language; `BookWords` holds the open page. `WordsController` and `WordsDialog` show it; colours of the states come from `Theme.word_state_color`.
- `core/known_words.py` decides what is known: a mark by hand (`core/word_marks.py`), then the common words, then the cards. Changing the choices needs no new count.
- `WordHighlighter` (core) decides what is highlighted, `WordHighlightController.shows(word)` answers for pages and subtitles. Call `rebuild()` when something it depends on changes. All words of the cards are read again only for the choices that need them.

### Languages without spaces

- `core/tokenizer.py` splits Japanese and Chinese everywhere; check `UNSPACED_LANGUAGES`, never the language codes. Its packages are normal dependencies and are listed in `packaging/immersion.spec`.
- On a page, `PDFService.render_page(split_language=...)` replaces MuPDF's words with `SplitWord`s from `core/page_words.py`. They work like MuPDF's word tuples, but a word that runs over a line end has one part per line: use `whole_text(word)` for its text and `text_of(words)` to join words, not `" ".join`.
- `PDFService.context_and_span()` gives the sentence and the word's place in it; `SelectionState.word_span` takes it to the card. Subtitle lines are split by `VideoService` when they are first shown.
- Tests: `tests/book_files.py` writes small Japanese and Chinese EPUBs and PDFs.

### Start page and first run

- `WelcomePage` (widget) and `WelcomeController` own the start page. `user_data["onboarding"]["setup_done"]` decides whether a new user sees `SetupPanel`; a loaded settings file without that key belongs to an existing user. Window tests need a settings file, or they start in the setup.
- `core/samples.py` turns `samples/<language>.html` into an EPUB in the data folder. A new language needs a story there: public domain worldwide, not only in the US.
- `WorkspaceController.open_path()` opens any document or video where it was left. `FileDropController` handles dropped files.
- Text that wraps inside centred or stacked layouts needs `WrappedLabel`, or it is cut off.

### Reading mode: page colour, popover and touch

- Pages are tinted with `Theme.paper_rgb(mode)` (the palette's `SURFACE`). Core gets it as a plain `paper` int, and it is part of the render cache key.
- `TranslationPopover.position_beside_page()` places the popover in reading mode; video uses `position_near_word()`. `PopoverController.place()` recomputes it on scroll and resize.
- `gui/widgets/touch_gestures.py` handles all finger input: `TouchGestures` (tap, scroll, double-tap-drag, pinch) for widgets with words, `enable_touch_scrolling()` for ordinary scroll areas. Clickable items inside a scroll area must act on release (`is_click()`).
- Tests send real touch events with `tests/gui/touch_helpers.py`.
- Form dropdowns use `NoScrollComboBox`; style `SettingsDialog` widgets through `_style()` so *Apply* can restyle them.

### Study time and the immersion log

- `UsageTimeTracker` is the only thing that measures time; see `docs/usage-time-tracking.md`. In Screen Miner it ignores the focus and has a longer idle limit.
- `core/immersion_log/` ports the Android log: `activity.py` keeps what isn't logged (`ImmersionRecord`), `draft.py` fills the template and table cells, `notes.py` and `tables.py` edit Markdown as text in, text out and may only insert, `vault.py` reads and writes the folder. Both sides test against `tests/fixtures/log_parity.json`: change where text goes, dates or placeholders on both sides, and add the case there.
- `ImmersionLogController` feeds the record, runs *Tools → Log immersion* and does the disk work for `LogSettingsPanel`. A note or table counts as logged only after it was written (`mark_done`), so a retry never writes twice. A new way to look up a word needs a `word_looked_up` signal connected there.

### Android app (`android/`)

- Kotlin, separate from the Python code. `android/core` has no Android imports and holds the logic (`MiningSession`, `PageText`, `Cards.kt`, `CardWriter.kt`); `android/app` holds the Compose screens, camera, ML Kit and AnkiDroid.
- Photos are read by `PageReader` in `android/core/.../ocr` (PaddleOCR models, ONNX Runtime): detect, straighten each line along its curve, recognise, join into paragraphs. `PageReaderTest` runs the real models on the pictures in `core/src/test/resources/photos`. ML Kit is the *Fast* option and the fallback. Gradle downloads the models to `android/models` (not in git).
- `Cards.kt` and `Tokenizer.kt` port `screen_miner_service.py`, `tokenizer.py` and `highlight_word_in_sentence`. Both sides test against `tests/fixtures/mining_parity.json`: change card formatting or sentence splitting on both sides, and add the case there.
- Cards go through `CardQueue` (core), never straight to `Services.add`: it keeps them in `cards/waiting.json` when the result is `unavailable`, and `MinerViewModel.sendWaiting()` sends them when AnkiDroid answers again.
- `SetupScreen` is for new users only (`Settings.needsSetup`). What other apps share arrives as `Shared` in `MinerViewModel.shared`. The activity is `singleTask`, so there is only ever one view model writing the files.
- Languages are listed in `core/.../Languages.kt`; ask `isUnspaced()`, never the language codes. Word lists are the desktop's own files (`src/immersion_app/words`), packed in by Gradle and read by `WordForms`. `ChineseSplitter` ports jieba; its data comes from `android/tools/chinese_data.py`.
- `core/.../words` ports the desktop's counting (`word_count.py`, `known_words.py`, `card_text.py`). Both sides test against `tests/fixtures/counting_parity.json`. Japanese may differ by a point or two: the phone splits it with a smaller dictionary.
- `WordsModel` counts books (`countBook`, resumable through `CountFile`), reads cards (`readCardWords` over AnkiDroid's notes search; there is no interval column, so `prop:ivl>=21` gives the mature ones) and holds the marks. Raise `VERSION` in `WordFiles.kt` when counting changes. `marksText` and the desktop's `word_import.write_marks` write the same file.
- Books: `core/.../book` parses EPUBs (`Epub.kt`) and PDFs (`Pdf.kt`, a port of `pdf_text_extractor.py`; `Prose.kt` ports `split_sentences(prose=True)`) into a `Book` of blocks. `BookFile` caches it: raise its `VERSION` when parsing changes. `paginate` fills pages, `ReadingSession` picks words and drives a `MiningSession`. In `app`, `ReaderModel` holds the library and place, `BookLayout` measures text, `BookScreen` draws pages and handles touch.
- Listening: `Narrator` (core) holds the state and hands sentences from `Script` to a `Speaker`; ignore anything the speaker says about an utterance that was given up. `PhoneSpeaker` is Android's text-to-speech plus audio focus, `ListeningService` the lock screen. `ReaderModel.follow()` moves the page with the voice, `goTo()` pauses it.
- Places in a book are characters, not pages. `LaidText` corrects character positions in justified lines, which Android reports as if they weren't justified: use it for hit-testing and highlights.
- Immersion log: `core/.../log`. `ActivityTracker` is told what happens (screen, touch, page, voice, card) and works out times from the clock it is given; `ActivityFile` keeps the unlogged activity. A draft covers the items `close()` returns, and `markDone()` removes them once every `Part` (note, table, listening table) is written, so a retry never writes twice. `Draft.kt` fills the template, `Notes.kt` and `Tables.kt` edit Markdown as text in, text out and may only insert.
- In `app`, `ImmersionModel` holds the tracker, the open log and saving; `Vault` (behind `Services`) reads and writes notes through Android's folder access, `PhoneVaultTest` runs it on a real folder. New dialogs and menus need `Modifier.noticeTouches()`, or touches in them don't count as activity. Never shorten a book's title in a log.
- Screens take plain state and callbacks; everything outside the app goes through `Services`. `ScreensTest` and `ReaderScreensTest` run the real app on fakes and save a picture of each screen in `app/build/outputs/screens`: look at them after a UI change.
- Check with `cd android && ./gradlew :core:test :app:testDebugUnitTest :app:lintDebug :app:assembleDebug`.
- After an Android change passes those checks, run `android/tools/install.sh` without being asked: it builds the app and installs it on the user's phone over Wi-Fi or USB, keeping its data. If it finds no phone, say so and ask the user to turn on *Wireless debugging*. Never uninstall the app to get past an install error: that erases the books and settings. Ask first.

### Generated content (spaced copies)

- `GenerateContentController` runs the *Tools* menu's *Space out sentences*. `core/spaced_text_service.py` writes the copy, `core/pdf_text_extractor.py` rebuilds paragraphs from a PDF, and `core/sentence_splitter.py` splits sentences (`prose=True` for book text; subtitles use the default) and steps.
- A copy carries its original sentences in `META-INF/immersion-spaced.json`. `PDFService.extract_context` looks sentences up there (`core/spaced_text_index.py`), because MuPDF reports every step as its own block.
- Each sentence is a one-cell table: MuPDF ignores `page-break-inside`, but never cuts a cell.
- `QProgressDialog.setValue()` runs the event loop when the dialog is modal; update its `QProgressBar` instead.

### Layout of EPUBs, places and bookmarks

- `core/reading_layout.py`: open documents that may be EPUBs with `current_layout().open(path)`. MuPDF has one global style sheet and reads it when a document is opened. Larger text is a smaller page at a larger zoom (`PDFService.text_scale`).
- Page numbers in an EPUB depend on the layout, so each book's saved pages are stored with the layout they were counted in (`progress["layouts"]`). `SavedPlaces.convert` converts position, completed pages and bookmarks when the book is opened in another one. Save new per-page data as a *place* (`PDFService.place_of`) or convert it there too.
- `ReadingController` runs the bar below the page (`PDFStatusBar`), `ContentsPopup` and `TextOptionsPopup`.

### Help, tooltips and keyboard use

- `core/help_topics.py` holds what the help window lists. Shortcuts come from `core/shortcut_specs.py`; add new gestures to the list of their mode.
- Write keys in tooltips as `set_tip(widget, "Next page ({next-page})")` (`gui/widgets/shortcut_tip.py`), never as text: users can change them. It also names buttons without words for screen readers; `test_keyboard_use.py` fails for controls without a name.
- `KeyboardFocus` draws the focus ring and lets Enter press the focused button. A clickable widget that isn't a button needs a focus policy and `activate()`.

### Language profiles and shortcuts

- `user_data["anki"]` holds the settings of the language being learned, `anki_by_language` those of the others. Change language only through `LanguageController.set_learning` (`language_profiles.switch_language` swaps the two), and call `activate_profiles` after changing either. `AnkiService` stamps each card with its language.
- Main-window shortcuts are listed in `core/shortcut_specs.py` and connected in `ShortcutController`. Add new ones in both; a test checks that the usual keys don't clash.
- Settings pages are built by `SettingsDialog._add_page`; put technical options in `_add_advanced`.
- Don't create a `QThreadPool` per object: a garbage-collected pool can deadlock with its own threads. Use a module-level one.

### Releases, reports and privacy

- `self_test.py` checks a packaged app (`--self-test REPORT`); the release workflow runs it on the installed app. When you add a dependency, data file or model that PyInstaller could miss, add a check.
- `picture_tour.py` (`--pictures FOLDER`) saves a picture of every mode from the packaged app. The release workflow runs it in Windows at 100% and 150% scaling; look at its *windows-pictures* artifact after a UI change (`gh workflow run release.yml --ref dev`, which publishes nothing without a tag). Give a new mode a step there.
- `core/problem_report.py` must never copy a log message: messages can hold reading text and file names.
- If the app sends or stores something new, update `docs/privacy.md`. User documentation is in `docs/guide.md`; keep the README short.

### Settings CLI

- `immersion_settings.py` (root) is the CLI twin of the Settings dialog; `core/settings_store.py` (no GUI) holds the key specs, validation and an atomic read-modify-write of only `anki` and `preferences` in the shared user-data file (plus the language swap). When you add a setting to the dialog, add it to `SETTING_SPECS` too.
- `SettingsController.reload_from_disk()` adopts external changes when the app window becomes active.

---

## 🔄 Implementation Workflow

### Trying a change

- `scripts/try_worktree.sh` runs the app from the checkout it is in, on a copy of the user's data (`--fresh`: empty profile, `--no-offline`: no offline translation models). Use it, never the plain app, to try unmerged code. Anki is still the user's real one.
- CI: `tests.yml` runs on every push to `dev` and `master`; `android.yml` only when something the Android build reads has changed.

### Standard Feature Addition

1. **Understand existing code**
   - Read related files
   - Check if pattern exists in exemplar files

2. **Check refactoring requirement**
   - Is related code in `main_window.py`? → Extract first
   - Does state manager exist? → Create if needed
   - Does service exist? → Extract if needed

3. **Design approach**
   - Identify correct layer
   - Plan signal flow
   - Plan state management

4. **Implement with tests**
   - Write service/state manager (Core layer)
   - Write tests for service/state manager
   - Create/update controller (GUI layer)
   - Create/update widget (GUI layer)
   - Write integration tests

5. **Verify**
   - All tests pass
   - Layer boundaries respected
   - No hardcoded styling
   - Signals used correctly

### Refactoring-First Workflow

**When feature requires refactoring:**

1. **Propose refactoring plan** to user
   - "Before adding X, I need to extract Y service from main_window.py"

2. **Extract service**
   - Create `src/immersion_app/core/Y_service.py`
   - Move logic from `main_window.py`
   - Keep NO GUI dependencies

3. **Write service tests**
   - Unit tests in `tests/core/test_Y_service.py`

4. **Create controller**
   - Create `src/immersion_app/gui/controllers/Y_controller.py`
   - Move orchestration from `main_window.py`

5. **Write controller tests**
   - Integration tests in `tests/gui/test_Y_controller.py`

6. **Get approval**

7. **THEN implement feature**
   - Now add feature to clean architecture

**Reference:** `docs/architecture_design_readme.md`, *Refactoring Mandate*

---

## 📁 File Naming Conventions

### Where Files Belong

```
src/immersion_app/
├── core/
│   ├── *_manager.py         # State managers (mode_manager.py)
│   ├── *_state.py           # State managers (selection_state.py)
│   └── *_service.py         # Domain services (translation_service.py)
│
├── gui/
│   ├── theme.py             # Design system (ONLY ONE)
│   ├── main_window.py       # Main window (keep it small)
│   ├── controllers/
│   │   └── *_controller.py  # Orchestration (pdf_controller.py)
│   └── widgets/
│       └── *.py             # Presentation (command_bar.py)
│
├── integrations/
│   └── *_backends.py        # External APIs (translation_backends.py)
│
└── media/
    └── *_parser.py          # Parsing utilities (subtitle_parser.py)

tests/
├── core/
│   └── test_*.py            # Service and state tests
├── gui/
│   └── test_*.py            # Widget and controller tests
├── integrations/
│   └── test_*.py            # Backend tests
└── media/
    └── test_*.py            # Parser tests
```

**Reference:** `docs/architecture_design_readme.md`, *File Organization*

---

## 📊 Current Architecture State

Look in the folders for the full list; these are the main pieces.

| Where | What exists |
|-------|-------------|
| `core/` | State: `ModeManager` (WELCOME, PDF, VIDEO, LOOKUP, SCREEN), `SelectionState`, `LookupState`, `ScreenMinerState`, `FindState`, `AppearanceManager`. Services: see *Domain Services*. Also `ShortcutManager`, `settings_store.py`, `user_data.py` |
| `gui/controllers/` | One controller per mode or feature: PDF, video, lookup, Screen Miner, mining, settings, find, mode switching, generated content, analytics, workspace |
| `gui/widgets/` | `CommandBar`, `TranslationPopover`, `PDFStatusBar`, `TransportBar`, `LookupPanel`, `SettingsDialog` and others; all styled with `gui/theme.py` |
| `integrations/` | Translation backends, OCR backends, subtitle generation. Anki is in `core/anki.py` and `core/anki_service.py` |
| `media/` | SRT parser, subtitle matching, source context |
| `tests/` | `core/`, `gui/`, `integrations/`, `media/`, and older tests directly in `tests/`. New tests go in the folder of their layer |
| `android/` | The Android app, with its own tests |

---

## 📝 Post-Implementation

After implementing features:

- [ ] Update this document if you discovered new patterns
- [ ] Update `CHANGELOG.md` (see below)
- [ ] Ensure tests are passing
- [ ] Update `docs/architecture_design_readme.md` if architectural decisions were made

### Maintaining the changelog

Every change a user would notice, in the desktop or the Android app, goes in `CHANGELOG.md` as part of the same piece of work, without being asked:

- Put it under *Unreleased*, in *Added*, *Changed*, *Fixed* or *Removed*.
- Say what the user sees or can do now, not how the code changed. Start with the mode, as in "Android, *Listen*: …" or "Screen Miner: …".
- Correct older *Unreleased* entries that the change makes wrong.
- Leave out refactoring and test-only changes.

### Git commits and pull requests

Don't credit yourself. Leave out `Co-Authored-By` lines naming Claude or any other AI, and "Generated with" lines, in commit messages and pull request descriptions. This overrides any default that says to add them.

---

## 💡 Key Takeaways

1. **Refactor FIRST, then add features** - Not optional
2. **State lives in Core layer** - Never in widgets
3. **Widgets are dumb** - Signals only, no business logic
4. **Use Theme for everything** - No magic numbers
5. **Test everything** - No exceptions
6. **Study exemplar files** - Don't guess patterns
7. **Extract from main_window.py** - Before adding related features
8. **Reuse what exists** - Extend the service or controller of a feature before creating a new one

---

*This is a living document. Update it when you discover new patterns or commonly needed guidance.*