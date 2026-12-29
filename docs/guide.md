# Guide

[Everyday use](#everyday-use) · [Anki](#anki) · [Screen Miner](#screen-miner) · [Translation](#translation) · [Data storage](#data-storage) · [Lookup](#lookup) · [Space out sentences](#space-out-sentences) · [Troubleshooting](#troubleshooting)

## Everyday use

The app opens to the start page: **Continue** with the last file, or choose **Reading**, **Video**, **Screen Miner** or **Lookup**. You can also drop a book, video or subtitle file on the window. Recent files and the library resume saved positions.

| Action | How |
| --- | --- |
| Translate a word | Click it (PDF or subtitle) |
| Translate a phrase | Click the first word, Shift+click the last |
| Quick lookup (PDF) | Hold Ctrl and hover |
| Add the selection to Anki | Ctrl+Space (or Ctrl+Enter, or the **+** in the popover) |
| Edit the card before adding it | Ctrl+E, or *Edit* in the popover |
| Queue it for later | Ctrl+Shift+Enter |
| Open a PDF or video | Ctrl+O |
| Switch mode: Reading / Video / Screen Miner / Lookup | Ctrl+1 / 2 / 3 / 4, or the **Mode** menu |
| Load subtitles for the video | Ctrl+L |
| Find in the document (PDF/EPUB) | Ctrl+F, then Enter / Shift+Enter for next / previous |
| Contents and bookmarks (PDF/EPUB) | Ctrl+B; Ctrl+D bookmarks the page |
| Mark the page complete | Ctrl+M |
| Text size, font and spacing (EPUB) | *Aa* below the page |
| Previous / next page (PDF) | ← / → |
| Play / pause, seek 5 s (video) | Space, ← / → |
| Previous / next subtitle, replay it (video) | Shift+← / Shift+→, R |
| Shift subtitles ±0.5 s | Ctrl+← / Ctrl+→ |
| Zoom in / out / fit width (PDF) | Ctrl+= / Ctrl+- / Ctrl+0 |
| Subtitle size (video) | Ctrl+= / Ctrl+- |
| Fullscreen | F11 or F |
| Close the translation popover, then the find bar, then leave fullscreen | Esc |
| Settings | Ctrl+, |
| Select words without a mouse (Reading, Video) | Alt+← / Alt+→, with Shift for a phrase; Alt+↑ / Alt+↓ for another line |
| All shortcuts and gestures of the current mode | F1, or *?* at the top right |

If Anki isn't ready when you add a card, the card waits in a queue and is sent by itself once Anki is open (turn this off in *Settings → Anki*). Cards you queue on purpose with Ctrl+Shift+Enter wait until you send them. *View queue* shows the waiting cards and why each one wasn't sent; edit, delete or send them there.

Added a card by mistake? *Undo* in the message that appears removes it again.

The dot in the status bar fills in (●) when study time is being counted. It counts while Language Immersion Tools is the active window and you've touched the mouse or keyboard in the last 2 minutes, or while a video is playing. Otherwise it pauses. Looking into a file for 5 seconds or less isn't counted.

Screen Miner can't see whether you are still playing or watching, so it estimates: each capture or lookup counts as 10 minutes, or less if another one follows sooner or you close Screen Miner. Change this in *Settings → Screen Miner*, and enter there what you're playing or watching to see its time under its own name in *Activity*.

## Immersion log

The app can write what you did into your notes: how long you studied, the books, videos and games with their pages and minutes, the words you added to Anki and the words you translated. It works with an Obsidian vault or any other folder with Markdown notes.

1. Switch it on in *Settings → Immersion log*. Vaults that Obsidian knows on this computer are in the list; for another folder use *Browse…*. The log covers what you do from then on.
2. Choose the note. Its name can contain the date, such as `Daily/{date:yyyy-MM-dd}.md`, and it is made if it doesn't exist. Logs go at the end, at the start or under a heading.
3. Change the text format if you like. *Placeholders* lists what can be filled in. A line is left out when it has nothing to say.
4. To fill in a table too, choose the note it is in and what goes in each column. Videos can have a table of their own.

Then use *Tools → Log immersion* whenever you want: it drafts everything since the last log, you correct it, and *Save* adds it. Nothing is written before that. Activity from the last 7 days can be logged. The app only adds text, and keeps the last 50 notes as they were before in the `note-copies` folder of the [data folder](#data-storage).

Each language has its own note, text format and tables. The Android app uses the same text format, but its log is separate: each covers what you did on that device. In Lookup mode words and cards are logged, but no time.

![Dark mode](screenshots/reader_dark.png)

## Anki

The checklist on the start page shows what is missing, with a button that fixes it: start Anki, get the add-on, or create the deck. To choose your own deck, open Anki and go to **Settings** (Ctrl+,) → *Anki*. Each language you learn has its own deck and card settings; switch language at the top of the window. Pick the deck you want cards to go to, the note type, and which fields should hold the sentence and the translation. By default it uses a deck called `Language Immersion Tools` with the built-in `Basic` note type (`Front` / `Back`). If the deck doesn't exist yet, *Create deck* will make it.

![Settings](screenshots/settings.png)

## Screen Miner

Choose **Screen Miner** on the start page to open the floating Screen Miner. Capture a subtitle, read the translated line, click a word, and make a card. It works on Windows, and on Linux with an X11 session. Wayland and macOS don't let the app capture the screen this way; there you can still copy or type the text.

The Windows installer includes everything. From source, install the text recognition first:

```bash
pip install -r requirements-screen.txt
sudo apt install tesseract-ocr tesseract-ocr-spa   # Linux, optional: a second reader for when the first finds nothing
```

Text is read on your computer by RapidOCR (PaddleOCR models), which handles pixel game fonts such as Pokémon's. From source it downloads its models (about 40 MB) on first use.

| Key | Action |
|---|---|
| Ctrl+Shift+Space (works from the video player) | Capture: the screen freezes, drag over the subtitle |
| Ctrl+Alt+V (works from any window) | Use copied text without switching to Screen Miner |
| Ctrl+V (or *Paste*) | Use copied text instead of a capture; line breaks are removed |
| H (or ⇥) | Hide to a tab on the screen edge; click the tab to come back |
| T (or *Type*), then Enter | Type any text to translate (Shift+Enter: new line, Esc: cancel) |
| Delete (or *Clear*) | Clear the line |
| Esc | Clear the word selection, or the line if no word is selected |
| Click or Left/Right | Select a word; its translation appears above it |
| Shift+click or Shift+Left/Right | Extend to a phrase |
| Ctrl+Enter | Add the card (no word selected: the whole line) |
| E, then Enter | Fix a misread line and retranslate |
| Ctrl+1 / Ctrl+2 / Ctrl+4 (or *Mode*) | Switch to Reading / Video / Lookup |
| Ctrl+, / F1 / Ctrl+Q | Settings / shortcuts / return to the start page |

Cards have the same format as the rest of the app and are tagged `source:screen`. If Anki isn't running they go to the offline queue. With the offline translator, the translation of a selected word is the meaning its sentence uses. Languages, automatic translation and Anki settings are shared across all immersion modes; the capture key is set in *Settings → Screen Miner*. Players with DRM protection may capture as a black image.

## Translation

*Settings → Translation* chooses how all four modes translate:

- **Automatic** (default): offline when the language pack is there, otherwise online.
- **Offline only**: nothing you read leaves your computer.
- **Online only**.

**Offline packs** (about 80 MB per language pair) are downloaded with one click in Settings, or from the note that appears the first time Google Translate is used. There are packs from every supported language into English, and for most pairs between Spanish, French, Italian and English. Other pairs are translated online, or with `requirements-offline.txt`, which downloads the original model and converts it on your computer.

**Online** translation uses Google Translate through the unofficial [googletrans](https://pypi.org/project/googletrans/). The words and sentences you translate are sent to Google, and so are the new words of a page you open, so they are ready when you click them; words you already know are left out. You can turn this pre-translation off. With your own [DeepL API key](https://www.deepl.com/pro-api) DeepL is used instead, and only for what you click. The key is stored in `state/deepl_key.txt` in the data folder and isn't part of a backup.

## Data storage

Settings, the card queue, study history and logs are all stored in a per-user folder. *Settings → Data → Export backup* saves all of it except the logs to one file. The folder is:

- Windows: `%APPDATA%\LanguageImmersionTools`
- macOS: `~/Library/Application Support/LanguageImmersionTools`
- Linux: `~/.local/share/LanguageImmersionTools`

*Settings → Data* will open it for you. If you want it somewhere else (like a synced folder or a thumb drive), set the `IMMERSION_DATA_DIR` environment variable.

## Lookup

Choose **Lookup** on the start page and type an unfamiliar word from a paper book or another application. *Find example sentences in a book…* takes a digital copy (PDF, EPUB, SRT or web page URL) and puts the word's own sentence on the card. The app shows nearby spelling suggestions and starts at the match nearest your most recent reading position. The buttons that then appear let you go through the matches, adjust the card sentence, or translate a sentence or page for reference. You can edit the word translation and sentence before adding the card with Ctrl+Enter.

## Words in a book or show

*Tools → Words in a book or show…* counts the different words of the open book or video and compares them with what you know. Without an open file, choose a book, a video with subtitles, or a folder with the subtitles of a whole show, which is counted as one. In the library, right-click a file for the same.

- *hablo* and *hablaron* count as one word, *hablar*. Names and numbers aren't counted; the list *Names* shows what was taken for a name.
- *Count as known* sets what you know: words you made a card for, all words in your cards' sentences, and the most common words of the language. Choose which decks to read and whether only reviewed or mature cards count. The numbers change at once.
- The chart shows how common the words are in the language, not how often they appear in the book. Click a bar to list its words.
- Mark words with the buttons or K, L, I and C (known, learning, ignore, clear). A mark always wins over the other rules. Ctrl+Z takes back the last one.
- *Keep reading* closes the page while counting goes on. If you cancel, or the app closes, the next count goes on where it stopped.
- When Anki is closed, the cards as last read are used. The page says from when they are.

### Highlighted words

*Settings → Reading* sets which words are highlighted in books and subtitles, and whether common ones are left out: *Not the top 2,000* hides the highlight of the 2,000 most common words, without changing what counts as known.

Click a word and press *Known* beside its translation, or use K, L and I, to mark it. Press again to remove the mark, or Ctrl+Z to undo.

### On your phone

The Android app counts the words of a book the same way: tap the bars beside a book, or in the menu while reading. It reads your cards from AnkiDroid. Tap a word on a page and press *I know it* to mark it.

To move the words you marked, use *Save my marks…* and *Add words from a file…* here, and *Save as a file* and *Add from a file* on the phone. Nothing is synced by itself. With the same cards, marks and choices both apps show the same percentage, except in Japanese, where it can differ by a point or two because the phone uses a smaller dictionary to split words.

## Android app

- Take a photo of a page, or open an EPUB or PDF, and tap a word to translate it and make a card. *Listen* reads a book aloud.
- It knows Spanish, French, Italian, English, Japanese and Chinese. *Settings* has the language to translate into.
- Cards made while AnkiDroid isn't available are kept and can be sent later.
- You can share text, a picture or a book with it from other apps.

## Space out sentences

**Tools → Space out sentences** turns a dense PDF or EPUB into an easier-to-read EPUB copy: one sentence at a time with space around it, and long sentences broken at natural pauses. Scanned PDFs without selectable text and copy-protected books can't be converted, and tables or complicated page layouts may come out rough.

## Troubleshooting

- **Cards don't reach Anki.** The Anki badge, and the checklist on the start page, say what is missing (Anki closed, add-on missing, deck missing). Click it to fix that.
- **Translations fail or say that Google Translate is refusing requests (HTTP 429).** The app uses Google Translate unofficially, and Google sometimes blocks it for a while. Download the offline pack in *Settings → Translation*, add a DeepL key, or wait.
- **A video won't play.** Language Immersion Tools uses Qt's FFmpeg backend, and some AV1 and HEVC files won't play with it. Convert them to H.264 first (`scripts/convert_to_h264.ps1` does this on Windows).
