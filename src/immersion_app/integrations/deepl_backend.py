"""Translation through DeepL's official API, with the user's own key."""

from __future__ import annotations

import requests

from immersion_app.integrations.translation_backends import TranslationBackend

_TARGETS = {"en": "EN-US", "zh-cn": "ZH-HANS"}
_TIMEOUT_S = 8


class DeepLError(RuntimeError):
    """The message starts with "DeepL" and can be shown to the user as it is."""


class DeepLBackend(TranslationBackend):
    def __init__(self, key: str):
        self._key = key
        host = "api-free.deepl.com" if key.endswith(":fx") else "api.deepl.com"
        self._url = f"https://{host}/v2/translate"

    def translate(self, text: str, src_lang: str, dest_lang: str) -> str:
        return self.translate_batch([text], src_lang, dest_lang)[0]

    def translate_batch(self, texts: list[str], src_lang: str, dest_lang: str) -> list[str]:
        """``src_lang`` and ``dest_lang`` are Google's codes, like for the other online backend."""
        body = {
            "text": texts,
            "source_lang": src_lang.split("-")[0].upper(),
            "target_lang": _TARGETS.get(dest_lang, dest_lang.upper()),
        }
        try:
            response = requests.post(
                self._url, json=body, headers={"Authorization": f"DeepL-Auth-Key {self._key}"}, timeout=_TIMEOUT_S)
        except requests.RequestException as exc:
            raise DeepLError("DeepL can't be reached. Check your internet, then retry.") from exc
        if response.status_code == 403:
            raise DeepLError("DeepL didn't accept your key. Check it in Settings.")
        if response.status_code == 456:
            raise DeepLError("DeepL's monthly limit for your key is used up. Remove the key in Settings to go back to Google Translate.")
        if response.status_code == 429:
            raise DeepLError("DeepL is refusing requests for the moment. Wait a minute, then retry.")
        try:
            translations = [item["text"] for item in response.json()["translations"]]
        except (ValueError, KeyError, TypeError) as exc:
            raise DeepLError(f"DeepL reported a problem (code {response.status_code}). Retry in a while.") from exc
        if len(translations) != len(texts):
            raise DeepLError("DeepL returned an incomplete answer. Retry.")
        return translations

    def is_available(self) -> bool:
        return bool(self._key)

    def get_name(self) -> str:
        return "DeepL"
