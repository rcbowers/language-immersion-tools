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
- Online or offline translation. Uses Google Translate by default, or MarianMT models running locally if you install the offline extras.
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
# any platform
python -m immersion_app.app
```

## First run

The welcome screen has a **Getting started** checklist that walks you through setup:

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
| Load subtitles for the video | Ctrl+L |
| Previous / next page (PDF) | ← / → |
| Play / pause, seek 5 s (video) | Space, ← / → |
| Shift subtitles ±0.5 s | Ctrl+← / Ctrl+→ |
| Zoom in / out / fit width (PDF) | Ctrl+= / Ctrl+- / Ctrl+0 |
| Subtitle size (video) | Ctrl+= / Ctrl+- |
| Fullscreen | F11 or F |
| Close the translation popover | Esc |
| Settings | Ctrl+, |

If Anki isn't running when you add a card, it goes into a queue so you don't lose it. Once Anki is open, go to **View Queue → Process Queue** to send everything.

The dot in the status bar fills in (●) when study time is being counted. It counts while Language Immersion Tools is the active window and you've touched the mouse or keyboard in the last 2 minutes, or while a video is playing. Otherwise it pauses.

![Dark mode](docs/screenshots/reader_dark.png)

## Online vs offline translation
- **Online** is the default. It uses Google Translate through [`googletrans`](https://pypi.org/project/googletrans/), which is an unofficial library. It needs internet and sends the words you look up to Google, and since it's unofficial it sometimes breaks or gets rate limited. If that happens, turn off *Pre-translate words on each page* in Settings or switch to offline.
- **Offline** uses [MarianMT](https://huggingface.co/Helsinki-NLP) models through Hugging Face Transformers. Install `requirements-offline.txt` first. The first time you use a language pair it downloads that model (a few hundred MB). After that everything stays on your computer. With `ctranslate2` installed (included in `requirements-offline.txt`) the model is also converted once to a faster int8 format, which makes offline translation about 4x faster and its startup about a second.

You can switch in Settings or by clicking the *Translation* badge in the status bar.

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

**Lookup Mode** is for immersing on paper: pick a source on the welcome screen (*Lookup Mode*), type a word, and the app translates it, finds the sentence in your digital copy of the source and adds the Anki card. The same thing is available in a terminal:

```bash
python lookup_miner.py [SOURCE] [--deck "My Deck"] [--source-lang es] [--target-lang en]
```
`SOURCE` is a PDF, EPUB or SRT path or a web URL. Without it you're asked for one (Enter reuses the last source). Languages default to the ones set in the app.

There's also a full-screen, colour version with the same options (`pip install -r requirements-tui.txt` first): `python lookup_miner_tui.py [SOURCE]`. Enter adds the card, Esc skips, `E` edits the translation, Left/Right switch matches, `, . < >` adjust the context, Ctrl+X picks a different source, Ctrl+Q quits. Words match without accents (`cancion` finds `canción`). After translating a sentence (Shift+Enter or `T`), Shift+Up/Down step to the previous/next sentence in the source and translate it for reference (the target word is dropped); Esc goes back to typing a word. Translation runs in the background: the card and its matches (or the next sentence) appear straight away, so you can switch matches or keep stepping while it translates.

**Settings from the terminal.** `immersion_settings.py` is the command-line version of the Settings dialog and uses the same saved settings, so the app and every CLI stay in sync (the app picks up CLI changes when you switch back to its window):

```bash
python immersion_settings.py                    # walk through every setting (lists decks/note types from Anki)
python immersion_settings.py show
python immersion_settings.py set deck="2025 Spanish Immersion" note-type=Basic sentence-field=Front translation-field=Back
python immersion_settings.py check              # verify the deck, note type and fields exist in Anki
python immersion_settings.py keys               # every setting you can set
```

## Troubleshooting
- **Anki says "Not connected."** Make sure Anki is open and AnkiConnect is installed, then click the badge to check again. 
- **Translations fail or say "rate limited" (HTTP 429).** This app uses the unofficial Google Translate API, which can sometimes be throttled/rate-limited. Turn off pre-translation in Settings and wait a while, or switch to offline translation.
- **A video won't play.** Language Immersion Tools uses Qt's FFmpeg backend, and some AV1 and HEVC files won't play with it. Convert them to H.264 first (`scripts/convert_to_h264.ps1` does this on Windows).

## License
Language Immersion Tools is free software under the [GNU General Public License v3.0](LICENSE).

It's built on [PySide6/Qt](https://www.qt.io/qt-for-python) (LGPL-3.0), [PyMuPDF](https://pymupdf.readthedocs.io/) (AGPL-3.0) and [googletrans](https://pypi.org/project/googletrans/) (MIT), plus [Transformers](https://github.com/huggingface/transformers)/[PyTorch](https://pytorch.org/) and [Whisper](https://github.com/openai/whisper) if you install the extras. It bundles the [Inter](https://rsms.me/inter/) typeface (SIL Open Font License 1.1, see `src/immersion_app/gui/fonts/OFL.txt`). Language Immersion Tools isn't affiliated with Anki or AnkiConnect.

Please only use it with books and videos you have the right to use.
