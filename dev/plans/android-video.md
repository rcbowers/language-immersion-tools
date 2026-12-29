# Plan: Video mode on Android (approach 1A, Media3)

Status: planned 2026-12-28, not started. The screens come before those of `android-screen-miner.md`.

**Order around `overhaul-2`** (running now; D1 to D3 are done and Android isn't touched yet): V0 to V3 add new files only and can start now. V4 to V7 change the home screen, `Services` and the models, so they wait until session A1 is merged into `dev`.

## Result
Open a local video and its `.srt`, watch with subtitles whose words can be tapped, and add cards to AnkiDroid. The app remembers the video, the subtitles and the place.

**Any video should work**, not only files prepared for the app. So the player is chosen by a format test (V0), not by assumption.

**Expected player:** Media3, Google's player library, plus an FFmpeg sound decoder for AC3 and DTS, which phones often lack. libVLC plays more formats, but makes the app larger. It replaces Media3 if V0 shows too many gaps.

## Decisions
1. **Draw our own subtitles.** Media3 plays only picture and sound. The line on screen comes from our parser, so its words can be tapped.
2. **Don't copy the video.** Books are copied into the app, but videos are too big. Keep the file's address with a lasting read permission. The small subtitle file is copied, so it is always there.
3. **The card holds the subtitle line on screen**, as on the desktop. *Translate sentence* means that whole line.
4. **Leaving the app pauses the video.** No background play or picture-in-picture.
5. **Spanish and Japanese only**, like the rest of the Android app today.

## What we reuse
- `MiningSession.openWords()`: takes words already split, translates the selection, and leaves the line alone until asked. `selectWhole()` translates the line.
- `TranslationPanel` for the translation and *Add to Anki*.
- `TappableLine` in `TextPage.kt` (tap a word; hold and slide for a phrase). It is private today.
- `ImmersionModel.play()`: while the app is on screen it counts playing time without needing touches.
- `cardTags(source)`: passing the file name gives the same kind of tag as books.

## Steps

### V0. Format test (decides the player)
- Make short clips with `ffmpeg` on the laptop, plus a few of your real files:
  - Picture: H.264, 10-bit H.264 (common in anime), HEVC, 10-bit HEVC, VP9, AV1, old DivX/Xvid.
  - Sound: AAC, MP3, Opus, FLAC, AC3, E-AC3, DTS, TrueHD.
  - Files: MP4, MKV, WebM, AVI, MOV, TS.
- Play them on the Pixel 10 in a throwaway app with its own app ID: Media3 alone, Media3 with FFmpeg sound, and libVLC. Note picture, sound, seeking and app size.
- FFmpeg sound: check Jellyfin's ready-made decoder first. It is GPLv3, like this project. The newest version I found was 1.9.0+1, so check that it fits our Media3 version, or build Media3's own FFmpeg module.
- **Choose Media3 with FFmpeg sound** if only rare old formats fail. **Choose libVLC** if common ones do, such as 10-bit H.264.
- `VideoPlayer` (V2) hides the choice from the rest of the app, so nothing else in this plan changes.

### V1. Subtitles in `android/core`
New package `core/.../video`.
- `Subtitles.kt`, ported from `media/subtitle_parser.py`:
  - `decodeSubtitles(bytes)`: Unicode with or without a mark, then old Japanese encodings, then Windows-1252. The Chinese encodings wait until the Android app has Chinese.
  - `parseSubtitles(text)`: SRT blocks, bad blocks skipped, tags removed, HTML entities decoded (jsoup is already there), lines sorted by start.
  - `Subtitles.at(ms)` and `neighbour(ms, step)`, with the desktop's rules for overlaps and gaps.
- WebVTT comes along because the desktop reads it with the same code. ASS/SSA is left for later.
- Add `subtitles` cases to `tests/fixtures/mining_parity.json` (bytes as base64, expected lines and times). Both test suites read them, and CI already watches that file.
- **Tests:** each encoding, overlapping lines, gaps, broken blocks, empty file, first and last line.

### V2. `VideoSession` in `android/core`
- `VideoPlayer` interface, like `Speaker` for listening: `open`, `play`, `pause`, `seekTo`, `position`, `duration`, `setSpeed`, `release`, plus a state flow (loading, playing, paused, ended, failed).
- `VideoSession` holds the subtitles, the offset, the current line and its tokens, and a `MiningSession`.
- While playing, read the position about every 50 ms and change the state only when the line changes.
- **Pause rules, from the desktop's `VideoController`:**
  - Picking a word pauses a playing video. Closing the panel resumes it.
  - If the video was already paused, closing leaves it paused.
  - Picking another word while the panel is open keeps the promise to resume.
  - Play or pause by hand cancels that promise.
- While the panel is open, the line stays put.
- Previous, next and replay line use the subtitle times plus the offset, with the desktop's small tolerance after a seek.
- **Tests** with a fake player and clock: every pause rule, offset in both directions, seeking into a gap, Japanese words, a late translation for an old line.

### V3. Video library
- `VideoInfo`: id, title, file name, video address, language, position, duration, offset, last opened.
- `VideoLibrary` in core saves one folder per video under `files/videos`, the way `Library` does for books: properties file, written to `.part` first. The subtitle copy sits beside it.
- Removing a video from the list deletes only our data and gives back the read permission. It never deletes the video.
- If the file was moved or access is gone, say so and offer *Find the video again*, keeping place and offset.
- Some apps don't grant lasting access. Then play it now and say it must be opened again next time.
- **Tests:** save and load, unfinished folders, missing file, replaced address.

### V4. Player and model in `android/app`
- Add the player chosen in V0. For Media3: `androidx.media3:media3-exoplayer` and `media3-ui-compose` (1.11.1 was current in the search on 2026-12-28; check again) and the FFmpeg sound decoder.
- `PhoneVideoPlayer` wraps it: audio focus on, pause when headphones are unplugged, subtitle tracks off.
- Add `openPlayer()` to `Services`, and a `FakeVideoPlayer` for tests.
- `VideoModel`, a sibling of `ReaderModel`, owns the library, player and session. `MinerViewModel` creates it, so it survives rotation.
- Save the place every few seconds, on pause and on leaving.
- Pause *Listen* when a video opens, so two voices never play together.
- Errors in plain words: format this phone can't play, sound format not supported, file missing. A video whose sound can't be decoded must say so, not play silently.

### V5. Screens
- **Home:** a *Video* entry. *Continue* shows whichever was used last, book or video.
- **Video list:** like *Books*, with *Open a video*. After the video, ask for subtitles; *Skip* is allowed and they can be added later. The subtitle picker accepts any file type, because many file apps don't recognise `.srt`, and the parser decides.
- **Player:**
  - Subtitles sit below the picture in portrait and over its lower part in landscape, on a dark backing.
  - Tap a word to translate; hold and slide for a phrase; tap the picture to show or hide the controls.
  - Controls: play/pause, seek bar, previous/replay/next line, speed (0.5 to 1.5), offset ±0.5 s, subtitle size, audio track when there are several, change subtitles, language.
  - In landscape the translation panel opens at the side, so the line stays visible.
  - Full screen hides the system bars; the screen stays on while playing.
- Move `TappableLine` to its own file, with text size and colours as parameters. Give `TranslationPanel` an optional *Start audio here* and a side layout. The photo and book screens must look unchanged.
- New menus and dialogs use `Modifier.noticeTouches()`.
- **Tests:** `VideoScreensTest` on fakes, with pictures in portrait, landscape, panel open, no subtitles, missing file, Japanese.

### V6. Immersion log
- Material id `video:<id>`, title from the file name, never shortened.
- Call `play()` with the video's place while it plays, and with null when it pauses or the app is hidden. Pause before reporting the app as hidden, or time is counted as listening with the screen off.
- A video then appears on the *Material* line with its minutes and no pages. Change the wording "A book's title" to "A book's or video's title".
- **Tests:** a video longer than the idle limit without touches counts in full; paused time stops at the limit; nothing counts after leaving.

### V7. Finish
- `CHANGELOG.md`, `android/README.md`, `AGENTS.md`, `docs/architecture_design_readme.md` (new core package), `docs/privacy.md` (which files the app keeps access to), and the licence notices of the player and FFmpeg.
- Run `./gradlew :core:test :app:testDebugUnitTest :app:lintDebug :app:assembleDebug`, then `android/tools/install.sh`.

## You test
1. One of your usual videos with its `.srt`, in portrait and landscape. Mine three words and a phrase, and check the cards.
2. Rotate, lock the phone, switch apps, then swipe the app away and reopen: same place, same offset.
3. A subtitle file that is half a second off, and one with old accents encoding.
4. Unplug headphones and take a call while it plays.
5. Move the video file, then open it from the list.

**Done when** a whole episode can be watched and mined without touching another app, and photo and book modes look as before.

## Risks
- **Formats:** with Media3 the picture depends on the phone's own decoders, so another phone may play less than yours. V0 shows what yours can do. No player handles every file, so the messages in V4 matter.
- **Files in the cloud:** seeking can be slow or fail. Recommend a file on the phone.
- **Other work:** use a separate worktree and branch `android-video` from `dev`. Take in `dev` after A1 is merged and before V4. Session A2 (more languages) adds cases to the same `mining_parity.json`, so expect a small merge there.

## Later
ASS subtitles, finding the matching subtitle by itself, subtitles inside the video file, generated subtitles, picture-in-picture, sound or a picture on the card.
