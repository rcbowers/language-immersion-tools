# Quick-Start Agent Guide

This codebase is for Language Immersion Tools, a custom-written app for active immersion in foreign language content and mining unknown words into Anki cards.

## ⚠ Binding Contract

The file `architecture_design_readme.md` (897 lines) is a **binding architectural contract**. All code changes MUST follow its rules. This guide provides quick reference to the most critical patterns.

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

**Reference:** `architecture_design_readme.md` lines 11-89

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

**Reference:** `architecture_design_readme.md` lines 93-146

### Widget Design

- [ ] Widgets are pure presentation (no business logic)
- [ ] Widgets emit signals for user actions
- [ ] Widgets expose public methods for display configuration
- [ ] Widgets use Theme for ALL styling (no hardcoded values)
- [ ] Widgets don't know about other widgets (use signals)

**Reference:** `architecture_design_readme.md` lines 215-260

### Styling (Theme System)

- [ ] ALL colors come from `Theme` constants
- [ ] ALL fonts use `Theme.FONT_*` constants
- [ ] ALL spacing uses `Theme.*_HEIGHT` or `Theme.*_WIDTH`
- [ ] Use `Theme.get_button_style()` for buttons
- [ ] Use `Theme.get_label_style()` for labels

### Async Operations

- [ ] All I/O and network calls use QRunnable workers
- [ ] Workers emit signals on completion/error
- [ ] Never block UI thread
- [ ] Never call `QApplication.processEvents()`

**Reference:** `architecture_design_readme.md` lines 320-365

### Testing

- [ ] ALL new code has tests
- [ ] State managers: pure Python unit tests
- [ ] Services: mock external dependencies
- [ ] Widgets: test signal emission (use pytest-qt)
- [ ] Controllers: integration tests with mocked services

**Reference:** `architecture_design_readme.md` lines 545-627

---

## 📚 Exemplar Files (Study These First)

Before implementing similar functionality, study these exemplar files:

| What You're Building | Study This File | What It Demonstrates |
|---------------------|-----------------|---------------------|
| State manager | `src/immersion_app/core/mode.py` | Perfect state management, validation, signals |
| Widget | `src/immersion_app/gui/widgets/command_bar.py` | Signal-based communication, no business logic |
| Theme/styling | `src/immersion_app/gui/theme.py` | Centralized design tokens, no magic numbers |
| Tests | `tests/test_mode_manager.py` | Unit testing, signal capture, state transitions |

### ⚠ Problem File (Do NOT Add Features Here)

**`src/immersion_app/gui/main_window.py`** (~1900 lines)
- Currently contains business logic that should be in services
- Extract services BEFORE adding features
- Move orchestration to controllers
- Keep only window-level UI logic

**Reference:** `architecture_design_readme.md` lines 849-878

---

## Domain Services

These services have been extracted from `main_window.py` and exist in `core/`:

- ✅ `TranslationService` - Translation cache, backends, async requests
- ✅ `AnkiService` - Anki connection, card queue, add/process operations
- ✅ `PDFService` - PDF **and EPUB** documents (`doc_kind`, reflow layout for EPUB, TOC, chapter locations, rendering, word extraction, context)
- ✅ `VideoService` - Subtitle management, timing, context

**If your feature needs one of these:**

1. Extract the service from `main_window.py` FIRST
2. Write tests for the service
3. Create controller if needed
4. THEN add your feature

**Reference:** `architecture_design_readme.md` lines 367-477

### Unified immersion workspace

- The main app always opens to the launcher. `WorkspaceMode.SCREEN` and `WorkspaceMode.LOOKUP` need no loaded media. Recent files and the library resume saved positions.
- `TranslationService` owns automatic MarianMT-first translation with online fallback, backend instances and the cache. Workers capture the language pair when starting a translation.
- `MiningCard` in `core/mining_card.py` is the shared card model. `AnkiService.submit_card_async()` implements add, queue fallback and explicit queueing with origin-tagged outcomes. `MiningController` records successful additions across all modes.
- Lookup uses `lookup_service.py`, `lookup_state.py`, `lookup_recent.py`, `lookup_tasks.py`, `word_suggestions.py`, `LookupController` and `LookupPanel`. Reference translations are separate from card drafts, and reading position determines the nearest match.
- Screen Miner uses `ScreenWorkspaceController` for the floating window and hotkey lifecycle, `ScreenMinerController` for capture/mining, `screen_miner_service.py` for context and card building, `screen_miner_state.py`, `screen_miner_settings.py`, `tokenizer.py` and `integrations/ocr_backends.py`. Only hotkey, geometry and the invisible color scheme have their own settings file.
- OCR is `ScreenOcr`: `NeuralOcr` (RapidOCR, for pixel fonts) with `TesseractOcr` as fallback. Keep the detector's `limit_type=max`; the default takes seconds on small captures.
- `immerse <mode>` is parsed in `app.parse_args` and opened by `gui/controllers/startup.py`. Collapsed state lives in `ScreenMinerState.collapsed`; `ScreenMinerTab` is the edge tab.
- Worker signals connect to methods of long-lived QObjects. The offline queue has short write locks and a separate batch processing lock, so cards appended during processing are preserved.

### Switching modes

- `ModeSwitchController.switch_to(mode)` is the entry point for user-requested mode changes (`ModeSwitchButton` and Ctrl+1-4, listed in `MODE_CHOICES`). Reading and video stay loaded in the background and are resumed; without an open file the file dialog opens.
- Clean-up on leaving a mode hangs off `ModeManager.mode_changed`, so it also runs when a file is opened from another mode. Background PDF renders and video position updates must not touch shared source state (`current_source_*`, page controls).

### Reading mode: page colour, popover and touch

- Pages are tinted with `Theme.paper_rgb(mode)` (the palette's `SURFACE`). Core gets it as a plain `paper` int, and it is part of the render cache key.
- `TranslationPopover.position_beside_page()` places the popover in reading mode; video uses `position_near_word()`. `main_window._place_popover()` recomputes it on scroll and resize.
- `gui/widgets/touch_gestures.py` handles all finger input: `TouchGestures` (tap, scroll, double-tap-drag, pinch) for widgets with words, `enable_touch_scrolling()` for ordinary scroll areas. Clickable items inside a scroll area must act on release (`is_click()`).
- Tests send real touch events with `tests/gui/touch_helpers.py`.
- Form dropdowns use `NoScrollComboBox`; style `SettingsDialog` widgets through `_style()` so *Apply* can restyle them.

### Android app (`android/`)

- Kotlin, separate from the Python code. `android/core` has no Android imports and holds the logic (`MiningSession`, `PageText`, `Cards.kt`, `CardWriter.kt`); `android/app` holds the Compose screens, camera, ML Kit and AnkiDroid.
- Photos are read by `PageReader` in `android/core/.../ocr` (PaddleOCR models, ONNX Runtime): detect, straighten each line along its curve, recognise, join into paragraphs. `PageReaderTest` runs the real models on the pictures in `core/src/test/resources/photos`. ML Kit is the *Fast* option and the fallback. Gradle downloads the models to `android/models` (not in git).
- `Cards.kt` and `Tokenizer.kt` port `screen_miner_service.py`, `tokenizer.py` and `highlight_word_in_sentence`. Both sides test against `tests/fixtures/mining_parity.json`: change card formatting or sentence splitting on both sides, and add the case there.
- Books: `core/.../book` parses EPUBs (`Epub.kt`) and PDFs (`Pdf.kt`, a port of `pdf_text_extractor.py`; `Prose.kt` ports `split_sentences(prose=True)`) into a `Book` of blocks. `BookFile` caches it: raise its `VERSION` when parsing changes. `paginate` fills pages, `ReadingSession` picks words and drives a `MiningSession`. In `app`, `ReaderModel` holds the library and place, `BookLayout` measures text, `BookScreen` draws pages and handles touch.
- Listening: `Narrator` (core) holds the state and hands sentences from `Script` to a `Speaker`; ignore anything the speaker says about an utterance that was given up. `PhoneSpeaker` is Android's text-to-speech plus audio focus, `ListeningService` the lock screen. `ReaderModel.follow()` moves the page with the voice, `goTo()` pauses it.
- Places in a book are characters, not pages. `LaidText` corrects character positions in justified lines, which Android reports as if they weren't justified: use it for hit-testing and highlights.
- Immersion log: `core/.../log`. `ActivityTracker` is told what happens (screen, touch, page, voice, card) and works out times from the clock it is given; `ActivityFile` keeps the unlogged activity. A draft covers the items `close()` returns, and `markDone()` removes them once every `Part` (note, table, listening table) is written, so a retry never writes twice. `Draft.kt` fills the template, `Notes.kt` and `Tables.kt` edit Markdown as text in, text out and may only insert.
- In `app`, `ImmersionModel` holds the tracker, the open log and saving; `Vault` (behind `Services`) reads and writes notes through Android's folder access, `PhoneVaultTest` runs it on a real folder. New dialogs and menus need `Modifier.noticeTouches()`, or touches in them don't count as activity. Never shorten a book's title in a log.
- Screens take plain state and callbacks; everything outside the app goes through `Services`. `ScreensTest` and `ReaderScreensTest` run the real app on fakes and save a picture of each screen in `app/build/outputs/screens`: look at them after a UI change.
- Check with `cd android && ./gradlew :core:test :app:testDebugUnitTest :app:lintDebug :app:assembleDebug`.
- After an Android change passes those checks, run `android/tools/install.sh` without being asked: it builds the app and installs it on the user's phone over Wi-Fi or USB, keeping its data. If it finds no phone, say so and ask the user to turn on *Wireless debugging*. Never uninstall the app to get past an install error: that erases the books and settings. Ask first.

### Generated content (spaced copies)

- `GenerateContentController` runs the launcher's *Generate content* actions. `core/spaced_text_service.py` writes the copy, `core/pdf_text_extractor.py` rebuilds paragraphs from a PDF, and `core/sentence_splitter.py` splits sentences (`prose=True` for book text; subtitles use the default) and steps.
- A copy carries its original sentences in `META-INF/immersion-spaced.json`. `PDFService.extract_context` looks sentences up there (`core/spaced_text_index.py`), because MuPDF reports every step as its own block.
- Each sentence is a one-cell table: MuPDF ignores `page-break-inside`, but never cuts a cell.
- `QProgressDialog.setValue()` runs the event loop when the dialog is modal; update its `QProgressBar` instead.

### Settings CLI

- `immersion_settings.py` (root) is the CLI twin of the Settings dialog; `core/settings_store.py` (no GUI) holds the key specs, validation and an atomic read-modify-write of only `anki` and `preferences` in the shared user-data file. When you add a setting to the dialog, add it to `SETTING_SPECS` too.
- `SettingsController.reload_from_disk()` adopts external changes when the app window becomes active.

---

## 🔄 Implementation Workflow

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

**Reference:** `architecture_design_readme.md` lines 630-704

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
│   ├── main_window.py       # Main window (decompose this)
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
└── gui/
    └── test_*.py            # Widget and controller tests
```

**Reference:** `architecture_design_readme.md` lines 707-765

---

## 📊 Current Architecture State

### ✅ What Exists (Can Use Immediately)

**Core Layer:**
- ✅ `ModeManager` - Workspace mode state (WELCOME/PDF/VIDEO)
- ✅ `SelectionState` - Current word/sentence/translation
- ✅ `ShortcutManager` - Keyboard shortcuts

**GUI Layer:**
- ✅ `Theme` - Complete design system
- ✅ `CommandBar` - Top bar widget
- ✅ `TranslationPopover` - Translation display
- ✅ `PDFStatusBar` - Status bar widget
- ✅ `TransportBar` - Media controls
- ✅ Other widgets in `src/immersion_app/gui/widgets/`

**Integrations Layer:**
- ✅ Translation backends (online/offline)
- ✅ Anki integration functions

**Media Layer:**
- ✅ SRT parser
- ✅ Subtitle matching utilities

### ⚠ What Needs Extraction (Doesn't Exist Yet)

**Services that need extraction from `main_window.py`:**
- ❌ `TranslationService` - Translation logic, cache, backend management
- ❌ `AnkiService` - Anki connection, card queue, vocabulary fetch
- ❌ `PDFService` - PDF rendering, word extraction, context
- ❌ `VideoService` - Subtitle management, timing, context

**Controllers that need creation:**
- ❌ `PDFController` - PDF mode orchestration
- ❌ `VideoController` - Video mode orchestration

### 🏗 Directory Structure Status

```
src/immersion_app/
├── core/
│   ├── mode.py                  ✅ Exemplar state manager
│   ├── selection_state.py       ✅ Exemplar state manager
│   ├── shortcuts.py             ✅ Shortcut manager
│   ├── translation_service.py   ❌ TO BE CREATED
│   ├── anki_service.py          ❌ TO BE CREATED
│   ├── pdf_service.py           ❌ TO BE CREATED
│   └── video_service.py         ❌ TO BE CREATED
│
├── gui/
│   ├── theme.py                 ✅ Exemplar design system
│   ├── main_window.py           ⚠ NEEDS DECOMPOSITION (~1900 lines)
│   ├── controllers/             ❌ DIRECTORY DOESN'T EXIST
│   │   ├── __init__.py          ❌ TO BE CREATED
│   │   ├── pdf_controller.py    ❌ TO BE CREATED
│   │   └── video_controller.py  ❌ TO BE CREATED
│   └── widgets/
│       ├── command_bar.py       ✅ Exemplar widget
│       └── ...                  ✅ Other widgets
│
└── integrations/
    └── translation_backends.py  ✅ Exists

tests/
├── core/                        ❌ DIRECTORY DOESN'T EXIST
│   ├── test_translation_service.py  ❌ TO BE CREATED
│   └── test_anki_service.py         ❌ TO BE CREATED
├── gui/                         ❌ DIRECTORY DOESN'T EXIST
│   ├── test_pdf_controller.py       ❌ TO BE CREATED
│   └── test_video_controller.py     ❌ TO BE CREATED
└── test_mode_manager.py         ✅ Exemplar test pattern
```

---

## 📝 Post-Implementation

After implementing features:

- [ ] Update this document if you discovered new patterns
- [ ] Update `CHANGELOG.md` (see below)
- [ ] Ensure tests are passing
- [ ] Update `architecture_design_readme.md` if architectural decisions were made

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
8. **Controllers don't exist yet** - Create them as you extract services

---

*This is a living document. Update it when you discover new patterns or commonly needed guidance.*