# Android feature backlog

Ideas for the app in `android/`, most useful first. From a review on 2026-12-26. Move an item to `CHANGELOG.md` when it is done.

## Do first

1. **Mark words that are already in Anki.** The desktop app highlights them; Android doesn't. The duplicate check compares the whole front of the card, so the same word in a new sentence isn't noticed.
2. **Accept shared content.** Take text, photos, PDFs and EPUBs from other apps' *Share* menu, and appear in the text-selection menu. This would also cover the desktop's Lookup Mode.
3. **Hear a word or sentence.** A speaker button in the translation panels, and optionally the audio on the card. `PhoneSpeaker` already gives the voice.
4. **Better word translations.** Words are translated without their sentence, so the meaning can be wrong. Show some alternatives, or a dictionary entry.
5. **A proper release build.** Only a debug APK of about 205 MB exists. Leave out 32-bit phones (about 50 MB), shrink the code, sign it, and add it to `.github/workflows/release.yml`.

## Reading

- Turn pages with the volume keys.
- Reopen the book after Android has closed the app; it now returns to the library.
- Bookmarks.
- A list of the words mined from each book.
- Covers in the library.
- Back up books and reading places. Backup is off, so a new phone starts empty.

## Listening

- A more natural voice (Piper through sherpa-onnx) behind the `Speaker` interface. Open questions: a clash with the ONNX Runtime used for photos, word timing, and a Japanese voice.
- Skip a sentence back or forward, also with the headphone buttons.

## Mining

- Put the photo on the card.
- Keep recent photos; closing one discards it.
- A separate field for the word.
- Furigana for Japanese.
- Keep cards for later when AnkiDroid isn't available.

## Later

- Totals and goals for the immersion time that is now logged to Obsidian, as on the desktop.
- Look at, and take back, the copies of notes that the app keeps before it changes them.
- Reading places shared with the desktop app.

## Not planned

- A video player: video on phones is mostly in streaming apps.

## Upkeep

- Run the Android CI job only when `android/` or `tests/fixtures/mining_parity.json` changes.
