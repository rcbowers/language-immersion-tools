"""Offline-first translator: local MarianMT, falling back to Google Translate.

The one backend-selection policy, shared by ``TranslationService`` and the batch CLI.
"""

from __future__ import annotations

import logging
import threading

from immersion_app.core.language_config import get_google_language_code, get_language_label, get_marian_language_code

logger = logging.getLogger(__name__)


class AutomaticBackend:
    """Offline-first backend for one language pair, shared by all workers.

    ``offline`` or ``online`` is ``None`` when the user doesn't want it used.

    ``notify`` receives ``"offline"`` or ``"online"`` after each uncached translation.
    """

    def __init__(self, offline, online, source, target, notify, cache):
        self.offline = offline
        self.online = online
        self.offline_codes = (get_marian_language_code(source), get_marian_language_code(target))
        self.online_codes = (get_google_language_code(source), get_google_language_code(target))
        self._notify = notify
        self._cache = cache
        self._languages = (source, target)
        self._offline_error = None
        self._offline_prepared = False
        self._lock = threading.RLock()

    @property
    def offline_available(self):
        return self.offline is not None and self._offline_error is None

    def _prepare_offline(self):
        if self._offline_error is not None:
            raise self._offline_error
        if not self._offline_prepared:
            try:
                preload = getattr(self.offline, "preload", None)
                if preload is not None:
                    preload(*self.offline_codes)
            except Exception as exc:
                # A missing model/dependency will not improve for the next word.
                self._offline_error = exc
                logger.warning("Local model unavailable; using online fallback: %s", exc)
                raise
            self._offline_prepared = True

    def _offline_call(self, method, value):
        with self._lock:
            self._prepare_offline()
            result = getattr(self.offline, method)(value, *self.offline_codes)
            if isinstance(result, str) and not result.strip():
                raise RuntimeError("Local translation returned no text")
        self._notify("offline")
        return result

    def translate(self, text, *_codes):
        source, target = self._languages
        if source == target:
            raise RuntimeError(
                f"\"I'm learning\" and \"Translate into\" are both {get_language_label(source)}. "
                "Change one in Settings."
            )
        key = (*self._languages, text)
        if key in self._cache:
            return self._cache[key]
        result = (self._online_translate(text) if self.offline is None else self._offline_translate(text)).strip()
        if not result:
            raise RuntimeError("Translation returned no text")
        self._cache[key] = result
        return result

    def _offline_translate(self, text):
        try:
            return self._offline_call("translate", text)
        except Exception as offline_error:
            if self.online is None:
                raise
            logger.warning("Local translation failed; using online fallback: %s", offline_error)
            try:
                return self._online_translate(text)
            except Exception as online_error:
                raise RuntimeError(f"Offline translation failed ({offline_error}); online fallback failed ({online_error})") from online_error

    def _online_translate(self, text):
        result = self.online.translate(text, *self.online_codes)
        self._notify("online")
        return result

    def translate_batch(self, texts, *_codes):
        return self._keep(texts, self._offline_call("translate_batch", texts))

    def translate_batch_online(self, texts):
        results = self.online.translate_batch(texts, *self.online_codes)
        self._notify("online")
        return self._keep(texts, results)

    def _keep(self, texts, results):
        """Put a complete batch in the cache."""
        if len(results) != len(texts) or any(not result.strip() for result in results):
            raise RuntimeError("Incomplete batch translation")
        for text, result in zip(texts, results):
            self._cache[(*self._languages, text)] = result.strip()
        return [result.strip() for result in results]

    def alternatives(self, text, *_codes):
        if not self.offline_available:
            return []
        # Alternatives are optional and must not disable the primary translator.
        with self._lock:
            self._prepare_offline()
            return self.offline.alternatives(text, *self.offline_codes)
