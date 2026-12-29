# Changelog

All notable changes to Language Immersion Tools. Versions follow [semantic versioning](https://semver.org/).

## [Unreleased]

### Added
- Desktop, *Tools → Log immersion*: drafts a log of the time, books, videos, pages, words added and words translated since the last log. Edit it, and it is added to a note in your Obsidian vault or another folder with Markdown notes, and as rows in one of its tables if you like. Switch it on in *Settings → Immersion log*, where each language has its own note, text format and table columns.
- Screen Miner: study time is counted. Each capture or lookup counts as up to 10 minutes, which you can change in *Settings → Screen Miner*. Enter there what you're playing or watching to see its time by name in *Activity*.
- *Tools → Words in a book or show* tells you how many of the different words of a book, a video or a whole folder of subtitles you know. A chart shows how common its words are in the language; click a bar to list them, mark words as known, learning or ignored, and export any list. Also on right-click in the library.
- You decide what counts as known: words you made cards for, every word in your cards' sentences, the most common 500 to 5,000 words of the language (or your own number), words you mark by hand, and lists from a file. Counting runs in the background, and goes on where it stopped.
- Reading and Video: choose which words are highlighted in *Settings → Reading*: words you made a card for, all words on your cards with their sentences, words you marked, new words, or nothing. Leave out the most common words of the language if you like (`highlight` and `highlight-skip-common` in `immersion_settings.py`).
- Reading and Video: mark a word with *Known* beside its translation, or with K (known), L (learning) and I (ignore). Ctrl+Z takes it back.
- Start page: books and videos whose words were counted show how many of them you know.
- Android: see how many of a book's different words you know, and how common they are in the language. Counts words on your AnkiDroid cards, the most common words, and words you mark yourself; *I know it* beside a translation marks one while reading.
- Move the words you marked between the desktop app and the phone: *Save my marks…* and *Add words from a file…* on the desktop, *Save as a file* and *Add from a file* on the phone.
- Android: learn French, Italian, English and Chinese as well as Spanish and Japanese, in photos, books and *Listen*. Choose the language to translate into in *Settings*.
- Android: a short setup on the first start, for the language, AnkiDroid and the deck.
- Android: cards are kept while AnkiDroid can't be used, and are sent once it can. The start page shows how many are waiting.
- Android: open text, photos, PDFs and EPUBs from other apps with *Share* or *Open with*.
- Screen Miner works on Windows: capture text with a key from any window, and the installer includes the text recognition. On Wayland and macOS, where capturing can't work, the start page and Screen Miner say so and offer pasting and typing.
- *Tools → Report a problem* prepares a report for GitHub. You see all of it first, and it leaves out what you were reading.
- The installed app says when a new version is out, with a link in the *Tools* menu. Turn this off in *Settings → General*.
- A [privacy page](docs/privacy.md) lists everything the app sends and keeps.
- *?* at the top right (or F1) lists the shortcuts and gestures of the current mode, with a search box.
- The desktop app works without a mouse: Alt+← and Alt+→ select words in Reading and Video (add Shift for a phrase; Alt+↑ and Alt+↓ change line in Reading), Tab shows a ring around the current button, and Enter presses it.
- Reading: *Aa* below an EPUB changes the text size, font, line spacing and page width. Your place, bookmarks and completed pages stay at the same words.
- Reading: *Contents* (Ctrl+B) lists the chapters and your bookmarks; ☆ (Ctrl+D) bookmarks the page.
- Reading: PDFs with a password can be opened, and the app explains when a book has copy protection or a file is damaged.
- Each language you learn has its own Anki deck, note type, fields and tags. Switch language at the top of the window; cards waiting for Anki still go to the deck of their own language.
- Settings, *Shortcuts*: change the keyboard shortcuts of the main window. The page warns when two actions share the same keys.
- New users get a short setup: languages, translation and Anki (which can be skipped), then a story to make a first card from. There is a public-domain story for every language.
- Start page: *Continue* reopens your last file where you left it, and the four modes have an icon and one line that says what they are for.
- Drop a book, a video or a subtitle file on the window to open it.
- *Settings → Translation*: download an offline language pack (about 80 MB) with one click; no PyTorch needed, and it works in the Windows installer. Packs exist from every language into English and for most pairs between Spanish, French, Italian and English.
- *Settings → Translation*: choose *Automatic*, *Offline only* or *Online only* (`translation` in `immersion_settings.py`).
- *Settings → Translation*: with your own DeepL key, DeepL is used instead of Google Translate, only for what you click.
- The first time Google Translate is used, the app says that your text is sent to Google and offers the offline pack. No page is translated ahead before that.
- Reading and Video: Japanese and Chinese (Simplified and Traditional) are split into words, so you can click a word instead of a whole line. Phrases, highlights and words that run over a line end work too, and cards get the full sentence. The word splitters now come with the app.
- Video: clicking a word pauses the video, and closing the translation continues it. Turn this off with *Settings → Pause the video while a translation is open*.
- Video: subtitles in `.vtt`, `.ass` and `.ssa` files, also as Lookup sources.
- Video: Shift+Left and Shift+Right (or ⏮ and ⏭) jump to the previous and next subtitle, and R replays the current one.
- Video: playback speed and volume are remembered.
- *Generate subtitles* shows how far it is and how long it will still take, can be cancelled, and lets you go on watching meanwhile. It can detect the spoken language.
- Settings and history are backed up by themselves: the last few versions, and one for each of the last 14 days. If the file is ever damaged, the newest good copy is restored and the app says so, instead of starting empty.
- *Settings → Export backup* saves settings, history, places and waiting cards to one file, and *Restore backup* brings them back on this or another computer.
- Starting the app while it is open brings the open window forward, and `immerse read` and the like switch it to that mode. Two copies could overwrite each other's data.
- *Generate subtitles* asks before replacing a subtitle file, and can keep both.
- The start page and the Anki badge say exactly what is missing (Anki closed, AnkiConnect add-on missing, deck missing, or a wrong note type), with one button that fixes it. *Create deck* makes the deck without opening Settings.
- Opening Anki is noticed within about 10 seconds, and cards that were waiting for it are sent by themselves. Turn this off with *Settings → Send waiting cards when Anki opens*, or `auto-send` in `immersion_settings.py`. Cards queued on purpose (Ctrl+Shift+Enter) still wait for you.
- *Undo* on the message after adding a card, in Reading, Video and Lookup, removes the card from Anki or from the queue.
- The queue window shows why each card wasn't sent, and lets you edit, delete and send single cards. The number of waiting cards is shown on the buttons that open it.
- Reading and Video: *Edit* beside a translation (or Ctrl+E) lets you change the translation and the sentence before the card is added. A playing video pauses while you edit.
- Messages such as "Loaded subtitles" or "Could not render page" now appear at the bottom of the window in every mode. They were written to a place nobody could see.
- **Android app** (`android/`) with a home page for its two modes, *Photo* and *Read*. Translates with Google Translate, or on the phone when that can't be reached, and shows how common a tapped word is.
- Android, *Read*: PDFs and EPUBs with their text fitted to the screen, one page at a time. Tap a word to translate it, drag the carets at its ends to take in more words, or translate the whole sentence; edit the translation and add it to AnkiDroid from a panel over the bottom of the page, which scrolls while the panel is open; swipe the panel down to close it. Search the text, or go to a page by its number. Keeps your place in every book, with a contents list, text size, font, line spacing and page colour.
- Android, *Listen*: reads a book aloud with the phone's own offline voices. Press the play button in the corner of the page, or tap a word and *Start audio here* to begin with its sentence. The word being said is highlighted and pages turn along. Pause to translate and mine words or the sentence you just heard, then keep playing, start elsewhere, or go back to where you were. With speed, voice, a sleep timer, and lock-screen controls while the screen is off.
- Android, *Read*: the screen stays on while a book is open.
- Android, *Log immersion*: one button, in a book's top bar and on the home page, drafts a log of the time, pages, words added and words translated since the last log. Edit it, and it is saved to a note in your Obsidian vault, and as rows in one of its tables if you like. Time stops while the phone lies idle; listening with the screen off can count separately, as reading, or not at all. The note, the place in it, the text and the table columns are settings for each language.
- Android, *Photo*: photograph Spanish or Japanese text, tap a sentence (or drag across words) to translate it, tap a word to focus the card on it and add it to AnkiDroid. The sentence opens in place of the photo, with a way back to it, and its text and translations can be corrected. Text is read with the PaddleOCR models, which cope with curved, tilted, sideways and blurred pages and vertical Japanese; words and sentences broken across lines are joined. Follows the phone's dark mode. Cards look like Screen Miner's, so AnkiWeb sync brings them together. See [`android/README.md`](android/README.md).
- **Generate content** section on the launcher, with **(Text) Space out sentences**: makes an EPUB copy of a PDF or EPUB with a wide gap after every sentence, and long sentences broken onto indented lines at natural pauses. Pictures and the contents list are kept, the original is untouched, and the copy opens in the reader. A card made from any line of a sentence gets the whole sentence.
- `immerse` in a terminal, with an optional mode: `immerse screen`, `immerse read [file]`, `immerse video [file]`, `immerse lookup`; `immerse help` lists them. Read and video resume your latest file unless you name one.
- Linux: `scripts/install_menu_entry.sh` adds the app to the applications menu, so it starts without a terminal. Right-click the entry for Reading, Video, Screen Miner or Lookup.
- Screen Miner: hide the window to a slim tab on the screen edge (⇥ button or H). Click the tab to bring it back; drag it to move it. A lasso or global paste also brings it back.
- Screen Miner: neural OCR (RapidOCR) that reads pixel game fonts such as Pokémon's. Install with `requirements-screen.txt`; Tesseract remains the fallback.
- Screen Miner: *Type* button (or T) to type any text and translate it.
- Screen Miner: Ctrl+Alt+V pastes the clipboard text into the window from any application, while Screen Miner is open (Linux/X11).
- Switch modes without going through the launcher: a **Mode** menu in the top bar and in the Screen Miner window, or Ctrl+1 (Reading), Ctrl+2 (Video), Ctrl+3 (Screen Miner) and Ctrl+4 (Lookup). The open document and video stay loaded, so switching back resumes where you were; a playing video is paused. If nothing is open yet, Reading and Video ask for a file. In Screen Miner the menu replaces the *Back* button (choose *Launcher*, or Ctrl+Q).
- Touch screens: drag to scroll with momentum, tap a word to translate it, double-tap and drag to highlight a phrase (translated when you let go), and pinch to zoom. Subtitles support the tap and the double-tap-drag; lists and dialogs scroll with a finger. The zoom and fit-width buttons are bigger.
- Settings: an *Apply* button saves without closing the window.
- Tooltips, with keyboard shortcuts, on the main buttons.
- Screen Miner: an **Invisible** window color scheme (*Settings → Window colors*). The window is transparent and frameless and shows only the original and translated lines, in outlined white text, or "Waiting for text to translate" before there is a line. Mouse over it to get the controls back; drag it to move it.
- Unified launcher with four immersion choices: local video, external video (Screen Miner), PDF/EPUB reading, and external text (Lookup Mode).
- Lookup Mode includes nearest-match selection, spelling suggestions, background word and reference translation, sentence browsing and page translation.
- Find in document (PDF/EPUB): Ctrl+F opens a find bar that searches the whole document and highlights matches. Enter / Shift+Enter (or *Next* / *Prev*) step through them across pages; Esc closes it.
- Clicking the blank space beside the page dismisses the translation popover, like clicking a blank spot on the page.
- Offline translation: a selection of 3 words or fewer lists up to 3 alternative translations in the popover; click one to use it on the card.
- **Screen Miner** (launcher, Linux/X11): a small always-on-top window for watching TV. Press Ctrl+Shift+Space (or *Lasso*) and drag over a subtitle; the frozen screen is read with Tesseract, the line is shown and then translated. Click a word (Shift+click for a phrase) to see its translation above it, and Ctrl+Enter makes a card with the word highlighted, or a whole-line card when nothing is selected. Text can also be pasted (Ctrl+V), and Delete or Esc clears the window. The window has a lavender border while focused. Longer text is translated sentence by sentence. Japanese is split into words with MeCab. Needs `requirements-screen.txt` and the `tesseract-ocr` packages.
- **Lookup Mode** (button on the welcome screen): immerse on paper and use the app only to translate and make cards. Pick a source (PDF, EPUB, SRT or a URL) with *Browse…*, a typed path or the recent list, type a word and press Enter. The word is translated, the sentence is found in the source automatically (cycle occurrences with *Prev/Next* or Alt+Left/Right, adjust the context window with the buttons or Alt+`,` `.` and Alt+Shift+`<` `>`), and Ctrl+Enter adds the card, clears the fields and refocuses the word box. The translation can be edited before adding. A word that is not found in the source still translates and makes a card with just the word. Words already in your deck show a non-blocking warning, and Anki rejections show a toast instead of a dialog. Cards get a `source:<name>` tag, and the offline queue keeps the real source type and location.
- `immersion_settings.py`: command-line Settings (`show`, `set deck="..." note-type=...`, `check`, `keys`, or an interactive walk-through that lists your decks and note types from Anki). It edits the same file as the Settings dialog without touching analytics or progress, and the app adopts the changes when you switch back to its window.
- Lookup Mode: a word typed without accents is translated and duplicate-checked using the source's spelling (`cancion` -> `canción`); duplicate checks now ignore accents.

### Changed
- Screen Miner: pasted text goes on one line, so subtitles that were broken in the middle of a sentence are translated as whole sentences.
- Screen Miner: with the offline translator, a selected word gets the meaning its sentence uses: *banco* is "bench" in a park and "bank" at work.
- Study time is the time you really spent. Opening a file briefly used to count as 2 minutes; now up to 5 seconds count as nothing, and anything longer as it was. Time in other windows is no longer included.
- Android: the app is now called *Immersion Tools Beta*. It installs over the old one and keeps your books and settings.
- Android: translations are into your phone's language if the app knows it, instead of always English.
- Android: *Log immersion* shows only once it is switched on in *Settings*. It stays on if you had already chosen a vault folder.
- Android: the book you were reading opens again at its place after Android has closed the app in the background.
- Reading and Video: all forms of a word on your cards are highlighted, not only the form on the card: a card for *hablar* also highlights *hablaron*.
- Lookup: the page starts as one box. The translation, example sentence and their buttons appear when there is something to show.
- Activity: plainer wording, days below the chart, and no empty boxes before you have studied. Tooltips show the shortcuts you chose, and Screen Miner's *Lasso* button is now called *Capture*.
- Reading and Video: the floating *Shortcuts* panel is gone. *Page complete* is in the bar below the page, the waiting cards and the light/dark switch are under *Tools*, and translating pages ahead is in Settings, *Reading*. The hint below the page is no longer cut off in small windows.
- Settings are sorted into pages: General, Languages, Anki, Translation, Reading, Video, Screen Miner, Shortcuts and Data. Technical options are under *Advanced*, and Screen Miner's options are now in the main window's Settings too.
- *Space out sentences* and *Cards waiting for Anki* are in a new *Tools* menu at the top. Waiting cards also appear on the start page while there are any.
- The start page is called that everywhere (it was also called *Launcher*), and its choices have the same names as in the *Mode* menu.
- Reading: furigana in Japanese EPUBs is shown small behind its word instead of full size in the text.
- Reading and Video: a card marks only the word you clicked, not every place it occurs in the sentence (in Reading, for Japanese and Chinese).
- Esc also leaves fullscreen.
- *Generate subtitles* is greyed out and says what is missing when Whisper or FFmpeg isn't installed.
- A card is kept in the queue when its deck or note type is missing in Anki, instead of being refused.
- The message after adding a card is short: word, translation and deck.
- Desktop and Android: the app icon now shows a red bookmark on a page.
- `immerse` (the linked script) and `run_immersion.bat` no longer keep a terminal open while the app runs, and closing the terminal leaves the app open. `immerse --terminal` keeps the old behaviour, with the log in the terminal. Otherwise start-up errors go to `launcher.log` in the logs folder.
- Android, *Read*: the title in a book's top bar has its own line.
- Android, *Listen*: a plain play/pause button, in the colour of the page's text, is always in the bottom right corner of the page. It replaces the ▶ in the top bar, and starts with the first sentence that begins on the page or goes on after a pause.
- Android, *Listen*: tapping a word offers *Start audio here*, next to its translation.
- Android, *Listen*: the paused panel has *Translate sentence*, for the sentence you just heard.
- Android, *Listen*: audio starts at the beginning of the chosen sentence instead of at the exact word.
- Reading mode: the page uses a slightly lighter shade of the theme's background instead of plain white or black.
- Reading mode: the translation popover sits beside the page, on the side nearer the word, and follows the word while scrolling.
- The *Settings* button opens the settings window directly. *Load subtitles* and *Generate subtitles* moved to a *Subtitles* button on the video control bar.
- Scrolling over a dropdown in Settings no longer changes it, and the Save/Cancel buttons no longer show icons.
- Recent and library items open when the mouse button is released, so a finger can scroll the lists.
- All immersion modes share automatic offline-first translation with Google Translate fallback, a common card model, Anki submission and queue processing. The app starts on the launcher and resumes media from recent files or the library.
- Online, pages are translated ahead much more carefully: only the page you stay on, a few requests instead of one per word, without words you already know, and with a pause when Google refuses requests. This makes being blocked by Google less likely.
- Settings scrolls on small screens, so *Save* always stays visible.
- `auto_miner.py` now uses the same offline-first translator as the app (it used to try Google Translate first).
- Screen Miner and Lookup Mode replace the standalone screen and terminal miners. Their shared settings, queue and data are retained.

- Offline translation (MarianMT) runs through CTranslate2 when it is installed: about 4x faster per translation on CPU (a word ~0.03 s, a sentence ~0.25 s) and the model loads in about a second instead of 25-30 s, because torch and transformers are no longer imported. Each language pair is converted to int8 once on first use (about a minute, cached in the data folder under `models/ctranslate2`). int8 can word a short phrase slightly differently from the original model. Without `ctranslate2`, or if the conversion fails, the transformers/torch path is used as before.

### Fixed
- The invisible Screen Miner can be resized: drag any edge or corner.
- The window no longer grows past the edge of a small or strongly scaled screen when a book is open or words are being counted. In a narrow window the title is shortened, and the card counts and the translator's name give way.
- *Words in a book or show*, *Activity* and *Help* open no taller than the screen, so their buttons stay in reach.
- Video: messages no longer cover the subtitle.
- Screen Miner: the *Capture* button is no longer cut off on Windows.
- Windows: the title bar is dark in dark themes, dropdowns have no stray line beside their arrow, and the video buttons aren't emoji. Ticked boxes show a tick on every system.
- Subtitle files that aren't UTF-8 (older Western European, Japanese and Chinese encodings) load correctly, and formatting tags such as `<i>` no longer show up as words.
- Video: a long subtitle stays visible after a shorter one that overlaps it has ended.
- *Generate subtitles* no longer closes its own progress window.
- Reading and Video: when a word can't be translated, the translation box stays open, says why in plain words and offers *Retry*. It used to disappear without a message. You can also type the translation yourself with *Edit*.
- Opening Anki late (or the app checking before Anki had finished loading) no longer leaves cards going to the offline queue. Each new card now tries AnkiConnect, and a successful add marks Anki as connected again.
- The invisible Screen Miner no longer leaves a thin lavender line along its bottom edge on scaled displays.
- Screen Miner (Linux): the window no longer stops staying on top after switching the window color scheme.

- Setting the learning and translation languages to the same one now says so, instead of "Failed to load model".
- Offline translation: ALL CAPS and Title Case headings are lowercased first ("Conducción De Calor" gave "Heat Driving"), and MarianMT searches 8 beams instead of 4, which fixes some mistranslations in long sentences.

- Cards were added to Anki but the confirmation was often lost (nearly always when the UI was busy), and the Settings dialog could stay on "Contacting Anki…" or crash.
- Offline translation could not set up a new language pair on current PyTorch ("Cannot use weights_only=True…"). The Spanish, Japanese, French, Italian and Chinese to English models now load from pinned safetensors revisions.
- Offline Japanese to English uses `opus-mt-ja-en` instead of the Bible-trained `opus-mt-jap-en`.


## [0.9.0] - 2026-11-11, first public release

### Added
- **Five new color themes** in *Settings → Appearance*: Sepia, Forest, Nord, Solarized Dark and Midnight (OLED), alongside Light and Dark. Dark themes also invert PDF pages.
- **EPUB reading**: open `.epub` books like PDFs (click/Shift+click/hover translation, mining, zoom, recent files, content browser thumbnails, last-session restore). Mined sentences use the full sentence instead of one text line, and `auto_miner.py` accepts `.epub` sources. EPUBs are laid out on fixed 600x800 pt pages, so page numbers are layout-dependent; completion tracking stays page-index based and assumes this layout stays fixed. Reading position is also stored as chapter + page-in-chapter. The chapter rail and reading width/font-size settings for EPUB are not done yet.
- **Settings dialog** (Settings button or Ctrl+,): Anki deck, note type, sentence/translation fields, tags and AnkiConnect URL, loaded live from Anki, with a *Create deck* button. Also learning/native language, online/offline translation, background pre-translation, appearance and the data folder.
- **Getting started checklist** on the welcome screen: shows whether Anki is reachable and set up correctly (with *Start Anki*), your languages, and how to open your first source.
- Page counter shows the total (`12 / 146`).
- `auto_miner.py --deck` and the `IMMERSION_AUTOMINE_FILE` environment variable. Both CLIs now use the Anki settings chosen in the app.
- **Windows installer** (PyInstaller + Inno Setup, built by `packaging/build.ps1` and by the `release` GitHub Action on `v*` tags). `python -m immersion_app` also works. The version is shown in *Settings*.
- GPL-3.0 license, GitHub issue/PR templates and a CI workflow.

### Changed
- **Renamed from LinguaLoop to Language Immersion Tools.** Your data folder is copied from `%APPDATA%\LinguaLoop` to `%APPDATA%\LanguageImmersionTools` on first start (the old folder is left in place). The `LINGUALOOP_DATA_DIR`, `LINGUALOOP_AUTOMINE_FILE` and `LINGUALOOP_PERF` environment variables still work, but are now `IMMERSION_DATA_DIR`, `IMMERSION_AUTOMINE_FILE` and `IMMERSION_PERF`. New installs default to the `Language Immersion Tools` Anki deck and tag; existing settings are unchanged. The launcher is now `run_immersion.bat`.
- **Your data moved** out of the source folder into a per-user folder (`%APPDATA%\LanguageImmersionTools` on Windows). Existing `data/` contents are copied over automatically on first start. Override with `IMMERSION_DATA_DIR`.
- The Anki deck is no longer hard-coded. New installs default to a `Language Immersion Tools` deck with the `Basic` note type. **If you upgraded, open Settings once and pick your existing deck.**
- Test suite grew from 254 to about 600 tests (line coverage 48% to 73%), covering the Anki/translation mining path, the card queue, recent files, controllers and a main-window smoke test. CI now prints a coverage report (no failure threshold yet).
- Adding a card and processing the queue now run in the background, so a slow or busy Anki no longer freezes the window.
- Checking whether online/offline translation is available no longer blocks the window at startup or when toggling.
- Welcome screen: primary *Open PDF or video…* button near the top, no duplicate Open/Recent buttons, a centred library empty state, and the page scrolls instead of squashing on small windows.
- The settings gear is now a labelled *Settings* button. The title in the top bar no longer sits in a white box.
- Requirements are split: `requirements.txt` (core), `-offline`, `-media` and `-dev`.
- **PDF reading is much more responsive.** Clicking or Ctrl+hovering a word only moves a highlight overlay instead of re-rendering the whole page (about 10x faster). Pages now render in the background, recently viewed and neighbouring pages are cached, and page turns no longer rewrite your data folder's directory structure or rebuild the (hidden) library grid.

### Fixed
- Switching theme or finishing the Anki vocabulary sync did not refresh word highlights on an open PDF.
- Pressing Ctrl+Return after a failed translation could add an Anki card (or queue one) with `Translation error: ...` as its back. Cards now need a real translation.
- **Study-time tracker**: time stopped being counted for good after the first 2-minute break. It now resumes on your next action.
- **Study-time tracker**: background work (page pre-translation, selection resets) made the indicator show *active* when you weren't doing anything. Only real input (mouse, scrolling, keys), visible translations and video playback count now.
- Study time no longer pauses while you're in one of the app's own dialogs, the indicator updates within seconds, time after midnight counts toward the new day, and reopening a book at a saved page no longer counts as pages read.
- Anki errors such as *duplicate note* and translation backend errors were silently swallowed, leaving the UI stuck. They're now shown.
- AnkiConnect requests now time out instead of hanging forever.
- Background saves could finish out of order (older data overwriting newer), and the last save could be lost on exit. Saves are now ordered and flushed when the app closes.
- The *pre-translate* preference was reset on every restart.
- Words from a previous deck's snapshot are no longer highlighted after switching decks.
- Closing the app while translations were in flight printed thread errors.
- *Open data folder* works on macOS and Linux.

### Removed
- About 600 lines of dead duplicate translation, PDF and video code from the main window.

## Development history (pre-release)

### 2026-10-17

#### Automatic Miner Sources Now Come From the Queue File

- The queue file is now a markdown file (`automine_inputs.md`); its format is unchanged.
- `automine_inputs.txt` is grouped into `# <source>` sections; the source is a local PDF/SRT path (optionally quoted) or a web URL, and the lines below it are mined from that source. Approved words are removed from their own section only.
- Web page sources are downloaded and split into sentence contexts by paragraph (`extract_url_contexts`); a source that fails to load is skipped with a warning.
- A `# none ...` section takes pasted sentences with the target word in `[brackets]`; each line is its own context and no source is loaded.
- The recent-sources picker and the `SOURCE_DOCUMENT` argument are disabled (code kept). `auto_miner.py [INPUT_FILE]` is the only form.

### 2026-09-23

#### Added In-Terminal Queue Editor to Automatic Miner

- Launching `auto_miner.py` now opens a terminal text editor pre-filled with `automine_inputs.txt`, instead of requiring the queue to be edited separately before running.
- Supports typing, arrow-key navigation, and Enter for new lines; Ctrl+S saves the queue and transitions straight into mining.

### 2026-09-07

#### Improved Automatic Miner Card Preview

- Renders the proposed front and back in a bordered, Anki-style terminal card during interactive review.
- Wraps long content to a responsive card width while preserving ANSI highlighting and geometric alignment.

### 2026-09-02

#### Improved Automatic Miner

- Starts Anki automatically when it is not already running, then waits for AnkiConnect before mining.
- Adds keyboard context-window editing during review: `,`/`.` move the start one word, and `<`/`>` move the end one word without excluding the mined phrase.
- Shows up to five words before and after the active context window in gray on the same `front:` line; those words can be added to the card context with the window controls.
- Updates the Google Translate dependency pins to a compatible modern `googletrans`/`httpx` stack, fixing the `httpcore.SyncHTTPTransport` import failure.
- Surfaces Google Translate HTTP failures instead of accepting `googletrans`'s source-text fallback, so auto-miner cannot create a card with an untranslated back.
- Falls back to the local MarianMT translator for the rest of an auto-miner session after Google Translate fails; its model is downloaded only when needed.

### 2026-05-12

#### Added Content Browser to Welcome Page

Implemented a visual content browser with thumbnail previews on the welcome page to complement the existing recent files list. Files are automatically added to the library when opened via any method (Ctrl+O, recent files, or grid).

Added:
- `ContentBrowserManager` (`core/content_browser_manager.py`) - State manager for imported content library with signal-based updates
- `PreviewGenerator` (`core/preview_generator.py`) - Async thumbnail generation service for PDFs (first page) and videos (frame at 1 second) with disk caching
- `ContentBrowserItem` (`gui/widgets/content_browser_item.py`) - 180x240px grid card widget with preview, filename, and metadata (page count/duration)
- `ContentBrowserGrid` (`gui/widgets/content_browser_grid.py`) - Responsive grid container with FlowLayout that wraps items to window width
- Right-click context menu to remove items from library
- Library section on welcome page with visual grid below recent files

Changed:
- PDFController and VideoController now add opened files to content browser automatically
- Welcome page layout optimized for taller content sections with reduced margins and spacing
- Content browser stored in `user_data["imported_content"]` with preview cache in `~/.lingua-loop/data/previews/`

Features:
- Click grid items to open content at last reading/viewing position
- Dark mode support with automatic theme refresh
- Empty state handling when no content imported
- All styling from Theme constants following architecture patterns

Test Coverage:
- Added 32 new tests (18 core, 14 GUI) - all passing
- `tests/core/test_content_browser_manager.py` - State management and signal emission
- `tests/core/test_preview_generator.py` - Async preview generation and caching
- `tests/gui/test_content_browser_widgets.py` - Widget behavior and user interactions

#### Main Window Refactor Cutover

Refactored the app's `main_window.py` around extracted services, controllers, and helper widgets so the window is no longer the primary owner of translation, PDF, video/subtitle, and queue workflows.

Added:
- `TranslationService` for translation cache ownership, backend mode/language switching, request deduplication, and async translation/prefetch tasks
- `PDFService` for PDF document lifecycle, render metadata, hit-testing, and selection context extraction
- `VideoService` for subtitle lifecycle, offset state, subtitle lookup, and subtitle selection helpers
- Expanded `AnkiService` to own queue workflows and card-processing operations in addition to connection refresh
- GUI controllers: `MiningController`, `PDFController`, `VideoController`, and `WorkspaceController`
- Extracted helper widgets: `pdf_clickable_label.py`, `queue_dialog.py`, and `subtitle_generator_dialog.py`

Changed:
- `SelectionState` is now a signal-emitting core state manager instead of a passive dataclass container
- `main_window.py` now composes controllers/services and keeps compatibility wrappers only where tests and legacy entrypoints still depend on them
- Added direct coverage for the new seams with `test_translation_service.py`, `test_pdf_controller.py`, and `test_video_service.py`

Verification:
- Focused refactor test suite passed: `54 passed`

### 2026-05-11

#### Added Floating Shortcut Panel

Implemented a floating shortcut panel that overlays the right side of the main window in PDF and VIDEO modes. The panel provides quick access to:
- **Mark page complete** - Checkbox to track reading progress with completion state persisted to user data
- **Quick add to Anki** - Direct shortcut to add current selection without opening the edit dialog
- **View queue** - Quick access to pending cards dialog
- **Toggle dark mode** - Instant theme switching

The panel is minimizable to a small icon, repositions on window resize, and follows the 4-layer architecture with `CompletionTracker` state manager in the core layer and `ShortcutPanel` widget in the GUI layer. Page completion data is stored in `user_data.json` under a new `progress` section with timestamps, normalized file paths, and support for both PDF pages and video completion tracking.

#### Added Dark Mode And PDF Inversion

Added a persisted light/dark appearance setting in the gear menu, wired the GUI theme system to switch palettes at runtime, and refreshed the main widgets in place when the mode changes. In PDF mode, dark appearance now inverts the rendered page image before highlights are painted so text-heavy PDFs display as dark background with light text.

#### Fixed Anki "Today" Counter

Added persisted per-day Anki add analytics for app-managed card additions and wired the command bar stats chip to use that state. The top-right counter now increments on successful direct adds and queued-card processing instead of always showing `0 today`.

#### Removed Embedded Console Pane

Removed the bottom-left `>_` console toggle and in-app console pane. The app now sends runtime logs to the main Python terminal while keeping session log files on disk.

#### Compact PDF Header/Footer And Scroll Reset

Reduced the PDF-mode command bar and status bar heights, updated the footer guidance to include translate/phrase/Anki shortcuts, and reset the PDF scroll position to the top whenever the user changes pages.

#### Centralized Custom Scrollbar Styling

Added `Theme.get_scrollbar_style()` and applied the shared custom scrollbar styling to the welcome recent files list, PDF scroll area, queue list, and console output. This removes duplicated inline scrollbar CSS and makes scrollbar colors and hover states consistent with the app theme.

### 2026-05-09

#### Extended AGENTS.md with Comprehensive Quick-Start Guide

Extended AGENTS.md from 5 lines to 556 lines with a comprehensive quick-start guide for AI agents working on this codebase. The extension provides:
