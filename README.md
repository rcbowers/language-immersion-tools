# Language Immersion Tools

[![Tests](https://github.com/rcbowers/language-immersion-tools/actions/workflows/tests.yml/badge.svg)](https://github.com/rcbowers/language-immersion-tools/actions/workflows/tests.yml)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue?logo=python&logoColor=white)
[![License: GPL v3](https://img.shields.io/badge/license-GPLv3-blue.svg)](LICENSE)
[![GitHub stars](https://img.shields.io/github/stars/rcbowers/language-immersion-tools?style=flat&logo=github)](https://github.com/rcbowers/language-immersion-tools/stargazers)
[![GitHub issues](https://img.shields.io/github/issues/rcbowers/language-immersion-tools)](https://github.com/rcbowers/language-immersion-tools/issues)
[![Last commit](https://img.shields.io/github/last-commit/rcbowers/language-immersion-tools)](https://github.com/rcbowers/language-immersion-tools/commits/master)
![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux-lightgrey)

Language Immersion Tools (LIT) is a free desktop app for immersion-based language learning according to methods like Refold.la (not affiliated). Open a PDF or subtitled video, click words to translate them directly in the reader, and automatically generate an Anki card with the target word + sentence context + translation.

I initially built this for my own personal use. I found that I was wasting a lot of time while immersing in ebooks or TV shows in my target language. When I found a word, I would have to stop, copy the word into Google Translate, then manually create an Anki card, then go back to immersion. I built this to consolidate and partially automate that workflow so I could spend more time actually immersing. LIT grew organically over time as I tweaked and added new features that I wanted. 

Requests for new features are more than welcome! Please create an issue for this. An experimental branch will be used to contain all the niche features that I add for myself; you may use that branch if you'd like, put the master branch will generally be more stable. 

LIT also tracks analytics about your activity and progress if you're into that kind of thing. Time spent actively using the app, total words mined, the relative frequency of those words (according to standard lists), etc. This is all stored locally for you to use as you please.

![Reading a Spanish PDF with a translation popover](docs/screenshots/reader.png)

## Features

- PDF/EPUB reader (EPUB page numbers depend on the reader's fixed page layout). Click a word to translate it, Shift+click to translate phrase, or hold Ctrl and hover for a quick lookup. 
- Video player with clickable subtitles. Load an `.srt` file. Subtitles can be clicked and mined into Anki cards just like documents.
- Automated Anki card generation. Following the Refold method (refold.la/roadmap/library/sentence-mining), you can click "add to Anki" after translating a word or phrase to automatically generate an Anki card. The front of the card contains the sentence the word came from (dynamically detected by the app) with the target word highlighted, and the back shows the target word's translation.
- Automatic offline-first translation. Uses local MarianMT when available, with Google Translate fallback.
- Screen Miner for mining subtitles from another application and Lookup Mode for words from paper or other external text. All four modes share translation, Anki settings and the card queue.
- (Coming soon) Model Context Protocol support for LLM integration. Features TBD; will be fully optional.

Currently supports Spanish, French, Italian, Japanese, Chinese and English, in any combination.

## Install
### Windows installer

Download `LanguageImmersionTools-Setup-<version>.exe` from the [latest release](../../releases/latest) and run it (no admin rights needed). The installer is not code-signed, so Windows SmartScreen may show "Windows protected your PC": click *More info*, then *Run anyway*. The installer includes online translation only. Offline translation and subtitle generation need the source install below.

### Install from source (any platform)

Your LLM of choice (ChatGPT, Claude, Gemini, Grok, etc.) can assist with this if needed.

### Requirements

- Anki desktop with the AnkiConnect add-on. In Anki go to *Tools → Add-ons → Get Add-ons…*, enter `2055492159`, and restart Anki.
- Python 3.11 or newer. 
- FFmpeg on your `PATH`. You only need this for generating subtitles or using the audio tools.

### Installing from source

```bash
git clone https://github.com/rcbowers/language-immersion-tools.git
cd language-immersion-tools
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
```

There are two optional extras:

```bash
pip install -r requirements-offline.txt   # offline translation (MarianMT + PyTorch, several GB)
```

### Run

```bash
# Windows
run_immersion.bat
# Linux / macOS
./run_immersion.sh
# any platform, attached to the terminal
python -m immersion_app.app
```

On Linux, add the app to your applications menu to start it without a terminal. Right-click the entry to go straight to a mode. Run it again if you move the folder; `--remove` takes the entry away.

```bash
scripts/install_menu_entry.sh
```

`run_immersion.bat` and `run_immersion.sh` start the app without keeping a terminal open. If it doesn't appear, look at `launcher.log` in the `logs` folder of the app's data folder (Linux: `~/.local/share/LanguageImmersionTools/logs`, Windows: `%APPDATA%\LanguageImmersionTools\logs`).

## First run

The app always opens to a launcher. Choose **Watch a local video**, **Watch in another application**, **Read a PDF or EPUB**, or **Read outside the app**. Recent files and the library resume saved positions.

Under **Generate content**, **(Text) Space out sentences** turns a dense PDF or EPUB into an easier-to-read EPUB copy: one sentence at a time with space around it, and long sentences broken at natural pauses. Scanned PDFs without selectable text and copy-protected books can't be converted, and tables or complicated page layouts may come out rough.

The **Getting started** checklist walks you through setup:

![Welcome screen](docs/screenshots/welcome.png)

1. **Connect Anki.** Open Anki first, then go to **Settings** (Ctrl+,) → *Load from Anki*. Pick the deck you want cards to go to, the note type, and which fields should hold the sentence and the translation. By default it uses a deck called `Language Immersion Tools` with the built-in `Basic` note type (`Front` / `Back`). If the deck doesn't exist yet, *Create deck* will make it.
2. **Select native and target languages.** 

![Settings](docs/screenshots/settings.png)

## Everyday use

| Action | How |
| --- | --- |
| Translate a word | Click it (PDF or subtitle) |
| Translate a phrase | Click the first word, Shift+click the last |
| Quick lookup (PDF) | Hold Ctrl and hover |
| Add the selection to Anki | Ctrl+Space (or Ctrl+Enter, or the **+** in the popover) |
| Queue it for later | Ctrl+Shift+Enter |
| Open a PDF or video | Ctrl+O |
| Switch mode: Reading / Video / Screen Miner / Lookup | Ctrl+1 / 2 / 3 / 4, or the **Mode** menu |
| Load subtitles for the video | Ctrl+L |
| Find in the document (PDF/EPUB) | Ctrl+F, then Enter / Shift+Enter for next / previous |
| Previous / next page (PDF) | ← / → |
| Play / pause, seek 5 s (video) | Space, ← / → |
| Shift subtitles ±0.5 s | Ctrl+← / Ctrl+→ |
| Zoom in / out / fit width (PDF) | Ctrl+= / Ctrl+- / Ctrl+0 |
| Subtitle size (video) | Ctrl+= / Ctrl+- |
| Fullscreen | F11 or F |
| Close the translation popover, then the find bar | Esc |
| Settings | Ctrl+, |

If Anki isn't running when you add a card, it goes into a queue so you don't lose it. Once Anki is open, go to **View Queue → Process Queue** to send everything.

The dot in the status bar fills in (●) when study time is being counted. It counts while Language Immersion Tools is the active window and you've touched the mouse or keyboard in the last 2 minutes, or while a video is playing. Otherwise it pauses.

![Dark mode](docs/screenshots/reader_dark.png)

## `immerse` command

`pip install -e .` in your virtual environment provides `immerse`. On Linux you can instead link the launcher script onto your PATH, which works without activating the environment:

```bash
ln -s "$PWD/run_immersion.sh" ~/.local/bin/immerse
```

| Command | Opens |
|---|---|
| `immerse` | The launcher |
| `immerse screen` | Screen Miner |
| `immerse read [file]` (or `book`) | Reading; your latest document if no file is given |
| `immerse video [file]` (or `watch`) | Video; your latest video if no file is given |
| `immerse lookup` | Lookup |
| `immerse help` | The list of commands, in the terminal |

With the linked script, the app opens and your prompt comes back; closing the terminal leaves the app open. Add `--terminal` to keep it attached and see its log there. The `pip` version always stays attached.

## Screen Miner (mine from TV subtitles)

Choose **Watch in another application** on the launcher to open the floating Screen Miner. Lasso a subtitle, read the translated line, click a word, and make a card. Global hotkeys and screen capture are supported on Linux/X11. Clipboard input also works without screen capture.

```bash
sudo apt install tesseract-ocr tesseract-ocr-spa tesseract-ocr-jpn   # one pack per language you watch
pip install -r requirements-screen.txt
python -m immersion_app
```

Text is read by RapidOCR (PaddleOCR models, run locally), which handles pixel game fonts such as Pokémon's. It downloads its models on first use. Without it, or if it fails, Tesseract is used.

| Key | Action |
|---|---|
| Ctrl+Shift+Space (works from the video player) | Lasso: the screen freezes, drag over the subtitle |
| Ctrl+Alt+V (works from any window) | Use copied text without switching to Screen Miner |
| Ctrl+V (or *Paste*) | Use copied text instead of a capture |
| H (or ⇥) | Hide to a tab on the screen edge; click the tab to come back |
| T (or *Type*), then Enter | Type any text to translate (Shift+Enter: new line, Esc: cancel) |
| Delete (or *Clear*) | Clear the line |
| Esc | Clear the word selection, or the line if no word is selected |
| Click or Left/Right | Select a word; its translation appears above it |
| Shift+click or Shift+Left/Right | Extend to a phrase |
| Ctrl+Enter | Add the card (no word selected: the whole line) |
| E, then Enter | Fix a misread line and retranslate |
| Ctrl+1 / Ctrl+2 / Ctrl+4 (or *Mode*) | Switch to Reading / Video / Lookup |
| Ctrl+, / F1 / Ctrl+Q | Settings / shortcuts / return to launcher |

Cards have the same format as the rest of the app and are tagged `source:screen`. If Anki isn't running they go to the offline queue. Languages, automatic translation and Anki settings are shared across all immersion modes; the lasso hotkey is set in Screen Miner's Settings. Players with DRM protection may capture as a black image.

## Automatic translation

All four immersion modes prefer local [MarianMT](https://huggingface.co/Helsinki-NLP) translation. Install `requirements-offline.txt` to enable it. The first use of a language pair downloads its model (a few hundred MB). CTranslate2, included in the offline extras, converts models to a faster int8 format once and reuses the converted model.

If local translation fails or the offline dependencies are unavailable, the application automatically uses Google Translate through [googletrans](https://pypi.org/project/googletrans/). Online fallback needs internet access and sends the text being translated to Google. The translation indicator displays the backend in use. You can turn off background pre-translation in Settings.

## Data storage

Settings, the card queue, study history and logs are all stored in a per-user folder:

- Windows: `%APPDATA%\Language Immersion Tools`
- macOS: `~/Library/Application Support/LanguageImmersionTools`
- Linux: `~/.local/share/LanguageImmersionTools`

*Settings → Data folder → Open* will open it for you. If you want it somewhere else (like a synced folder or a thumb drive), set the `IMMERSION_DATA_DIR` environment variable.

## Companion tools

There are also some command-line tools in `src/immersion_app/cli`. These will probably be integrated into the main LIT app at some point:

```bash
python -m immersion_app.cli.queue                                    # send queued cards to Anki
python -m immersion_app.cli.subtitles --mode folder --video-folder videos -l es   # Whisper subtitles for a folder
python -m immersion_app.cli.audio "https://youtube.com/watch?v=..."  # download/extract audio
python -m immersion_app.cli.analyze books --types srt pdf            # word-frequency analysis
```
`auto_miner.py` is a terminal tool for mining a batch of words at once. Make a markdown file with words listed under `# <source>` headers, where the source is a PDF, an SRT file or a web URL. It finds each word in its source, lets you pick the example sentence, and then makes the cards. This is nice for if you immersed outside of the LIT app (i.e. in a paper book) and still want to use the LIT auto Anki generation. 

```bash
python auto_miner.py [INPUT_FILE] [--deck "My Deck"] [--source-lang es] [--target-lang en]
```
By default it reads `automine_inputs.md` from the data folder. You can point it at a different file with `IMMERSION_AUTOMINE_FILE`.

## Lookup Mode (read outside the app)

Choose **Read outside the app** to enter unfamiliar words from a paper book or another application. Optionally load a digital copy (PDF, EPUB, SRT or web page URL) for matching example sentences. The app shows nearby spelling suggestions and starts at the match nearest your most recent reading position. Use the context controls to review the match, adjust the card sentence, or translate a sentence or page for reference. You can edit the word translation and sentence before adding the card with Ctrl+Enter.

**Settings from the terminal.** `immersion_settings.py` is the command-line version of the Settings dialog and uses the same saved settings, so the app and every CLI stay in sync (the app picks up CLI changes when you switch back to its window):

```bash
python immersion_settings.py                    # walk through every setting (lists decks/note types from Anki)
python immersion_settings.py show
python immersion_settings.py set deck="2025 Spanish Immersion" note-type=Basic sentence-field=Front translation-field=Back
python immersion_settings.py check              # verify the deck, note type and fields exist in Anki
python immersion_settings.py keys               # every setting you can set
```

## Android app

Mines words into AnkiDroid from photos of printed text, and from PDFs and EPUBs fitted to the phone's screen. It works without the desktop app; see [`android/README.md`](android/README.md).

## Troubleshooting
- **Anki says "Not connected."** Make sure Anki is open and AnkiConnect is installed, then click the badge to check again. 
- **Translations fail or say "rate limited" (HTTP 429).** This app uses the unofficial Google Translate API, which can sometimes be throttled/rate-limited. This only affects the online fallback: install the offline dependencies so translation runs locally, or turn off pre-translation in Settings and wait a while.
- **A video won't play.** Language Immersion Tools uses Qt's FFmpeg backend, and some AV1 and HEVC files won't play with it. Convert them to H.264 first (`scripts/convert_to_h264.ps1` does this on Windows).

## License
Language Immersion Tools is free software under the [GNU General Public License v3.0](LICENSE).

It's built on [PySide6/Qt](https://www.qt.io/qt-for-python) (LGPL-3.0), [PyMuPDF](https://pymupdf.readthedocs.io/) (AGPL-3.0) and [googletrans](https://pypi.org/project/googletrans/) (MIT), plus [Transformers](https://github.com/huggingface/transformers)/[PyTorch](https://pytorch.org/) and [Whisper](https://github.com/openai/whisper) if you install the extras. It bundles the [Inter](https://rsms.me/inter/) typeface (SIL Open Font License 1.1, see `src/immersion_app/gui/fonts/OFL.txt`). Language Immersion Tools isn't affiliated with Anki or AnkiConnect.

Please only use it with books and videos you have the right to use.
