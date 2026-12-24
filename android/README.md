# Photo Miner for Android

Photograph text in the language you are learning, tap a sentence to translate it, tap a word and add it to Anki.

## Use

1. Take a photo or choose one from the gallery. Pick Spanish or Japanese at the top.
2. Tap a sentence, or drag across the exact words you want. Pinch to zoom; move the photo with two fingers or from an empty spot.
3. Tap a word to focus the card on it, and hold another word to select a phrase. With no word selected the card holds the whole sentence. *Edit* fixes reading mistakes.
4. *Add to Anki*. The first time, allow access to AnkiDroid and choose a deck in *Settings*. Each language has its own deck, note type and fields.

Text is read and translated on the phone. The translation model (about 30 MB per language) is downloaded the first time.

Use the same deck, note type and fields as in the desktop app, and AnkiWeb sync brings the cards together. Photo Miner's cards are tagged `source:camera`.

## Build

Needs JDK 21 and the Android SDK (`ANDROID_HOME`, or `sdk.dir` in `local.properties`). Android 8.0 or later on the phone.

```bash
cd android
./gradlew :core:test :app:lintDebug :app:assembleDebug
adb install -r app/build/outputs/apk/debug/app-debug.apk
```

`core` holds the logic, without Android; `app` holds the screens, camera, ML Kit and AnkiDroid.
