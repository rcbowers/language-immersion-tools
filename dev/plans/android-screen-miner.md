# Plan: Floating Screen Miner on Android (approach 2A, screen capture)

Status: planned 2026-12-28, not started. **Netflix is the minimum: without it, this approach isn't built.** Trial S0 can run now. The rest waits for `android-video.md` and for `overhaul-2` session A1.

## Result
A small button floats over any app. Tap it and the subtitle on screen is read, the video pauses, and a panel shows the line with tappable words, the translation and *Add to Anki*.

**Limit:** some streaming apps block capture, which gives a black picture. The app says so and offers typing or pasting. It doesn't try to get around copy protection.

## Decisions
1. **Capture with MediaProjection**, Android's official screen capture. Android asks for consent at the start of each session.
2. **Ask for the entire screen**, not a single app. The subtitle area then always has the same coordinates. Our own button and panel are hidden for the moment of capture.
3. **Capture only on a tap.** Pictures stay in memory, are read on the phone and are then dropped. Only the text goes to the translator, as in the other modes.
4. **Capture first, pause second.** Pausing usually brings up the player's controls, which would cover the subtitle.
5. **Fast reading (ML Kit) first**, *Accurate* as a retry button.
6. **Cards use the source `screen`**, giving the tag `source:screen` as on the desktop.

## Steps

### S0. Netflix trial on your Pixel 10 (go or no-go)
A throwaway app on its own branch, with its own app ID, so your real app and data aren't touched. It has only a floating button that captures one frame and shows it.

Try VLC first, to prove the trial app works, then **Netflix**. Disney+, Prime Video and Hulu are also installed; try them for information, but they don't decide anything. Use normal playback in landscape, with two different titles, and note:
- Is the picture visible, or black? Are the subtitles visible?
- Does the floating button stay on screen, or does the app hide it?
- Does a pause key pause the video, and what covers the subtitle then?
- Does the app report its position? Read with `adb shell dumpsys media_session`, so no extra permission is needed.
- How long from tap to text?

**Then decide:**
- **Netflix subtitles readable, even over a black picture:** go on with S1. Only the text is needed.
- **Subtitles black, but Netflix reports its position:** don't build 2A. Plan 2C instead: floating subtitles from your own `.srt`, following Netflix's position. S1 and S4 to S8 stay mostly the same; S2 and S3 are replaced by the subtitle code from the video plan. You would need a `.srt` that matches Netflix's version of the title.
- **Neither, or Netflix hides floating windows:** a floating miner for Netflix isn't possible this way. Stop, and mine from local videos.

**Expect this could fail.** Netflix protects its video, and I found no reliable source on whether its subtitles are protected too. That is why nothing else is built before the trial.

### S1. Share the app's services outside the main screen
Today `MinerViewModel` creates `PhoneServices` and `ImmersionModel`, and closes the services when the screen is destroyed. The floating miner must keep working then.
- Add an `Application` class that holds one `Shared` object: services, settings and the immersion model.
- The main screen and the floating session each hold it while active. The text recognition models are released when neither does.
- **There must be only one `ImmersionModel`.** Two would overwrite each other's activity file and lose time.
- Closing the main screen still stops *Listen*, as now.
- `MinerViewModel` keeps its constructor parameters, so existing tests still pass fakes.
- No visible change. **Tests:** screen destroyed while a session runs; both closed; screen reopened.

### S2. `ScreenSession` in `android/core`
- States: idle, capturing, reading, showing a line, nothing found, black picture, capture ended, failed.
- Holds the `MiningSession` and follows the desktop's `ScreenMinerController`.
- `CaptureArea`: the subtitle area as fractions of the screen, saved separately for portrait and landscape. Default: the bottom third. Turn it into pixels here, with cutouts and rotation, so it can be tested.
- `looksBlack(pixels)`: says a picture is probably blocked only when no text was found and the whole frame is black. A subtitle over a black picture must pass, since that may be all Netflix shows.
- A new tap cancels the old reading. A late result never replaces a newer line.
- **Tests:** each state, area in both orientations, black and dark pictures, double taps.

### S3. Capture service
- `ScreenMinerService`, a foreground service of type `mediaProjection`, with the matching permissions in the manifest and a notification with *Stop*.
- Start order matters: consent in the main screen, then the service in the foreground, then the projection, then one virtual display for the whole session.
- Between taps, detach the display's surface so it uses little power. Attach it for a capture, wait for a fresh frame, then detach.
- On rotation, resize the same virtual display. Creating a second one needs new consent.
- When Android ends the session (locked screen, *Stop* in the status bar, another capture), the button turns grey. Tapping it opens the app to start again. Typing still works.
- Never restart by itself after Android closes the app.

### S4. Floating button and panel
- Overlay windows drawn with Compose from the service. They need their own lifecycle, saved state and back handling, which a normal screen provides by itself.
- **Button:** drag it; it snaps to an edge and fades when unused. Tap: capture. Hold: *Type or paste*, *Set the subtitle area*, *Language*, *Open the app*, *Stop*.
- **Panel:** opens away from the subtitle: at the side in landscape, at the bottom in portrait. It shows the line, translation, *Add to Anki*, *Fix the text*, *Read again accurately* and close.
- Reuse `TappableLine` and `TranslationPanel` as changed in the video plan. Menus and `DeckDialog` open windows that don't work from a service, so draw the menu inside our own window and choose the deck in the app before starting.
- The windows take keyboard focus only while text is edited. Otherwise the video app would leave full screen.
- **Set the subtitle area:** freeze a capture and drag a box, as on the desktop.

### S5. Pausing and resuming
- After the capture, send the media pause key. If nothing pauses, ask for audio focus, which makes most players pause.
- Send play when the panel closes, only if we paused it and it hasn't been started again meanwhile.
- A setting turns this off.
- Check whether sound is playing before and after, so we never start something the user had paused.

### S6. Setup and permissions
A *Screen Miner* entry on the home page opens a short checklist. Each item says why it is needed and has one button:
1. Show over other apps (Android's settings page).
2. AnkiDroid access and a deck for the language.
3. Notifications, for the *Stop* button. Optional.
4. *Start*: Android's capture consent, then the button appears and you switch to the video app.

Errors that need the app, such as a lost Anki permission, show *Open the app* in the panel.

### S7. Immersion log
- One material, "Screen Miner", because the app doesn't know which app is in front.
- Today the tracker counts time outside the app only for *Listen*, and as listening. Add a floating session that counts as normal time: while sound is playing, or until the idle limit after the last touch.
- Don't count twice when the main app is opened during a session.
- **Tests:** playing, paused, idle, session ended by Android, main app opened halfway, midnight.

### S8. Finish
- `docs/privacy.md` (what is captured, when, and that no picture is kept), `CHANGELOG.md`, `android/README.md` with the list of apps that work, `AGENTS.md`, `docs/architecture_design_readme.md`.
- Run `./gradlew :core:test :app:testDebugUnitTest :app:lintDebug :app:assembleDebug`, then `android/tools/install.sh`.
- Capture and overlays can't be proven by these tests, so the phone test below is part of being done.

## You test
1. Mine five words from a Netflix episode without leaving it, then try the other apps that passed the trial.
2. Lock the phone mid-session, unlock, start again.
3. Rotate with the panel open. Drag the button to each edge.
4. Fix a misread line with the keyboard, then check the video is still full screen.
5. Open an app that blocks capture: the message must be clear, and typing must work.
6. Check battery use and heat after a full episode.

**Done when** a word goes from screen to Anki in a few taps, and stopping leaves no button, notification or capture sign behind.

## Risks
- **Netflix blocking capture** is the biggest one, so S0 comes before any real work.
- **Tapping too late:** the line may be gone. If S0 shows this is common, keep the subtitle area of the last few seconds in memory and offer *Previous line*. That means capturing all the time, so it costs battery; decide after the trial.
- **Apps may hide floating windows**, which Android allows. Nothing can be done there except 2C or typing.
- **White subtitles on bright scenes** can be misread. Collect such frames from apps that allow capture and test both readers on them.
- **Android updates** tighten capture rules regularly. Your phone has Android 17; test there first and on older versions in the emulator.
- **Other work:** S1 changes the same files as `overhaul-2` session A1, which is still to come. Start S1 only after A1 and the video plan are merged into `dev`.

## Later
Floating subtitles from your own `.srt` (2C), reading each new line by itself, a Quick Settings tile, naming the app or show in the log.
