# Immersion Tools for Android

Mine words from photos and books into Anki. The home page leads to both modes and to the book you read last.

## Photo

Photograph text in the language you are learning, tap a sentence to translate it, tap a word and add it to Anki.

1. Choose the language at the top, then take a photo with *Fast* or *Accurate*, or pick one from the gallery.
2. Tap a sentence, or drag across the exact words you want. Pinch to zoom; move the photo with two fingers or from an empty spot.
3. The text and its translation replace the photo. Tap a word to make the card about it, or hold a word and slide for a phrase. With no word selected the card holds the whole sentence. The pencils correct the text and the translations.
4. Press *Add*. The first time, allow access to AnkiDroid and choose a deck; the line under the button shows the deck and changes it. Words already added are underlined in green.
5. Tap the strip at the top, swipe it down or go back to return to the photo. The bar at the bottom of the photo reopens the sentence as you left it.

*Settings* has the deck, note type and fields for each language.

Text is read on the phone. Curved, tilted, sideways, blurred and dim pages are fine; fill the frame with the text and hold still. *Accurate* takes a few seconds. *Fast* (ML Kit) is instant but makes more mistakes. *Settings* has the choice for photos from the gallery.

## Read

Reads PDFs and EPUBs with their text fitted to the screen.

1. Press *Open a book* and choose a file. It is copied into the app and stays under *Books* with your place in it.
2. Swipe, or tap the side margins, to turn the page. Tap the top or bottom of the page for the contents list, search (capitals and accents don't matter), the place slider, the page number (press it to go to another page) and *Aa*: text size, font, line spacing, page colour and the book's language.
3. Tap a word to translate it. Drag the carets at its ends to take in more words, up to the end of the paragraph on this page. Scroll the page to read what is behind the translation, or swipe the translation down to close it.
4. *Translate sentence* translates the whole sentence, for a card about it; *Back to word* returns. *Edit* corrects the translation.
5. Press *Add to Anki*. The card has the whole sentence on the front and is tagged with the book's file name.

### Listen

1. Press ▶ in the corner of the page to start with the first sentence that begins on it, or tap a word and press *Start audio here* to start with its sentence. The word being said is highlighted and the pages turn by themselves.
2. Tap the page or the pause button to pause. *Translate sentence* translates the one you just heard, and you can tap words to translate and add them as usual; close the translation to get the listening panel back.
3. *Keep playing* goes on from the start of the interrupted sentence. *Start elsewhere* lets you tap another sentence, *Back to where I was* returns to the page from before you began, and *Stop here* stays. Speed, voice and a sleep timer are there too.

It goes on with the screen off, with controls on the lock screen. The voice is the phone's own, without a connection; install more in the phone's text-to-speech settings. Some voices don't tell which word they are at: then the whole sentence is highlighted, and the page turns at the next sentence.

The screen stays on while a book is open.

Scanned PDFs without text, and books with a password or DRM, can't be opened. Tables and formulas in PDFs may come out jumbled. Copies made by the desktop app's *Generate content* work too.

## Log immersion

The app keeps track of the time you spend in it, the pages you view, the words you translate and the cards you add. *Log immersion*, on the home page and in a book's top bar, writes this up for a note in your Obsidian vault.

1. The first time, press *Choose folder* and pick the folder of your vault on the phone.
2. Correct the text as you like. If there is also something from yesterday or in the other language, choose at the top; each is saved by itself.
3. Press *Save*. What is in the boxes is added to the note, and the next log starts from here. *Cancel* leaves everything to be logged later.

What counts:

- **Time** is all the time the app is on the screen, except visits of up to 10 seconds. It stops 2 minutes after the last touch, unless a book is being read aloud, and goes on with the next touch.
- **Pages** count after 8 seconds on the screen, so pages you skip don't. EPUBs have no fixed pages; theirs are estimates.
- **Listening** with the screen off is counted separately. It can be put together with reading, or left out.
- Only today and yesterday can be logged.

*Settings* has all of this, and for each language the note, the place in it and the text. The name of the note can have the date in it, such as `Daily/{date:yyyy-MM-dd}.md`; *Placeholders* lists what the text can contain.

With *Also add to a table*, each book also gets a row in a table of your choice, in any note. The app suggests what goes in each column by its name. It finds the table by the label or heading above it and its column names: if you change those, choose the table again. Listening can have another table.

Nothing else in a note is changed. Before each change the app keeps a copy of the note in its own files (the last 50). It doesn't sync the vault; Obsidian Sync, Git or similar does that.

## Translation

Translations come from Google Translate, so the words and sentences you translate are sent to Google. Without a connection, or when Google doesn't answer, ML Kit translates on the phone; its model (about 30 MB per language) is downloaded over Wi-Fi after the first translation, or when it is first needed.

Tapping a word also shows how common it is. All forms count together with their dictionary word. The lists are the desktop app's (`src/immersion_app/words`). Chinese is split into words with data from [jieba](https://github.com/fxsjy/jieba) (MIT) and [OpenCC](https://github.com/BYVoid/OpenCC) (Apache 2.0); `tools/chinese_data.py` makes it.

## Cards

Use the same deck, note type and fields as in the desktop app, and AnkiWeb sync brings the cards together. Cards from photos are tagged `source:camera`.

## Build

Needs JDK 21 and the Android SDK (`ANDROID_HOME`, or `sdk.dir` in `local.properties`). Android 8.0 or later on the phone.

```bash
cd android
./gradlew :core:test :app:testDebugUnitTest :app:lintDebug :app:assembleDebug
tools/install.sh
```

`tools/install.sh` builds the app and installs it on the phone over Wi-Fi or USB, keeping its data. To pair a phone once for Wi-Fi: turn on *Developer options > Wireless debugging*, tap *Pair device with pairing code*, and run `adb pair <IP>:<port> <code>`. With a VPN on, the phone may show the VPN's address there: use the IP address from its Wi-Fi network details instead, with the port and code shown.

The first build downloads the text recognition models (40 MB) to `android/models`.

The screen tests save pictures of every screen in `app/build/outputs/screens`.

Photos are read by the PaddleOCR models (Apache-2.0) with ONNX Runtime. `core/.../ocr` finds the lines, straightens each one along its curve, reads it and joins the lines into paragraphs. It has no Android code, so `PageReaderTest` runs the real models on a PC. To check a page that reads badly, add it there.

PDFs are read with MuPDF (AGPL-3.0) and EPUBs with jsoup (MIT). `core/.../book` turns both into the same list of paragraphs, and divides them into pages. To compare it with the desktop app on real books, see `real books` in `PdfTest`.

`core` holds the logic, without Android; `app` holds the screens, camera, ML Kit, AnkiDroid and the Obsidian vault.
