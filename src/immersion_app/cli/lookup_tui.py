"""Textual (full-screen, colour) front end for Lookup Mode.

Presentation only: all lookup logic lives in ``LookupService``. The app takes its
collaborators as constructor arguments so it can be tested headlessly.

Phases: ``source`` (ask for a source) -> ``word`` (type a word) -> ``review``
(choose occurrence / context, Enter adds) -> back to ``word``. ``edit`` is a
sub-phase of review for the translation. ``browse`` (Shift+Up/Down after a
sentence translation) steps through the source sentence by sentence for reference;
Esc returns to ``word``. ``page`` (P in review or browse, PDF/EPUB sources) shows
the whole page of the match beside its translation, in two columns; Esc returns to
where it was opened. Ctrl+X goes back to ``source`` from anywhere. ``busy``
blocks input during work; Esc cancels a word lookup in progress.

Esc in ``word`` clears the entry when pressed twice. In ``review``, Esc first
cancels a pending word translation (the card stays; E types one), then skips the word.
A lookup opens on the match nearest the last card made (or sentence browsed). A
word with no match lists near spellings from the source; 1-9 looks one up.

Every lookup translates the word and then the context sentence (reference only),
and the sentence is translated again whenever the match or its window changes.
Translation never blocks the screen: the card (or browsed sentence, or page) is
drawn as soon as the text is known, and translations fill in from a background
worker. Results that arrive after the user has moved on are dropped.
"""

from __future__ import annotations

import threading
import time
from typing import Callable, Sequence

from rich.text import Text
from textual import work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import Footer, Input, Label, Static

from immersion_app.core.lookup_recent import format_recent_sources, resolve_source_choice
from immersion_app.core.lookup_service import LookupCard, LookupResult, LookupService, SourceInfo

CONTEXT_ACTIONS = {"start_backward", "start_forward", "end_backward", "end_forward"}
# Actions this app gates by phase in ``check_action``; anything else (quit, etc.) is always allowed.
PHASED_ACTIONS = {
    "add", "lookup_sentence", "translate_sentence", "escape", "edit",
    "occurrence", "context", "browse", "change_source", "suggest", "translate_page",
}
DOUBLE_ESCAPE_SECONDS = 1.0  # a second Esc within this clears the word entry


def render_front(candidate, bounds: tuple[int, int], word: str = "") -> Text:
    """Card front: dim neighbouring words, the chosen context, the match as bold red [word]."""
    if candidate is None:
        return Text(f"[{word}]", style="bold red")
    parts = LookupService.front_parts(candidate, bounds)
    text = Text()
    if parts["before"]:
        text.append(parts["before"] + " ", style="dim")
    text.append(parts["pre"])
    if parts["match"]:
        text.append(f"[{parts['match']}]", style="bold red")
    text.append(parts["post"])
    if parts["after"]:
        text.append(" " + parts["after"], style="dim")
    return text


class LookupApp(App):
    TITLE = "Lookup Mode"
    CSS = """
    #status { height: 1; padding: 0 1; background: $boost; color: $text-muted; }
    #prompt { padding: 1 1 0 1; text-style: bold; }
    #entry { margin: 0 1; }
    #card { margin: 1 1 0 1; height: auto; }
    #warning { color: $warning; height: auto; }
    .box { border: round $primary; padding: 0 1; height: auto; margin-top: 1; }
    #front { border-title-color: $primary; }
    #sentence { border-title-color: $accent; color: $text-muted; }
    #back { border-title-color: $success; }
    #where { color: $text-muted; margin-top: 1; }
    #message { margin: 1 1 0 1; height: auto; }
    #page { margin: 1 1 0 1; border: round $primary; border-title-color: $primary; padding: 0 1; }
    .page-row { height: auto; margin-bottom: 1; }
    .page-row Static { width: 1fr; height: auto; }
    .page-source { padding-right: 2; }
    .page-translation { color: $text-muted; }
    .page-row.current .page-source { text-style: bold; color: $accent; }
    """
    BINDINGS = [
        Binding("enter", "add", "Create card"),
        Binding("shift+enter", "lookup_sentence", "Look up", show=False),  # same as Enter now
        Binding("t", "translate_sentence", "Translate sentence again", show=False),
        Binding("p", "translate_page", "Translate page"),
        Binding("escape", "escape", "Cancel / skip"),
        Binding("e", "edit", "Edit translation"),
        Binding("left", "occurrence(-1)", "Prev match"),
        Binding("right", "occurrence(1)", "Next match"),
        Binding("comma", "context('start_backward')", "Start ←"),
        Binding("full_stop", "context('start_forward')", "Start →"),
        Binding("less_than_sign", "context('end_backward')", "End ←"),
        Binding("greater_than_sign", "context('end_forward')", "End →"),
        Binding("shift+up", "browse(-1)", "Prev sentence"),
        Binding("shift+down", "browse(1)", "Next sentence"),
        Binding("ctrl+x", "change_source", "Change source", priority=True),
        *[Binding(str(n), f"suggest({n})", f"Suggestion {n}", show=False) for n in range(1, 10)],
    ]

    def __init__(
        self,
        service: LookupService,
        add_card: Callable[[LookupCard], object],
        *,
        languages: tuple[str, str] = ("", ""),
        deck: str = "",
        initial_source: str | None = None,
        recent_sources: Sequence[str] = (),
        on_source_loaded: Callable[[SourceInfo], None] | None = None,
        preload: Callable[[], None] | None = None,
    ):
        super().__init__()
        self.service = service
        self._add_card = add_card
        self.languages = languages
        self.deck = deck
        self.initial_source = initial_source
        self.recent_sources = list(recent_sources)
        self._on_source_loaded = on_source_loaded
        self._preload = preload
        self.translator_loading = preload is not None
        self.translator_error = ""
        self.phase = "source"
        self.added = 0
        self.skipped = 0
        self.result: LookupResult | None = None
        self.selected = 0
        self.bounds: list[tuple[int, int]] = []
        self.translation = ""
        self.sentence_translation = ""  # reference only: never put on the card
        self.sentence_error = ""
        self.browse_index: int | None = None  # context shown in the ``browse`` phase
        self.page_indices: range | None = None  # contexts shown in the ``page`` phase
        self.page_translations: dict[int, str] = {}
        self._page_return = "review"  # the phase Esc returns to from ``page``
        self._page_token = 0
        # Translations run in the background while the card is already on screen.
        # Each request carries a token; a result whose token is no longer current
        # (the user moved on) is dropped. The lock keeps translator calls one at a time.
        self.translating = False  # word translation (card back) pending
        self.translation_error = ""
        self.sentence_pending = False
        self._word_token = 0
        self._sentence_token = 0
        self._translate_lock = threading.Lock()
        self._lookup_token = 0  # a cancelled lookup's late result is dropped
        self._busy_with = ""  # what ``busy`` waits for: lookup | source | add
        self._lookup_word = ""
        self._lookup_with_sentence = False
        self._escape_at: float | None = None  # first Esc of a double Esc in ``word``
        self._clock = time.monotonic

    # ---- layout -----------------------------------------------------------
    def compose(self) -> ComposeResult:
        yield Static(id="status")
        yield Label(id="prompt")
        yield Input(id="entry")
        with Vertical(id="card"):
            yield Static(id="warning")
            front = Static(id="front", classes="box")
            front.border_title = "Front"
            yield front
            sentence = Static(id="sentence", classes="box")
            sentence.border_title = "Sentence translation (reference only)"
            yield sentence
            back = Static(id="back", classes="box")
            back.border_title = "Back"
            yield back
            yield Static(id="where")
        page = VerticalScroll(id="page")
        page.border_title = "Page"
        yield page
        yield Static(id="message")
        yield Footer()

    def on_mount(self) -> None:
        self.query_one("#card").display = False
        self.query_one("#sentence").display = False
        self.query_one("#page").display = False
        if self._preload is not None:
            self._preload_worker()
        if self.initial_source is not None and self.initial_source.strip():
            self._load_source(self.initial_source)
        elif self.initial_source is not None:
            self._enter_word_phase("No source: cards will be made without context.")
        else:
            self._enter_source_phase()

    # ---- phases -----------------------------------------------------------
    def _refresh_status(self) -> None:
        source = self.service.source
        where = f"{source.label} ({source.context_count} passages)" if source else "no source"
        learning, native = self.languages
        parts = [f"Source: {where}", f"{learning} → {native}"]
        if self.deck:
            parts.append(f"Deck: {self.deck}")
        parts.append(f"Added {self.added} · Skipped {self.skipped}")
        if self.translator_loading:
            parts.append("Loading translator...")
        elif self.translator_error:
            parts.append(f"Translator failed to load: {self.translator_error}")
        self.query_one("#status", Static).update("  │  ".join(parts))

    def _set_phase(self, phase: str, busy_with: str = "") -> None:
        self.phase = phase
        self._busy_with = busy_with if phase == "busy" else ""
        self._escape_at = None
        entry = self.query_one("#entry", Input)
        show_entry = phase in {"source", "word", "edit"}
        entry.display = show_entry
        self.query_one("#prompt", Label).display = show_entry
        page = self.query_one("#page")
        page.display = phase == "page"
        if show_entry:
            entry.disabled = False
            entry.focus()
        else:
            entry.disabled = True
            if phase == "page":
                page.focus()  # arrows / PgUp / PgDn scroll the page
            else:
                self.set_focus(None)
        self.query_one("#card").display = phase in {"review", "edit", "browse"}
        self.refresh_bindings()
        self._refresh_status()

    def _say(self, message: str, style: str = "") -> None:
        self.query_one("#message", Static).update(Text(message, style=style))

    def _enter_source_phase(self) -> None:
        entry = self.query_one("#entry", Input)
        recent = self.recent_sources
        hint = f" [Enter = {recent[0]}, or 1-{len(recent)}]" if recent else " [Enter = none]"
        back = " · Esc keeps the current source" if self.service.has_source else ""
        self.query_one("#prompt", Label).update(f"Source (PDF/EPUB/SRT path or URL){hint}{back}")
        entry.value = ""
        entry.placeholder = "path or URL" + (", or a number from the recent list" if recent else "")
        self._set_phase("source")
        self._say("Recent sources:\n" + format_recent_sources(recent) if recent else "")

    def _enter_word_phase(self, message: str = "") -> None:
        entry = self.query_one("#entry", Input)
        self.query_one("#prompt", Label).update("Word (Ctrl+X changes source, Ctrl+Q quits)")
        entry.value = ""
        entry.placeholder = "type a word from the page: Enter looks it up and translates it and its sentence"
        self._set_phase("word")
        self._say(message)

    def _enter_review_phase(self) -> None:
        self._set_phase("review")
        self._draw_card()

    # ---- input ------------------------------------------------------------
    def on_input_changed(self, event: Input.Changed) -> None:
        self._escape_at = None  # typing in between breaks a double Esc

    def on_input_submitted(self, event: Input.Submitted) -> None:
        value = event.value.strip().strip('"')
        if self.phase == "source":
            value = resolve_source_choice(value, self.recent_sources)
            if value:
                self._load_source(value)
            else:
                self._enter_word_phase("No source: cards will be made without context.")
        elif self.phase == "word" and value:
            self._do_lookup(value)
        elif self.phase == "edit":
            self._word_token += 1  # the typed translation wins over one still in flight
            self.translating = False
            self.translation_error = ""
            self.translation = event.value.strip()
            self._set_phase("review")
            self._draw_card()

    # ---- workers ----------------------------------------------------------
    @work(thread=True, group="preload")
    def _preload_worker(self) -> None:
        error = ""
        try:
            self._preload()
        except Exception as exc:  # a failed preload resurfaces on the first lookup
            error = str(exc)
        self.call_from_thread(self._preload_done, error)

    def _preload_done(self, error: str) -> None:
        self.translator_loading = False
        self.translator_error = error
        self._refresh_status()

    def _load_source(self, path: str) -> None:
        self._set_phase("busy", "source")
        self._say("Loading source...", "yellow")
        self._load_source_worker(path)

    @work(thread=True, exclusive=True, group="lookup")
    def _load_source_worker(self, path: str) -> None:
        try:
            info = self.service.load_source(path)
        except (FileNotFoundError, RuntimeError, ValueError) as exc:
            self.call_from_thread(self._source_failed, str(exc))
            return
        self.call_from_thread(self._source_loaded, info)

    def _source_failed(self, message: str) -> None:
        self._enter_source_phase()
        self._say(f"Error: {message}", "bold red")

    def _source_loaded(self, info: SourceInfo) -> None:
        self.recent_sources = [info.path, *[p for p in self.recent_sources if p != info.path]]
        if self._on_source_loaded:
            self._on_source_loaded(info)
        self._enter_word_phase(f"Loaded {info.label} ({info.context_count} passages).")

    def _do_lookup(self, word: str, with_sentence: bool = True) -> None:
        self._cancel_pending()
        self._lookup_token += 1
        self._lookup_word = word
        self._lookup_with_sentence = with_sentence
        self._set_phase("busy", "lookup")
        self._say(f"Looking up '{word}'... (Esc cancels)", "yellow")
        self._lookup_worker(word, with_sentence, self._lookup_token)

    @work(thread=True, group="lookup")
    def _lookup_worker(self, word: str, with_sentence: bool, token: int) -> None:
        """Find the matches only; translation follows in the background."""
        try:
            result = self.service.find(word)
        except Exception as exc:  # keep the session alive after a bad lookup
            self.call_from_thread(self._lookup_failed, word, str(exc), token)
            return
        self.call_from_thread(self._matches_ready, result, with_sentence, token)

    def _lookup_failed(self, word: str, message: str, token: int) -> None:
        if token != self._lookup_token:
            return  # cancelled
        self._enter_word_phase()
        self._say(f"Error while processing '{word}': {message}", "bold red")

    def _cancel_lookup(self) -> None:
        """Abandon the running lookup: back to the word prompt with the word kept."""
        self._lookup_token += 1
        self._enter_word_phase("Lookup cancelled.")
        entry = self.query_one("#entry", Input)
        entry.value = self._lookup_word
        entry.cursor_position = len(entry.value)

    def _matches_ready(self, result: LookupResult, with_sentence: bool = False, token: int | None = None) -> None:
        """Show the card straight away; the back (and sentence) fill in when translated."""
        if token is not None and token != self._lookup_token:
            return  # the user cancelled this lookup
        self.result = result
        self.selected = result.start if result.candidates else 0
        self.translation = ""
        self.translation_error = ""
        self.translating = True
        self.bounds = [self.service.initial_bounds(candidate) for candidate in result.candidates]
        word = result.word
        jobs = [("word", self._word_token, lambda: self.service.translate_word(word))]
        if with_sentence and result.candidates:
            first, first_bounds = result.candidates[self.selected], self.bounds[self.selected]
            self.sentence_pending = True
            jobs.append(
                ("sentence", self._sentence_token, lambda: self.service.translate_context(first, first_bounds))
            )
        self._say("")
        self._enter_review_phase()
        self._translate_worker(jobs)

    @work(thread=True, group="translate")
    def _translate_worker(self, jobs: list) -> None:
        """Run ``(kind, token, fn)`` translations in order, skipping any gone stale."""
        for kind, token, fn in jobs:
            with self._translate_lock:
                if not self._is_current(kind, token):
                    continue  # the user moved on while this waited for the translator
                try:
                    text, error = fn(), ""
                except Exception as exc:  # shown on the card; the session carries on
                    text, error = "", str(exc)
            self.call_from_thread(self._translated, kind, token, text, error)

    def _is_current(self, kind: str, token: int) -> bool:
        if kind == "word":
            return token == self._word_token
        if kind.startswith("page:"):
            return token == self._page_token
        return token == self._sentence_token

    def _translated(self, kind: str, token: int, text: str, error: str) -> None:
        if not self._is_current(kind, token):
            return
        if kind.startswith("page:"):
            self._page_translated(int(kind[5:]), text, error)
            return
        if kind == "word":
            self.translating = False
            self.translation = text
            self.translation_error = error
            self._draw_back_box()
        else:
            self.sentence_pending = False
            self.sentence_translation = text
            self.sentence_error = error
            self._draw_sentence_box()
        self.refresh_bindings()

    def _cancel_pending(self) -> None:
        """Drop every in-flight translation: its result no longer belongs on screen."""
        self._word_token += 1
        self.translating = False
        self.translation_error = ""
        self._clear_sentence()

    @work(thread=True, exclusive=True, group="add")
    def _add_worker(self, card: LookupCard) -> None:
        try:
            self._add_card(card)
        except Exception as exc:  # e.g. AnkiConnect rejected the note
            self.call_from_thread(self._add_failed, str(exc))
            return
        self.call_from_thread(self._add_done, card.word)

    def _add_failed(self, message: str) -> None:
        self._set_phase("review")
        self._say(f"Could not add the card: {message}", "bold red")

    def _add_done(self, word: str) -> None:
        self.added += 1
        self._cancel_pending()
        self._enter_word_phase(f"Added: {word}")
        self._say(f"Added: {word}", "bold green")

    # ---- review drawing ---------------------------------------------------
    @property
    def candidate(self):
        if self.result and self.result.candidates:
            return self.result.candidates[self.selected]
        return None

    def _draw_card(self) -> None:
        result = self.result
        if result is None:
            return
        candidate = self.candidate
        warning = Text()
        if result.duplicate:
            warning.append(f"Warning: '{result.word}' is already in your deck.\n", style="yellow")
        self.query_one("#warning", Static).update(warning)
        bounds = self.bounds[self.selected] if candidate is not None else (0, 0)
        self.query_one("#front", Static).update(render_front(candidate, bounds, result.word))
        self._draw_sentence_box()
        self._draw_back_box()
        where = Text()
        if candidate is not None:
            where.append(f"Source: {candidate.source_name} {candidate.location}")
            if len(result.candidates) > 1:
                where.append(f"\nMatch {self.selected + 1} of {len(result.candidates)}", style="bold")
        else:
            reason = "no match in source" if self.service.has_source else "no source loaded"
            where.append(f"No context: {reason}; the card will contain just the word.", style="yellow")
            if result.suggestions:
                where.append("\nDid you mean:", style="bold")
                for number, suggestion in enumerate(result.suggestions[:9], start=1):
                    where.append(f"  [{number}] ", style="bold cyan")
                    where.append(suggestion)
                where.append("   (press the number to look it up)", style="dim")
        if self.service.page_range(getattr(candidate, "context_index", None)) is not None:
            where.append("\nP shows the whole page with its translation.", style="dim")
        self.query_one("#where", Static).update(where)
        if self.phase == "edit":
            self._prompt_edit()

    def _draw_browse(self) -> None:
        index = self.browse_index
        if index is None:
            return
        context = self.service.context_at(index)
        self.query_one("#warning", Static).update(Text())
        self.query_one("#front", Static).update(Text(context.text))
        self._draw_sentence_box()
        self.query_one("#back").display = False
        where = Text(f"Source: {context.source_name} {context.location}")
        where.append(f"\nSentence {index + 1} of {self.service.context_count}", style="bold")
        where.append("  (reference only: Shift+Up/Down moves, Esc looks up a new word", style="dim")
        where.append(", P shows the page)" if self.service.page_range(index) is not None else ")", style="dim")
        self.query_one("#where", Static).update(where)

    def _draw_sentence_box(self) -> None:
        box = self.query_one("#sentence", Static)
        if self.sentence_pending:
            box.update(Text("Translating sentence...", style="italic yellow"))
        elif self.sentence_error:
            box.update(Text(f"Could not translate the sentence: {self.sentence_error}", style="bold red"))
        else:
            box.update(Text(self.sentence_translation))
        box.display = self.phase == "browse" or bool(
            self.sentence_pending or self.sentence_translation or self.sentence_error
        )

    def _draw_back_box(self) -> None:
        """The card back only; never touches the edit entry the user may be typing in."""
        box = self.query_one("#back", Static)
        if self.translating:
            box.update(Text("Translating...", style="italic yellow"))
        elif self.translation_error:
            box.update(Text(f"Could not translate: {self.translation_error} (E types one)", style="bold red"))
        else:
            box.update(Text(self.translation))
        box.display = self.phase != "browse"

    def _prompt_edit(self) -> None:
        entry = self.query_one("#entry", Input)
        self.query_one("#prompt", Label).update("Translation (Enter keeps, Esc cancels)")
        entry.value = self.translation

    # ---- actions ----------------------------------------------------------
    def check_action(self, action: str, parameters: tuple) -> bool | None:
        if action not in PHASED_ACTIONS:
            return True  # e.g. Ctrl+Q quit: never block app-level bindings
        if action == "change_source":
            return self.phase in {"word", "review", "edit", "browse"}
        if action == "lookup_sentence":
            return self.phase == "word"
        if action == "translate_page":
            return self._page_start() is not None
        if self.phase == "page":
            return action == "escape"
        if action == "suggest":
            return (
                self.phase == "review"
                and self.candidate is None
                and self.result is not None
                and bool(parameters)
                and 1 <= parameters[0] <= min(9, len(self.result.suggestions))
            )
        if self.phase == "busy":
            return action == "escape" and self._busy_with == "lookup"
        if self.phase == "word":
            return action == "escape"
        if action == "browse":
            if self.phase == "browse":
                return True
            return self.phase == "review" and self._browse_start() is not None
        if self.phase == "browse":
            return action == "escape"
        if self.phase == "source":
            return action == "escape" and self.service.has_source
        if self.phase == "review":
            if action == "translate_sentence":
                return self.candidate is not None
            if action in {"occurrence"}:
                return self.result is not None and len(self.result.candidates) > 1
            if action == "context":
                return self.candidate is not None
            return True
        if self.phase == "edit":
            return False if action != "escape" else True
        return False

    def action_lookup_sentence(self) -> None:
        if self.phase != "word":
            return
        word = self.query_one("#entry", Input).value.strip().strip('"')
        if word:
            self._do_lookup(word, with_sentence=True)

    def action_translate_sentence(self) -> None:
        candidate = self.candidate
        if self.phase != "review" or candidate is None:
            return
        self._clear_sentence()
        self.sentence_pending = True
        self._draw_card()
        self.refresh_bindings()
        bounds = self.bounds[self.selected]
        self._translate_worker(
            [("sentence", self._sentence_token, lambda: self.service.translate_context(candidate, bounds))]
        )

    def action_add(self) -> None:
        if self.phase != "review" or self.result is None:
            return
        if self.translating:
            self._say("Still translating the word: wait a moment, or press E to type the translation.", "yellow")
            return
        candidate = self.candidate
        card = self.service.build_card(
            self.result.word,
            self.translation,
            candidate=candidate,
            bounds=self.bounds[self.selected] if candidate is not None else None,
        )
        if candidate is not None:
            self.service.note_position(candidate.context_index)  # the next lookup starts here
        self._set_phase("busy", "add")
        self._say("Adding card...", "yellow")
        self._add_worker(card)

    def _browse_start(self) -> int | None:
        """Context index to browse from: only once a sentence translation is showing."""
        candidate = self.candidate
        if candidate is None or not (self.sentence_translation or self.sentence_pending):
            return None
        return getattr(candidate, "context_index", None)

    def action_browse(self, step: int) -> None:
        if self.phase == "browse":
            current = self.browse_index
        elif self.phase == "review":
            current = self._browse_start()
        else:
            return
        if current is None:
            return
        target = current + step
        if not 0 <= target < self.service.context_count:
            self._say("Start of source." if target < 0 else "End of source.", "yellow")
            return
        if self.phase == "review":
            self.skipped += 1  # leaving the word without a card
            self.result = None
        # Show the new sentence at once; its translation fills in when ready.
        self._cancel_pending()
        self.browse_index = target
        self.service.note_position(target)
        self.sentence_pending = True
        self._say("")
        self._set_phase("browse")
        self._draw_browse()
        text = self.service.context_at(target).text
        self._translate_worker([("sentence", self._sentence_token, lambda: self.service.translate_text(text))])

    def action_change_source(self) -> None:
        if self.phase not in {"word", "review", "edit", "browse"}:
            return
        if self.phase in {"review", "edit"}:
            self.skipped += 1
        self.result = None
        self.browse_index = None
        self._cancel_pending()
        self._enter_source_phase()

    def action_suggest(self, number: int) -> None:
        if not self.check_action("suggest", (number,)):
            return
        self._do_lookup(self.result.suggestions[number - 1], with_sentence=self._lookup_with_sentence)

    def _escape_word_entry(self) -> None:
        """Double Esc clears the word entry; a single one only arms it."""
        entry = self.query_one("#entry", Input)
        if not entry.value:
            return
        now = self._clock()
        if self._escape_at is not None and now - self._escape_at <= DOUBLE_ESCAPE_SECONDS:
            self._escape_at = None
            entry.value = ""
            self._say("")
            return
        self._escape_at = now
        self._say("Press Esc again to clear.", "dim")

    def action_escape(self) -> None:
        if self.phase == "busy":
            if self._busy_with == "lookup":
                self._cancel_lookup()
            return
        if self.phase == "word":
            self._escape_word_entry()
            return
        if self.phase == "review" and self.translating:
            self._cancel_translations()
            return
        if self.phase == "source" and self.service.has_source:
            self._enter_word_phase()
            return
        if self.phase == "page":
            self._close_page()
            return
        if self.phase == "browse":
            self.browse_index = None
            self._cancel_pending()
            self._enter_word_phase()
            return
        if self.phase == "edit":
            self._set_phase("review")
            self._draw_card()
        elif self.phase == "review":
            self.skipped += 1
            self._cancel_pending()
            self._enter_word_phase("Skipped.")

    def action_edit(self) -> None:
        if self.phase != "review":
            return
        self._set_phase("edit")
        self._prompt_edit()

    def _cancel_translations(self) -> None:
        """Stop waiting for the back / sentence translation but keep the card."""
        word_pending = self.translating
        self._word_token += 1
        self.translating = False
        self._clear_sentence()
        self._draw_card()
        self.refresh_bindings()
        if word_pending:
            self._say("Translation cancelled: press E to type one, or Esc again to skip.", "yellow")
        else:
            self._say("Sentence translation cancelled.", "yellow")

    def _clear_sentence(self) -> None:
        """The reference translation belongs to one context window; hide it once that changes."""
        self._sentence_token += 1  # an in-flight sentence translation is now stale
        self.sentence_pending = False
        self.sentence_translation = ""
        self.sentence_error = ""

    def action_occurrence(self, step: int) -> None:
        if self.phase != "review" or not self.result or len(self.result.candidates) < 2:
            return
        self.selected = (self.selected + step) % len(self.result.candidates)
        self.action_translate_sentence()  # also redraws the card

    def action_context(self, direction: str) -> None:
        candidate = self.candidate
        if self.phase != "review" or candidate is None or direction not in CONTEXT_ACTIONS:
            return
        self.bounds[self.selected] = self.service.adjust(candidate, self.bounds[self.selected], direction)
        self.action_translate_sentence()  # also redraws the card

    # ---- whole page -------------------------------------------------------
    def _page_start(self) -> int | None:
        """Context index whose page P opens: the match in review, the sentence in browse."""
        if self.phase == "review":
            index = getattr(self.candidate, "context_index", None)
        elif self.phase == "browse":
            index = self.browse_index
        else:
            return None
        return index if self.service.page_range(index) is not None else None

    def action_translate_page(self) -> None:
        index = self._page_start()
        if index is None:
            return
        indices = self.service.page_range(index)
        self._page_return = self.phase
        self._page_token += 1
        self.page_indices = indices
        self.page_translations = {}
        page = self.query_one("#page", VerticalScroll)
        page.remove_children()
        location = self.service.context_at(index).location
        page.border_title = f"{location}: source │ translation  (Esc closes)"
        rows = []
        for i in indices:
            row = Horizontal(
                Static(self.service.context_at(i).text, classes="page-source"),
                Static(Text("...", style="italic yellow"), id=f"page-tr-{self._page_token}-{i}", classes="page-translation"),
                classes="page-row current" if i == index else "page-row",
            )
            rows.append(row)
        page.mount_all(rows)
        self._say(f"Translating {location} (0 of {len(indices)})...", "yellow")
        self._set_phase("page")
        current = rows[indices.index(index)]
        self.call_after_refresh(lambda: page.scroll_to_widget(current, animate=False, top=True))
        token = self._page_token
        jobs = [
            (f"page:{i}", token, lambda text=self.service.context_at(i).text: self.service.translate_text(text))
            for i in indices
        ]
        self._translate_worker(jobs)

    def _page_translated(self, index: int, text: str, error: str) -> None:
        if self.page_indices is None or index not in self.page_indices:
            return
        self.page_translations[index] = text
        shown = Text(f"(not translated: {error})", style="red") if error else Text(text)
        self.query_one(f"#page-tr-{self._page_token}-{index}", Static).update(shown)
        done, total = len(self.page_translations), len(self.page_indices)
        location = self.service.context_at(index).location
        if done < total:
            self._say(f"Translating {location} ({done} of {total})...", "yellow")
        else:
            self._say(f"{location} translated. Esc goes back.", "dim")

    def _close_page(self) -> None:
        self._page_token += 1  # drop the page translations still queued
        self.page_indices = None
        self.page_translations = {}
        self.query_one("#page", VerticalScroll).remove_children()
        self._say("")
        self._set_phase(self._page_return)
        if self.phase == "browse":
            self._draw_browse()
        else:
            self._draw_card()
