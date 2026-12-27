# Making Language Immersion Tools usable by other people

## Verdict

The mining loop works well for you: 964 desktop tests pass, and the Android screens look clean and consistent. A stranger would get stuck, though. Errors are hidden, setup needs prior Anki knowledge, Japanese and Chinese barely work in two of the four desktop modes, and the only public download is 21 commits old.

**Recommended order:** fix what breaks (P0), watch 3 people use it, make it understandable (P1), release it (P2), then add features (P3).

How I checked: I ran the desktop app with an empty profile, read the main code paths, ran the desktop tests, and looked at saved Android screenshots (some predate *Log immersion*). I did not use the Windows installer, macOS or a phone.
Labels: **[seen]** = reproduced or visible on screen; **[code]** = found by reading, so the session should reproduce it first.

## What I found, worst first

**Bugs and dead ends**
- A failed translation shows nothing. The popover closes and the message goes to a label that is never displayed. All other status messages go there too. [seen]
- Japanese and Chinese: a whole unspaced run of text counts as one "word" in Reading and Video. Only Screen Miner splits words. The README says both are supported. [seen]
- Fresh install with Anki open: the default deck isn't created, the reader says "Anki: Not connected" though it is, and the checklist text explaining it is cut off. [seen] Cards then go to the queue. [code]
- The popover's *Edit* button does nothing. [code]
- Subtitles that aren't UTF-8 fail to load, and `<i>` tags show up as words. [seen] Only `.srt` can be chosen. [code]
- Clicking a subtitle word doesn't pause the video, so the translation vanishes with the next line. [code]
- *Generate subtitles* closes its own progress window, and overwrites an existing `.srt` with the video's name without asking. [code]
- If the settings file can't be read, the app starts with defaults and later saves over it, losing history. Nothing prevents two copies of the app overwriting each other. [code]

**Setup and platforms**
- The installer has online translation only. Pre-translation then asks Google for every word on a page separately, which invites the rate limiting the README warns about. [code]
- Screen Miner's hotkeys only work on Linux/X11. On Windows, missing OCR would tell people to run `sudo apt install`. [code]
- Windows CI fails on `master`; PR #6 fixes it (Windows and Ubuntu now pass there; Android was still running when I looked).
- Android exists only as a 205 MB debug build, supports only Spanish and Japanese, and translates only into English. [seen/code]

**Hard to find or understand**
- The launcher shows five equal blue buttons. "Watch in another application" and "Read outside the app" don't tell you they are Screen Miner and Lookup. [seen]
- Lookup shows every control before you've typed a word, including "◂ start / end ▸" and two similar pairs of previous/next buttons. [seen]
- The hint line in the reader is cut off at 1366 px, and there is no in-app help or full shortcut list. [seen/code]
- Terms like "MarianMT", "Process Queue", "Mining support" and "AnkiConnect URL" are shown to beginners. [seen]
- The empty queue window is a blank box, and queued cards can't be edited or deleted. [seen]

**Too fixed to your setup**
- Desktop has one deck for all languages; Android already has one per language.
- Cards have two fields only: no separate word, source, audio or image field.
- Desktop EPUBs have a fixed page and font size. A contents list widget exists but isn't connected.
- Shortcuts can't be changed, and playback speed isn't remembered.
- *Log immersion* needs an Obsidian vault, yet sits on everyone's Android home page.
- No screen-reader names on desktop controls, and no translated interface on either app.

## How every session works

1. Start from an up-to-date `dev`: `git worktree add ../lit-<name> -b <name> dev`. One session, one worktree, one branch.
2. The agent reproduces each bug with a failing test first. Logic it touches in `main_window.py` moves to a service or controller before features are added, as `AGENTS.md` requires.
3. The agent runs the full tests, looks at screenshots, and updates `CHANGELOG.md`.
4. **You test.** Desktop: run it from the worktree with a *copy* of your data folder. Android: `android/tools/install.sh` keeps your books and settings.
5. After your OK: merge the latest `dev`, rerun tests, merge into `dev`, push, remove the worktree.
6. At most two sessions at once: one desktop, one Android. Desktop sessions share `main_window.py`, so run those one at a time.

Size: S = one sitting, M = one full session, L = may need splitting in two.

---

## P0: stop it failing for a new user

### Session 0. Groundwork (S) `groundwork`
- Commit the pending `AGENTS.md` edit, merge PR #6, and delete merged branches after you confirm the list.
- Run CI on pushes to `dev`, and Android CI only when its files change.
- Add `scripts/try_worktree.sh`: sets up the environment, copies your data folder, starts the app. Add a `--fresh` option for an empty profile.
- **You test:** both options start, and your real data is unchanged.

### Session 1. Say what is happening (M) `visible-feedback`
- Move status messages into a core state manager with a visible message area in every mode.
- Failed translation: keep the popover open with a plain reason and *Retry*.
- Make *Edit* work: change the translation and the sentence before adding.
- Shorten the "Added" toast to word, translation and deck. Drop the note ID.
- **You test:** turn off Wi-Fi with offline translation unavailable, click a word, reconnect, retry; edit a card and add it.

### Session 2. Anki that sets itself up (M) `anki-first-run`
- Separate states: Anki closed, add-on missing, deck missing, ready. Each has one button that fixes it.
- Offer to create the default deck. Never say "not connected" when only the deck is missing.
- Send queued cards automatically when Anki returns, with a setting to turn that off.
- Queue window: edit, delete, retry, the reason each card failed, and a useful empty state.
- *Undo* on the toast removes the card just added.
- **You test:** `--fresh` with Anki closed, then open, then with the deck deleted.

### Session 3. Never lose data (S) `data-safety`
- Keep rolling backups of the settings file. If it is unreadable, set it aside, restore the newest backup and say so.
- Opening the app twice brings the first window forward.
- Ask before replacing a subtitle file.
- *Export backup* and *Restore backup* in Settings.
- **You test:** damage the copied settings file and start the app.

### Session 4. Video that behaves as expected (M) `video-basics`
- Pause on word click (setting, on by default); resume when the translation closes.
- Read common encodings, plus `.vtt` and `.ass`; strip formatting tags.
- Remember speed and volume. Previous/next subtitle keys. Esc leaves fullscreen.
- Real progress and *Cancel* for generated subtitles. Hide the option, with an explanation, when Whisper isn't installed.
- **You test:** a real episode with a non-UTF-8 subtitle file.

### Session 5. Japanese and Chinese in Reading and Video (L) `cjk-words`
- Use the existing tokenizer in both modes, and add a real Chinese word splitter (today it splits by character).
- Map words back to positions on the PDF/EPUB page for clicks, highlights and phrases.
- Include the word splitters in the normal install and the installer.
- Until this ships, mark both languages "experimental" in the README.
- **You test:** a Japanese EPUB, PDF and subtitle file.

### Session 6. Dependable translation (L) `translation-setup`
- Limit pre-translation when online: batch it, slow down on errors, and skip words already known.
- Download an offline language pack from inside the app, without PyTorch. Needs pre-converted models hosted somewhere; check their licences first.
- Settings: *Automatic / Offline only / Online only*, and an optional DeepL key as an official alternative to unofficial Google access.
- Tell people once, clearly, when text is sent to Google.
- **You test:** a fresh profile offline, then 20 quick page turns online.

### Checkpoint A. Watch three people
- Pick a Spanish learner who uses Anki, one who doesn't, and a Japanese learner. Give each a build and one task: "make a card from this book."
- Say nothing; note where they stop. Their problems outrank my P1 order below.

---

## P1: make it easy to understand

### Session 7. First run and launcher (M) `first-run`
- Short setup: languages, Anki (can be skipped), translation. Then open a bundled public-domain sample and make a first card.
- Launcher: *Continue* first, then four cards with icon, name and one-line description, using the same names as the *Mode* menu.
- Move *Space out sentences* to a Tools menu. Drag and drop files to open them.
- **You test:** time yourself from `--fresh` to a first card. Goal: under 3 minutes with Anki installed.

### Session 8. Settings and language profiles (L) `settings-profiles`
- Pages: General, Languages, Anki, Translation, Reading, Video, Screen Miner, Shortcuts, Data. Technical options go under *Advanced*.
- Each language gets its own deck, note type, fields and tags, as on Android. Switch language from the top bar.
- Shortcuts can be changed, with conflict warnings. Keep the settings CLI in step.
- **You test:** your existing settings carry over; switch Spanish ↔ Japanese and add a card in each.

### Session 9. A comfortable desktop reader (L) `reader-comfort`
- EPUB text size, font, spacing and width. Saved places and completed pages must survive the change.
- Connect the contents list, add bookmarks, and handle password-protected PDFs clearly.
- Fold the floating *Shortcuts* panel into the bars and fix the cut-off hint at small sizes.
- **You test:** your current book opens at the right place; try a 1366×768 window.

### Session 10. Help and simpler wording (M) `help-and-lookup`
- `F1` or *?* opens a searchable shortcut and gesture list for the current mode.
- Lookup starts as one box. Context controls appear only once there is a match.
- Replace jargon everywhere, explain "Learning" highlights, and tidy the Activity window's boxed labels and empty space.
- Add control names for screen readers, visible focus and keyboard-only use.
- **You test:** use every mode without the mouse.

### Session 11. Android first run and reliability (M) `android-first-run`
- Guided setup: language, AnkiDroid permission, deck.
- Queue cards when AnkiDroid is unavailable. Reopen the book after Android closes the app.
- Accept text, photos and books from other apps' *Share* menu.
- Show *Log immersion* only once it is switched on in Settings.
- **You test on your phone:** revoke the AnkiDroid permission, add a card, restore it; share an EPUB from Files.

### Session 12. More languages on Android (L) `android-languages`
- Add French, Italian, Chinese and English, plus a choice of language to translate into. Match the desktop list.
- Hide what a language lacks (word frequency, a voice) instead of showing errors.
- **You test on your phone:** one page, photo and audio passage in French.

---

## P2: release it

### Session 13. Windows support for Screen Miner (L) `windows-screen-miner`
- Add Windows global hotkeys and include OCR in the installer. Where it can't work (Wayland, macOS for now), say so on the launcher.
- **You test:** on a Windows computer, over a streaming app.

### Session 14. Android release build (M) `android-release`
- Signed, shrunk, arm64-only build made by CI. Add backup and restore for books and places.
- Your phone's debug build has a different signature, so moving to the release build means uninstalling. Build the backup first.
- **You test on your phone:** back up, install the release build, restore.

### Session 15. Version 0.10 (M) `release-0.10`
- README: what it is, one short GIF, download, first card. Move developer material and CLI tools to `docs/`.
- Add a privacy page, *Report a problem* with logs that leave out your reading text, and an update notice.
- Test the installer on a clean Windows machine. Then merge `dev` into `master` and tag it.
- **You test:** install it as a stranger would, from the GitHub page only.

### Checkpoint B
- Share it with one small language-learning community. Fix what they report before starting P3.

---

## P3: features that make it worth switching to

- **Session 16. Richer cards (L)** `rich-cards`: map word, sentence, translation, source, audio and image to any note field; video screenshot and audio clip; card preview.
- **Session 17. Better meanings (L)** `dictionary`: dictionary entries, base forms, several senses, pronunciation audio, furigana.
- **Session 18. Known words (L)** `known-words`: new / learning / known / ignored, matched by base form; import from Anki; "you know 94% of this book". Then the same marks on Android.
- **Session 19. Batch mining (M)** `batch-mine`: bring `auto_miner.py` into the app, replacing the terminal tool.
- **Session 20. Progress and goals (M)** `goals`: charts, goals and CSV export on desktop; totals on Android without needing Obsidian.
- **Session 21. Finish splitting `main_window.py` (M)** `main-window-split`: remove the hidden legacy widgets and the 23 `hasattr` guards. No visible change.
- **Later:** interface translations, macOS build, syncing places between phone and desktop, LLM (MCP) support.

## Decisions I need from you (my default first)

1. **Who is it for?** People who already use Anki, or are willing to install it. The alternative, built-in flashcards, is a much bigger project.
2. **First platforms?** Windows and Android. Linux stays source-only; macOS waits.
3. **Android distribution?** APK on GitHub first; Google Play after Checkpoint B.
4. **Obsidian logging?** Keep it, off by default.
5. **Three testers?** Name them now, so Checkpoint A isn't skipped.

**Start with:** Session 0, then 1 and 2. Those three remove most of the "nothing happened" moments.
