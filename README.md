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
- Video player with clickable subtitles. Load an `.srt`, `.vtt` or `.ass` file. Subtitles can be clicked and mined into Anki cards just like documents.
- Automated Anki card generation. Following the Refold method (refold.la/roadmap/library/sentence-mining), you can click "add to Anki" after translating a word or phrase to automatically generate an Anki card. The front of the card contains the sentence the word came from (dynamically detected by the app) with the target word highlighted, and the back shows the target word's translation.
- Offline translation with small language packs you download inside the app, and Google Translate (or DeepL with your own key) when a pack is missing.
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
pip install -r requirements-offline.txt   # only for language pairs without a downloadable pack (PyTorch, several GB)
```

### Run

```bash
# Windows
run_immersion.bat
# any platform
python -m immersion_app.app
```

## First run

The first time, a short setup asks for your languages, translation and Anki, and offers a story to make your first card from. After that the app opens to the start page: **Continue** with the last file, or choose **Reading**, **Video**, **Screen Miner** or **Lookup**. You can also drop a book, video or subtitle file on the window. Recent files and the library resume saved positions.

**Tools → Space out sentences** turns a dense PDF or EPUB into an easier-to-read EPUB copy: one sentence at a time with space around it, and long sentences broken at natural pauses. Scanned PDFs without selectable text and copy-protected books can't be converted, and tables or complicated page layouts may come out rough.

The **Getting started** checklist walks you through setup:

![Welcome screen](docs/screenshots/welcome.png)

1. **Connect Anki.** The checklist on the start page shows what is missing, with a button that fixes it: start Anki, get the add-on, or create the deck. To choose your own deck, open Anki and go to **Settings** (Ctrl+,) → *Anki*. Each language you learn has its own deck and card settings; switch language at the top of the window. Pick the deck you want cards to go to, the note type, and which fields should hold the sentence and the translation. By default it uses a deck called `Language Immersion Tools` with the built-in `Basic` note type (`Front` / `Back`). If the deck doesn't exist yet, *Create deck* will make it.
2. **Select native and target languages.** 

![Settings](docs/screenshots/settings.png)

## Everyday use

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

If Anki isn't ready when you add a card, the card waits in a queue and is sent by itself once Anki is open (turn this off in *Settings → Send waiting cards when Anki opens*). Cards you queue on purpose with Ctrl+Shift+Enter wait until you send them. *View queue* shows the waiting cards and why each one wasn't sent; edit, delete or send them there.

Added a card by mistake? *Undo* in the message that appears removes it again.

The dot in the status bar fills in (●) when study time is being counted. It counts while Language Immersion Tools is the active window and you've touched the mouse or keyboard in the last 2 minutes, or while a video is playing. Otherwise it pauses.

![Dark mode](docs/screenshots/reader_dark.png)

## `immerse` command

`pip install -e .` in your virtual environment provides `immerse`. On Linux you can instead link the launcher script onto your PATH, which works without activating the environment:

```bash
ln -s "$PWD/run_immersion.sh" ~/.local/bin/immerse
```

| Command | Opens |
|---|---|
| `immerse` | The start page |
| `immerse screen` | Screen Miner |
| `immerse read [file]` (or `book`) | Reading; your latest document if no file is given |
| `immerse video [file]` (or `watch`) | Video; your latest video if no file is given |
| `immerse lookup` | Lookup |
| `immerse help` | The list of commands, in the terminal |

## Screen Miner (mine from TV subtitles)

Choose **Screen Miner** on the start page to open the floating Screen Miner. Capture a subtitle, read the translated line, click a word, and make a card. Global hotkeys and screen capture are supported on Linux/X11. Clipboard input also works without screen capture.

```bash
sudo apt install tesseract-ocr tesseract-ocr-spa tesseract-ocr-jpn   # one pack per language you watch
pip install -r requirements-screen.txt
python -m immersion_app
```

Text is read by RapidOCR (PaddleOCR models, run locally), which handles pixel game fonts such as Pokémon's. It downloads its models on first use. Without it, or if it fails, Tesseract is used.

| Key | Action |
|---|---|
| Ctrl+Shift+Space (works from the video player) | Capture: the screen freezes, drag over the subtitle |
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
| Ctrl+, / F1 / Ctrl+Q | Settings / shortcuts / return to the start page |

Cards have the same format as the rest of the app and are tagged `source:screen`. If Anki isn't running they go to the offline queue. Languages, automatic translation and Anki settings are shared across all immersion modes; the capture key is set in Screen Miner's Settings. Players with DRM protection may capture as a black image.

## Translation

*Settings → Translation* chooses how all four modes translate:

- **Automatic** (default): offline when the language pack is there, otherwise online.
- **Offline only**: nothing you read leaves your computer.
- **Online only**.

**Offline packs** (about 80 MB per language pair) are downloaded with one click in Settings, or from the note that appears the first time Google Translate is used. There are packs from every supported language into English, and for most pairs between Spanish, French, Italian and English. Other pairs are translated online, or with `requirements-offline.txt`, which downloads the original model and converts it on your computer.

**Online** translation uses Google Translate through the unofficial [googletrans](https://pypi.org/project/googletrans/). The words and sentences you translate are sent to Google, and so are the new words of a page you open, so they are ready when you click them; words you already know are left out. You can turn this pre-translation off. With your own [DeepL API key](https://www.deepl.com/pro-api) DeepL is used instead, and only for what you click. The key is stored in `state/deepl_key.txt` in the data folder and isn't part of a backup.

## Data storage

Settings, the card queue, study history and logs are all stored in a per-user folder. *Settings → Export backup* saves all of it except the logs to one file. The folder is:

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

Choose **Read outside the app** and type an unfamiliar word from a paper book or another application. *Find example sentences in a book…* takes a digital copy (PDF, EPUB, SRT or web page URL) and puts the word's own sentence on the card. The app shows nearby spelling suggestions and starts at the match nearest your most recent reading position. The buttons that then appear let you go through the matches, adjust the card sentence, or translate a sentence or page for reference. You can edit the word translation and sentence before adding the card with Ctrl+Enter.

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
- **Cards don't reach Anki.** The Anki badge, and the checklist on the start page, say what is missing (Anki closed, add-on missing, deck missing). Click it to fix that.
- **Translations fail or say that Google Translate is refusing requests (HTTP 429).** The app uses Google Translate unofficially, and Google sometimes blocks it for a while. Download the offline pack in *Settings → Translation*, add a DeepL key, or wait.
- **A video won't play.** Language Immersion Tools uses Qt's FFmpeg backend, and some AV1 and HEVC files won't play with it. Convert them to H.264 first (`scripts/convert_to_h264.ps1` does this on Windows).

## License
Language Immersion Tools is free software under the [GNU General Public License v3.0](LICENSE).

It's built on [PySide6/Qt](https://www.qt.io/qt-for-python) (LGPL-3.0), [PyMuPDF](https://pymupdf.readthedocs.io/) (AGPL-3.0) and [googletrans](https://pypi.org/project/googletrans/) (MIT), plus [Transformers](https://github.com/huggingface/transformers)/[PyTorch](https://pytorch.org/) and [Whisper](https://github.com/openai/whisper) if you install the extras. The offline packs are [OPUS-MT](https://github.com/Helsinki-NLP/Opus-MT) models by the Language Technology Research Group at the University of Helsinki (CC-BY 4.0), converted for [CTranslate2](https://github.com/OpenNMT/CTranslate2) and downloaded from [Hugging Face](https://huggingface.co/manancode). The app bundles the [Inter](https://rsms.me/inter/) typeface (SIL Open Font License 1.1, see `src/immersion_app/gui/fonts/OFL.txt`). Language Immersion Tools isn't affiliated with Anki or AnkiConnect.

Please only use it with books and videos you have the right to use.
