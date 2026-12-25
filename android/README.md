# Photo Miner for Android

Photograph text in the language you are learning, tap a sentence to translate it, tap a word and add it to Anki.

## Use

1. Choose the language at the top, then take a photo with *Fast* or *Accurate*, or pick one from the gallery.
2. Tap a sentence, or drag across the exact words you want. Pinch to zoom; move the photo with two fingers or from an empty spot.
3. The text and its translation replace the photo. Tap a word to make the card about it, or hold a word and slide for a phrase. With no word selected the card holds the whole sentence. The pencils correct the text and the translations.
4. Press *Add*. The first time, allow access to AnkiDroid and choose a deck; the line under the button shows the deck and changes it. Words already added are underlined in green.
5. Tap the strip at the top, swipe it down or go back to return to the photo. The bar at the bottom of the photo reopens the sentence as you left it.

*Settings* has the deck, note type and fields for each language.

Text is read and translated on the phone. Curved, tilted, sideways, blurred and dim pages are fine; fill the frame with the text and hold still. *Accurate* takes a few seconds. *Fast* (ML Kit) is instant but makes more mistakes. *Settings* has the choice for photos from the gallery. The translation model (about 30 MB per language) is downloaded the first time.

Use the same deck, note type and fields as in the desktop app, and AnkiWeb sync brings the cards together. Photo Miner's cards are tagged `source:camera`.

## Build

Needs JDK 21 and the Android SDK (`ANDROID_HOME`, or `sdk.dir` in `local.properties`). Android 8.0 or later on the phone.

```bash
cd android
./gradlew :core:test :app:testDebugUnitTest :app:lintDebug :app:assembleDebug
adb install -r app/build/outputs/apk/debug/app-debug.apk
```

The first build downloads the text recognition models (40 MB) to `android/models`.

The screen tests save pictures of every screen in `app/build/outputs/screens`.

Photos are read by the PaddleOCR models (Apache-2.0) with ONNX Runtime. `core/.../ocr` finds the lines, straightens each one along its curve, reads it and joins the lines into paragraphs. It has no Android code, so `PageReaderTest` runs the real models on a PC. To check a page that reads badly, add it there.

`core` holds the logic, without Android; `app` holds the screens, camera, ML Kit and AnkiDroid.
