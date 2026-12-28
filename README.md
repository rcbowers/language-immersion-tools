# Language Immersion Tools

![Language Immersion Tools — Keep the sentences worth remembering](docs/branding/github-banner.png)

[![Tests](https://github.com/rcbowers/language-immersion-tools/actions/workflows/tests.yml/badge.svg)](https://github.com/rcbowers/language-immersion-tools/actions/workflows/tests.yml)
[![License: GPL v3](https://img.shields.io/badge/license-GPLv3-blue.svg)](LICENSE)
![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux-lightgrey)

Read books and watch videos in the language you're learning. Click a word to see what it means, and add it to Anki with the sentence it came from.

![Clicking a word in a Spanish story and adding it to Anki](docs/screenshots/demo.gif)

Free and open source, for Spanish, French, Italian, Japanese, Chinese and English in any combination.

## Download

**Windows:** get `LanguageImmersionTools-Setup-<version>.exe` from the [latest release](../../releases/latest) and run it. It doesn't need admin rights. The installer isn't code-signed, so Windows may say "Windows protected your PC": click *More info*, then *Run anyway*.

**macOS and Linux:** [install from source](docs/install-from-source.md).

**Android:** a separate app for photos of printed pages and for books on the phone; see [android/README.md](android/README.md).

## Your first card

1. Install [Anki](https://apps.ankiweb.net) and open it. In Anki, go to *Tools → Add-ons → Get Add-ons…*, enter `2055492159`, and restart Anki. This add-on (AnkiConnect) lets other apps add cards.
2. Start Language Immersion Tools and choose your languages. The setup checks Anki and says what is missing.
3. Open the short story it offers and click a word you don't know.
4. Press **+**. The card is in Anki: the sentence with the word highlighted on the front, the translation on the back.

You can skip Anki at first. Cards then wait in the app until Anki is open.

## What you can do

- **Reading:** PDF and EPUB books. Click a word, or Shift+click for a phrase.
- **Video:** your own video files with clickable subtitles (`.srt`, `.vtt`, `.ass`).
- **Screen Miner:** capture text from any other window, such as a streaming site or a game. Windows, and Linux with X11.
- **Lookup:** reading on paper? Type the word and make a card, with the sentence from a digital copy if you have one.
- **Offline translation** with a small language pack, or Google Translate, or DeepL with your own key.
- **Activity:** time spent, cards added, and how common your words are.

Press **F1** in the app for the shortcuts of the mode you're in. The [guide](docs/guide.md) explains everything else, including [what to do when something doesn't work](docs/guide.md#troubleshooting).

![The start page](docs/screenshots/welcome.png)

## Privacy

There is no account and no tracking. Your books, history and cards stay on your computer. Text you translate goes to Google Translate or DeepL unless you use an offline pack. [Details](docs/privacy.md)

## Why this exists

I initially built this for my own use. While immersing in ebooks or TV shows, I had to stop at each new word, copy it into Google Translate, make an Anki card by hand, and then find my way back in. This app does those steps for me, so I can spend more time actually immersing. It follows the sentence mining method described by [Refold](https://refold.la/roadmap/library/sentence-mining) (not affiliated).

Requests for new features are more than welcome: [open an issue](../../issues). To report a problem, use *Tools → Report a problem* in the app.

## License

Language Immersion Tools is free software under the [GNU General Public License v3.0](LICENSE).

It's built on [PySide6/Qt](https://www.qt.io/qt-for-python) (LGPL-3.0), [PyMuPDF](https://pymupdf.readthedocs.io/) (AGPL-3.0) and [googletrans](https://pypi.org/project/googletrans/) (MIT), plus [Transformers](https://github.com/huggingface/transformers)/[PyTorch](https://pytorch.org/) and [Whisper](https://github.com/openai/whisper) if you install the extras. The offline packs are [OPUS-MT](https://github.com/Helsinki-NLP/Opus-MT) models by the Language Technology Research Group at the University of Helsinki (CC-BY 4.0), converted for [CTranslate2](https://github.com/OpenNMT/CTranslate2) and downloaded from [Hugging Face](https://huggingface.co/manancode). Word forms and frequencies come from [wordfreq](https://github.com/rspeer/wordfreq) (data CC BY-SA 4.0) and [simplemma](https://github.com/adbar/simplemma) (MIT). The app bundles the [Inter](https://rsms.me/inter/) typeface (SIL Open Font License 1.1, see `src/immersion_app/gui/fonts/OFL.txt`). Language Immersion Tools isn't affiliated with Anki or AnkiConnect.

Please only use it with books and videos you have the right to use.
