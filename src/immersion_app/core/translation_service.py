"""Translation state and background execution service."""

from __future__ import annotations

import importlib.util
import logging
import socket

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal

from immersion_app.core.fallback_translator import AutomaticBackend
from immersion_app.core.signals import safe_emit
from immersion_app.core.lookup_tasks import LookupTask

from immersion_app.core.language_config import get_google_language_code, get_marian_language_code
from immersion_app.integrations.translation_backends import MarianMTTranslationBackend, OnlineTranslationBackend

logger = logging.getLogger(__name__)


class TranslateSignals(QObject):
    finished = Signal(int, str, str, bool)
    failed = Signal(int, str, str, bool)


class TranslateTask(QRunnable):
    def __init__(self, request_id: int, text: str, src_lang: str, dest_lang: str, backend, visible: bool):
        super().__init__()
        self.request_id = request_id
        self.text = text
        self.src_lang = src_lang
        self.dest_lang = dest_lang
        self.backend = backend
        self.visible = visible
        self.signals = TranslateSignals()

    def run(self):
        try:
            translated_text = self.backend.translate(self.text, self.src_lang, self.dest_lang)
        except Exception as exc:
            if self.visible:
                logger.error("Translation failed (request_id=%s): %s", self.request_id, exc, exc_info=True)
            else:  # background prefetch: expected to fail sometimes (offline, rate limits)
                logger.warning("Prefetch translation failed for %r: %s", self.text, exc or type(exc).__name__)
            safe_emit(self.signals.failed, self.request_id, self.text, str(exc), self.visible)
            return
        safe_emit(self.signals.finished, self.request_id, self.text, translated_text, self.visible)


class BatchTranslateSignals(QObject):
    finished = Signal(list, list)
    failed = Signal(list, str)  # (texts, error message)


class BatchTranslateTask(QRunnable):
    def __init__(self, texts: list[str], src_lang: str, dest_lang: str, backend):
        super().__init__()
        self.texts = texts
        self.src_lang = src_lang
        self.dest_lang = dest_lang
        self.backend = backend
        self.signals = BatchTranslateSignals()

    def run(self):
        try:
            if hasattr(self.backend, "translate_batch"):
                translations = self.backend.translate_batch(self.texts, self.src_lang, self.dest_lang)
            else:
                translations = [self.backend.translate(text, self.src_lang, self.dest_lang) for text in self.texts]
        except Exception as exc:
            logger.warning("Batch translation failed: %s", exc, exc_info=True)
            safe_emit(self.signals.failed, self.texts, str(exc))
            return
        safe_emit(self.signals.finished, self.texts, translations)


MAX_ALTERNATIVES_WORDS = 3
MAX_ALTERNATIVES_CHARS = 12  # for Japanese/Chinese, which have no spaces between words
MAX_ALTERNATIVES = 4


def wants_alternatives(text: str) -> bool:
    """Alternatives are only offered for short selections."""
    if any("\u3040" <= char <= "\u9fff" for char in text):
        return len("".join(text.split())) <= MAX_ALTERNATIVES_CHARS
    return 0 < len(text.split()) <= MAX_ALTERNATIVES_WORDS


def distinct_translations(candidates: list[str]) -> list[str]:
    """Drop candidates that differ only in case, punctuation or a leading article."""
    seen: dict[str, str] = {}
    for candidate in candidates:
        cleaned = candidate.strip().rstrip(".,;:")
        words = cleaned.casefold().split()
        if len(words) > 1 and words[0] in ("a", "an", "the"):
            words = words[1:]
        if words:
            seen.setdefault(" ".join(words), cleaned)
    return list(seen.values())[:MAX_ALTERNATIVES]


class AlternativesSignals(QObject):
    finished = Signal(int, str, list)  # (context version, text, candidates)


class AlternativesTask(QRunnable):
    def __init__(self, context_version: int, text: str, src_lang: str, dest_lang: str, backend):
        super().__init__()
        self.context_version = context_version
        self.text = text
        self.src_lang = src_lang
        self.dest_lang = dest_lang
        self.backend = backend
        self.signals = AlternativesSignals()

    def run(self):
        try:
            candidates = self.backend.alternatives(self.text, self.src_lang, self.dest_lang)
        except Exception as exc:  # optional extra: the main translation still stands
            logger.warning("Alternative translations failed for %r: %s", self.text, exc)
            return
        safe_emit(self.signals.finished, self.context_version, self.text, list(candidates))


def probe_mode_available(mode: str) -> bool:
    """Check whether a translation mode can be used. Blocking (network / imports): call off the UI thread."""
    if mode == "online":
        try:
            with socket.create_connection(("8.8.8.8", 53), timeout=2):
                pass
        except OSError:
            return False
        return OnlineTranslationBackend().is_available()
    # Offline: only check the packages are installed; importing torch here would be slow.
    return all(importlib.util.find_spec(name) is not None for name in ("transformers", "torch", "sentencepiece"))


class AvailabilitySignals(QObject):
    finished = Signal(dict)


class AvailabilityTask(QRunnable):
    def __init__(self, probe=probe_mode_available):
        super().__init__()
        self._probe = probe
        self.signals = AvailabilitySignals()

    def run(self):
        result = {}
        for mode in ("online", "offline"):
            try:
                result[mode] = bool(self._probe(mode))
            except Exception as exc:  # never let a probe crash the worker
                logger.warning("Availability probe for %s failed: %s", mode, exc)
                result[mode] = False
        safe_emit(self.signals.finished, result)


class TranslationService(QObject):
    translation_ready = Signal(int, str, str, bool)
    translation_failed = Signal(int, str, str, bool)
    batch_ready = Signal(list, list)
    batch_failed = Signal(str)
    alternatives_ready = Signal(str, list)  # (source text, candidate translations)
    mode_changed = Signal(str)
    backend_changed = Signal(str)
    _backend_result = Signal(int, str)
    availability_changed = Signal(dict)  # {"online": bool, "offline": bool}

    def __init__(
        self,
        learning_language: str,
        native_language: str,
        mode: str = "auto",
        thread_pool: QThreadPool | None = None,
        parent: QObject | None = None,
    ):
        super().__init__(parent)
        self._thread_pool = thread_pool or QThreadPool.globalInstance()
        # Separate limited pool for background prefetch — caps concurrent HTTP requests
        # to 2 so they don't all start (and timeout) simultaneously, which causes burst
        # signal floods that delay Qt's video frame delivery callbacks.
        self._prefetch_pool = QThreadPool()
        self._prefetch_pool.setMaxThreadCount(2)
        self.learning_language = learning_language
        self.native_language = native_language
        self.translation_mode = mode
        self.translation_cache: dict[tuple[str, str, str], str] = {}
        self._alternatives_cache: dict[tuple[str, str, str], list[str]] = {}
        self._translation_requests: dict[int, dict[str, object]] = {}
        self._translation_requests_by_key: dict[tuple[str, str, str], int] = {}
        self._translation_context_version = 0
        self._next_translation_request_id = 0
        self._online_backend = None
        self._offline_backend = None
        self._automatic_backend = None
        self.active_backend = None
        self._backend_result.connect(self._on_backend_result)
        self.prefetch_enabled: bool = True
        self.availability: dict[str, bool | None] = {"online": None, "offline": None}

    def set_languages(self, learning_language: str, native_language: str):
        self.learning_language = learning_language
        self.native_language = native_language
        self.clear_cache()

    def set_mode(self, mode: str):
        if mode != self.translation_mode:
            self.translation_mode = mode
            self._reset_translation_context()
        self.mode_changed.emit(mode)

    def set_prefetch_enabled(self, enabled: bool):
        self.prefetch_enabled = enabled

    def shutdown(self, timeout_ms: int = 1500) -> None:
        """Cancel queued prefetch work and wait briefly for running requests (call on app exit)."""
        self.prefetch_enabled = False
        self._prefetch_pool.clear()
        self._prefetch_pool.waitForDone(timeout_ms)

    def _reset_translation_context(self):
        self.translation_cache = {}
        self._translation_requests_by_key.clear()
        self._automatic_backend = None
        self._alternatives_cache.clear()
        self._translation_context_version += 1
        self.active_backend = None
        if self.translation_mode == "auto":
            self.backend_changed.emit("auto")

    def clear_cache(self):
        self._reset_translation_context()
        self._online_backend = None
        if self.translation_mode != "auto" and self._offline_backend is not None and hasattr(self._offline_backend, "clear_model_cache"):
            self._offline_backend.clear_model_cache()
        self._offline_backend = None

    def cached_translation(self, text: str) -> str | None:
        return self.translation_cache.get(self._translation_cache_key(text))

    def translator(self):
        """Capture the current backend and language pair for a blocking worker."""
        backend = self._get_translation_backend()
        codes = self._get_translation_language_codes()
        return lambda text: backend.translate(text, *codes)

    def translate(self, text: str) -> str:
        """Blocking translation for lookup/OCR workers; shares the automatic cache."""
        return self.translator()(text)

    def block_translator(self, blocks: list[list[str]]):
        """Capture a subtitle translation job before sending it to a worker."""
        from immersion_app.core.tokenizer import UNSPACED_LANGUAGES

        translate = self.translator()
        joiner = "" if self.native_language in UNSPACED_LANGUAGES else " "
        return lambda: "\n".join(joiner.join(translate(sentence).strip() for sentence in block) for block in blocks)

    def translate_blocks(self, blocks: list[list[str]], language: str) -> str:
        return self.block_translator(blocks)()

    def translate_async(self, text: str, *, visible: bool = True) -> int | None:
        if not text:
            return None
        key = self._translation_cache_key(text)
        cached = self.translation_cache.get(key)
        if cached is not None:
            self.translation_ready.emit(0, text, cached, visible)
            return 0

        existing_request_id = self._translation_requests_by_key.get(key)
        if existing_request_id is not None:
            if visible:
                request = self._translation_requests.get(existing_request_id)
                if request is not None:
                    request["visible"] = True
            return existing_request_id

        self._next_translation_request_id += 1
        request_id = self._next_translation_request_id
        backend = self._get_translation_backend()
        src_lang, dest_lang = self._get_translation_language_codes()
        task = TranslateTask(request_id, text, src_lang, dest_lang, backend, visible)
        self._translation_requests[request_id] = {
            "key": key,
            "visible": visible,
            "context_version": self._translation_context_version,
        }
        self._translation_requests_by_key[key] = request_id
        task.signals.finished.connect(self._on_translation_done)
        task.signals.failed.connect(self._on_translation_failed)
        pool = self._thread_pool if visible else self._prefetch_pool
        pool.start(task)
        return request_id

    def alternatives_async(self, text: str) -> None:
        """Emit ``alternatives_ready`` for a short selection (offline mode only)."""
        if self.translation_mode == "online" or not wants_alternatives(text):
            return
        cached = self._alternatives_cache.get(self._translation_cache_key(text))
        if cached is not None:
            self.alternatives_ready.emit(text, list(cached))
            return
        src_lang, dest_lang = self._get_translation_language_codes()
        task = AlternativesTask(
            self._translation_context_version, text, src_lang, dest_lang, self._get_translation_backend()
        )
        task.signals.finished.connect(self._on_alternatives_done)
        self._thread_pool.start(task)

    def _on_alternatives_done(self, context_version: int, text: str, candidates: list):
        if context_version != self._translation_context_version:
            return
        distinct = distinct_translations(candidates)
        self._alternatives_cache[self._translation_cache_key(text)] = distinct
        self.alternatives_ready.emit(text, list(distinct))

    def prefetch_async(self, texts: list[str]):
        if not self.prefetch_enabled:
            return
        texts_to_fetch = []
        for text in texts:
            if not text:
                continue
            key = self._translation_cache_key(text)
            if key not in self.translation_cache and key not in self._translation_requests_by_key and text not in texts_to_fetch:
                texts_to_fetch.append(text)
        if not texts_to_fetch:
            return
        if self.translation_mode == "auto":
            backend = self._get_translation_backend()
            if backend.offline_available:
                def batch():
                    try:
                        return texts_to_fetch, backend.translate_batch(texts_to_fetch), ""
                    except Exception as exc:
                        return texts_to_fetch, [], str(exc)

                task = LookupTask(self._translation_context_version, batch)
                task.signals.finished.connect(self._on_automatic_batch_done)
                self._prefetch_pool.start(task)
                return
        if self.translation_mode in ("online", "auto"):
            # googletrans batch API (list input) always fails — use individual tasks directly
            for text in texts_to_fetch:
                self.translate_async(text, visible=False)
            return
        # Offline (MarianMT): genuine batch is efficient
        src_lang, dest_lang = self._get_translation_language_codes()
        task = BatchTranslateTask(texts_to_fetch, src_lang, dest_lang, self._get_translation_backend())
        task.signals.finished.connect(self._on_batch_translation_done)
        task.signals.failed.connect(self._on_batch_translation_failed)
        self._thread_pool.start(task)

    def _on_automatic_batch_done(self, version, result):
        if version != self._translation_context_version:
            return
        texts, translations, error = result
        if error:
            self._on_batch_translation_failed(texts, error)
        else:
            self._on_batch_translation_done(texts, translations)

    def is_mode_available(self, mode: str) -> bool:
        """Blocking availability check. Prefer :meth:`check_availability_async` from the UI thread."""
        return probe_mode_available(mode)

    def check_availability_async(self) -> None:
        """Probe online/offline availability in the background; emits ``availability_changed``."""
        task = AvailabilityTask()
        task.signals.finished.connect(self._on_availability_checked)
        self._thread_pool.start(task)

    def _on_availability_checked(self, result: dict) -> None:
        self.availability = {"online": bool(result.get("online")), "offline": bool(result.get("offline"))}
        self.availability_changed.emit(dict(self.availability))

    def _translation_cache_key(self, text: str):
        return (self.learning_language, self.native_language, text)

    def _get_translation_language_codes(self):
        if self.translation_mode == "offline":
            return (
                get_marian_language_code(self.learning_language),
                get_marian_language_code(self.native_language),
            )
        return (
            get_google_language_code(self.learning_language),
            get_google_language_code(self.native_language),
        )

    def _backend_notifier(self):
        version = self._translation_context_version
        return lambda backend: safe_emit(self._backend_result, version, backend)

    def _on_backend_result(self, version, backend):
        if version == self._translation_context_version and self.active_backend != backend:
            self.active_backend = backend
            self.backend_changed.emit(backend)

    def _get_translation_backend(self):
        if self.translation_mode == "auto":
            if self._automatic_backend is None:
                if self._offline_backend is None:
                    self._offline_backend = MarianMTTranslationBackend()
                if self._online_backend is None:
                    self._online_backend = OnlineTranslationBackend()
                self._automatic_backend = AutomaticBackend(
                    self._offline_backend, self._online_backend,
                    self.learning_language, self.native_language,
                    self._backend_notifier(), self.translation_cache,
                )
            return self._automatic_backend
        if self.translation_mode == "online":
            if self._online_backend is None:
                self._online_backend = OnlineTranslationBackend()
            return self._online_backend
        if self._offline_backend is None:
            self._offline_backend = MarianMTTranslationBackend()
        return self._offline_backend

    def _on_translation_done(self, request_id: int, source_text: str, translated_text: str, visible: bool):
        if request_id:
            request = self._translation_requests.pop(request_id, None)
            if request is None:
                return
            key = request["key"]
            if self._translation_requests_by_key.get(key) == request_id:
                self._translation_requests_by_key.pop(key, None)
            if request["context_version"] != self._translation_context_version:
                return
            self.translation_cache[key] = translated_text
            visible = bool(request["visible"])
        self.translation_ready.emit(request_id, source_text, translated_text, visible)

    def _on_translation_failed(self, request_id: int, source_text: str, error_message: str, visible: bool):
        request = self._translation_requests.pop(request_id, None)
        if request is None:
            return
        key = request["key"]
        if self._translation_requests_by_key.get(key) == request_id:
            self._translation_requests_by_key.pop(key, None)
        if request["context_version"] != self._translation_context_version:
            return
        self.translation_failed.emit(request_id, source_text, error_message, bool(request["visible"]))

    def _on_batch_translation_done(self, texts: list[str], translations: list[str]):
        if len(texts) != len(translations):
            self.batch_failed.emit("Batch translation count mismatch.")
            return
        for text, translation in zip(texts, translations):
            self.translation_cache[self._translation_cache_key(text)] = translation
        self.batch_ready.emit(texts, translations)

    def _on_batch_translation_failed(self, texts: list[str], message: str):
        logger.warning("Batch translation failed, retrying individually: %s", message)
        self.batch_failed.emit(message)
        for text in texts:
            self.translate_async(text, visible=False)
