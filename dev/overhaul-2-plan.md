# Overhaul 2: known words, Android, and the last main window clean-up

Consolidates sessions 11, 12, 14, 18 and 21 of `dev/cleanup_plan.md`. Sessions 16, 17, 19 and 20 are left out.

**Result:** open a book or a show and see how much of its vocabulary you already know, with a histogram of how common its words are in the language. The Android app gets easier to set up, more languages and the same word tools, and stays a beta.

**Order:** D1 → D2 → D3 → D4, then A1 → A2 → A3 → A4.

Every session follows *How every session works* in `dev/cleanup_plan.md`: tests, you try it, then merge into `dev`. One difference: all of it happens in one worktree, `~/code/lit-overhaul-2` (branch `overhaul-2`), so your own app keeps working from `dev` meanwhile. Size: M = one full session, L = may need splitting in two.

---

## Desktop

### D1. Finish splitting `main_window.py` (M, was 21) `main-window-split`
First, because D3 and D4 add to the window.
- Remove the hidden legacy widgets and the code that still updates them.
- Remove the `hasattr` guards (19 lines today) by building things in a fixed order.
- Move media player handling, popover placement and the Anki word snapshot into their controllers.
- Goal: under 900 lines (1,422 today), with no visible change. Compare screenshots of every mode before and after.
- **You test:** a normal session of reading, video, Lookup and Screen Miner. Nothing should look or act differently.

### D2. Word engine (L, was 18) `word-engine`
Core only, no new screens.
- **Counting:** read a whole EPUB, PDF, subtitle file, or folder of episodes. Split it with the app's own `tokenizer.py`.
- **Base forms:** *hablo* and *hablaron* count as *hablar*. Use `simplemma` for Spanish, French, Italian and English, and the existing splitter for Japanese. Chinese needs none.
- **How common a word is:** bundle ranked word lists for all six languages, made like Android's `word_ranks.py`.
- **Names and numbers:** leave out numbers. Set likely names apart, so they don't count as unknown words.
- **What counts as known:** tick any combination, saved per language:
  - words you made a card for
  - every word in the context sentences on your cards
  - the most common words of the language, up to a limit you pick: 500, 1,000, 1,500, 2,000, 3,000, 5,000 or your own number. No cards needed. Ranks come from the `wordfreq` lists, counted by base form
  - words you marked by hand, or imported from a text file
- **Which cards count:** all, reviewed at least once (default), or mature (interval of 21 days or more). You can choose several decks and which field holds the sentence.
- Words marked by hand always win: *known*, *learning* or *ignored*.
- Clean card text properly (HTML, cloze, sound tags), reusing the rules in `scripts/vocab_counter.py`.
- Known words go in the backup and export. Counts are only a cache.
- **You test:** check a list of 50 words from your own deck for wrong base forms or wrong states.

### D3. *Words in this book* page (L, was 18) `words-page`
Open it from the Tools menu, or from a book or show on the start page.

**Processing page**
- Named steps with real progress: *Reading the book (chapter 12 of 40)*, *Getting your cards from Anki*, *Finding base forms*, *Comparing*. Show time left only once it can be measured.
- *Cancel* always works. *Keep reading* leaves it running, with a small progress note and a message when it's done.
- Counting runs in a separate process, so the window stays smooth and a crash there can't close the app. The packaged Windows build needs its own self-test for this.
- Finished chapters and episodes are saved as it goes. Cancelling, closing or crashing means it carries on from there.
- One bad chapter or episode is skipped and named in the result. The rest still counts.
- Anki closed or not answering: use the last saved cards and give their date, or continue without cards. Offer *Try again*.
- A scanned PDF, an empty file or the wrong language gets a plain explanation, not a 0% result.
- Results are kept. Reopening is instant, and changing what counts as known only repeats the comparison.

**Results page**
- One headline for the whole book or show: "You know 71% of the words in this book (5,210 of 7,340)." Each different word counts once.
- The *Count as known* choices sit beside it and update the numbers at once.
- **Histogram** of how common the book's words are in the language: top 1,000, 1,000–2,000, 2,000–5,000, 5,000–10,000, 10,000–20,000 and rarer. Bars are split into known, learning and unknown. How often a word appears in the book isn't shown.
- Click a bar to list its words, with rank, an example sentence, and buttons to mark them.
- Unknown words are listed most common in the language first. Export any list as CSV.
- **You test:** your current book, a season of subtitles and a Japanese book. Close Anki halfway, cancel halfway, then reopen.

### D4. Known words while reading (M, was 18) `known-marks`
- You choose which words are highlighted on pages and subtitles:
  - all words from your cards: target words and context sentences
  - only the target words of your cards
  - words you marked by hand
  - new words, that are in none of these
  - nothing
- A separate filter hides highlights for common words: "Don't show words in the top 2,000", with the same choices of limit. It doesn't change what counts as known.
- Mark a word from the translation popover or with a shortcut. *Undo* works.
- Show the known percentage on the start page for books already counted. Never start counting by itself.
- **You test:** read a chapter, mark ten words, and check that highlights and percentage follow.

---

## Android

### A1. First run and reliability (M, was 11) `android-first-run`
- Guided setup: language, AnkiDroid permission, deck.
- Keep cards in a queue when AnkiDroid is unavailable, and send them later without duplicates.
- Reopen the book where it was after Android closes the app.
- Accept text, photos and books from other apps' *Share* menu.
- Show *Log immersion* only once it is switched on in Settings.
- **You test:** revoke the AnkiDroid permission, add a card, restore it; share an EPUB from Files.

### A2. More languages (L, was 12) `android-languages`
- Add French, Italian, Chinese and English to Spanish and Japanese, and a choice of language to translate into.
- Cover each language's word splitting, photo reading, voice and word ranks. Share test cases with the desktop through `mining_parity.json`.
- Hide what a language or phone lacks instead of showing errors.
- **You test:** one page, one photo and one audio passage in French.

### A3. Known words on Android (L, was 18) `android-known-words`
- The same marks and *Count as known* choices, read from AnkiDroid. First check that its interface gives card intervals; if not, leave out *mature* on the phone.
- The same percentage, histogram and processing page. Counting survives leaving the app and carries on after Android closes it.
- Import and export marked words as a file, to move them between desktop and phone. No automatic sync.
- Both apps must give the same counts for shared test texts.
- **You test:** the same book on both; the percentages should match when the cards and choices do.

### A4. Call it a beta (S) `android-beta`
No release build for now: you are the only user for the next few weeks.
- Rename the app from debug to *beta* wherever it shows: app name, version and file name.
- Keep the same app ID and signature, so it installs over the current one and keeps your books and settings.
- Signed release build, smaller APK, and backup and restore: later.

---

## Finish
- Update the guide, privacy page, help, `AGENTS.md` and `CHANGELOG.md` in each session.
- Desktop: test the Windows installer before the next release.

## Decisions (my default first)
1. **Counted as known at the start?** Card words and context sentence words, from cards reviewed at least once. Sentence words can overstate what you know, so the page says which choices are on.
2. **"Show" means?** A folder of subtitle files, counted together as one. Videos without subtitles need *Generate subtitles* first.
