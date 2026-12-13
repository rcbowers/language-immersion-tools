"""Synchronous translator that falls back to local MarianMT after an online failure."""

from __future__ import annotations

from typing import Callable

from immersion_app.core.language_config import get_google_language_code, get_marian_language_code
from immersion_app.integrations.translation_backends import (
    MarianMTTranslationBackend,
    OnlineTranslationBackend,
    TranslationBackend,
)


class FallbackTranslator:
    """Use local MarianMT after an online translation failure in this session."""

    def __init__(
        self,
        online_backend: TranslationBackend,
        offline_backend: TranslationBackend,
        *,
        online_source_code: str,
        online_target_code: str,
        offline_source_code: str,
        offline_target_code: str,
        notify: Callable[[str], None] = print,
    ):
        self._online_backend = online_backend
        self._offline_backend = offline_backend
        self._online_source_code = online_source_code
        self._online_target_code = online_target_code
        self._offline_source_code = offline_source_code
        self._offline_target_code = offline_target_code
        self._notify = notify
        self._using_offline = False

    def translate(self, text: str) -> str:
        """Translate *text*, permanently switching to local fallback on failure."""
        if self._using_offline:
            return self._translate_offline(text)
        try:
            return self._online_backend.translate(
                text, self._online_source_code, self._online_target_code
            )
        except Exception as online_error:
            self._using_offline = True
            self._notify(
                "Google Translate is unavailable; switching to local MarianMT "
                "for the rest of this session. The first fallback translation "
                "may download a language model."
            )
            try:
                return self._translate_offline(text)
            except Exception as offline_error:
                raise RuntimeError(
                    "Online translation failed "
                    f"({online_error}); local MarianMT fallback also failed "
                    f"({offline_error})."
                ) from offline_error

    def _translate_offline(self, text: str) -> str:
        return self._offline_backend.translate(
            text, self._offline_source_code, self._offline_target_code
        )


class OfflineTranslator:
    """Translate only with local MarianMT; ``preload`` loads the model ahead of time."""

    def __init__(self, backend: MarianMTTranslationBackend, source_code: str, target_code: str):
        self._backend = backend
        self._source_code = source_code
        self._target_code = target_code

    def translate(self, text: str) -> str:
        return self._backend.translate(text, self._source_code, self._target_code)

    def preload(self) -> None:
        self._backend.preload(self._source_code, self._target_code)


def build_offline_translator(source_lang: str, target_lang: str) -> OfflineTranslator:
    """Build a MarianMT-only translator for a language pair (codes like ``es``/``en``)."""
    return OfflineTranslator(
        MarianMTTranslationBackend(),
        get_marian_language_code(source_lang),
        get_marian_language_code(target_lang),
    )


def build_fallback_translator(
    source_lang: str,
    target_lang: str,
    *,
    notify: Callable[[str], None] = print,
) -> FallbackTranslator:
    """Build the online-first translator for a language pair (codes like ``es``/``en``)."""
    return FallbackTranslator(
        OnlineTranslationBackend(),
        MarianMTTranslationBackend(),
        online_source_code=get_google_language_code(source_lang),
        online_target_code=get_google_language_code(target_lang),
        offline_source_code=get_marian_language_code(source_lang),
        offline_target_code=get_marian_language_code(target_lang),
        notify=notify,
    )
