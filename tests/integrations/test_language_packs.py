"""Downloading offline packs, and DeepL. No network: ``requests`` is replaced."""

from __future__ import annotations

import hashlib
import json
from types import SimpleNamespace

import pytest
import requests

from immersion_app.core import deepl_key
from immersion_app.core.language_config import list_language_codes
from immersion_app.core.user_messages import explain_translation_error, is_busy_error
from immersion_app.integrations import deepl_backend, language_packs as lp
from immersion_app.integrations.translation_backends import CT2_REQUIRED_FILES

CONTENT = {name: name.encode() * 100_000 for name in ("config.json", *CT2_REQUIRED_FILES)}


class _Response:
    def __init__(self, data):
        self._data = data

    def __enter__(self):
        return self

    def __exit__(self, *_error):
        return False

    def raise_for_status(self):
        pass

    def iter_content(self, size):
        return (self._data[i:i + size] for i in range(0, len(self._data), size))


@pytest.fixture
def pack(monkeypatch):
    monkeypatch.setattr(lp.requests, "get", lambda url, **_: _Response(CONTENT[url.rsplit("/", 1)[1]]))
    files = tuple((name, len(data), hashlib.sha256(data).hexdigest()) for name, data in CONTENT.items())
    return lp.LanguagePack("opus-mt-es-en", "abc", files)


def test_download_lands_complete_where_the_translator_looks(pack, tmp_path):
    shares = []
    folder = lp.download_pack(pack, shares.append, root=tmp_path)
    assert folder.name == "opus-mt-es-en-int8" and lp.is_installed("es", "en", tmp_path)
    assert shares == sorted(shares) and shares[-1] == 1.0
    assert [p.name for p in tmp_path.iterdir()] == ["opus-mt-es-en-int8"]


@pytest.mark.parametrize("how", ["cancel", "damaged", "offline"])
def test_interrupted_download_leaves_nothing(pack, tmp_path, monkeypatch, how):
    cancelled, expected = (lambda: False), lp.PackError
    if how == "cancel":
        steps = iter([False, False, True])
        cancelled, expected = (lambda: next(steps)), lp.DownloadCancelled
    elif how == "damaged":
        CHANGED = dict(CONTENT, **{"model.bin": b"x"})
        monkeypatch.setattr(lp.requests, "get", lambda url, **_: _Response(CHANGED[url.rsplit("/", 1)[1]]))
    else:
        def refuse(*_a, **_k):
            raise requests.ConnectionError("no network")
        monkeypatch.setattr(lp.requests, "get", refuse)
    with pytest.raises(expected):
        lp.download_pack(pack, is_cancelled=cancelled, root=tmp_path)
    assert list(tmp_path.iterdir()) == []


def test_catalogue_is_complete_and_pinned():
    for name, (revision, files) in lp.PACKS.items():
        assert len(revision) == 40, name
        assert set(CT2_REQUIRED_FILES) <= {file for file, _size, _digest in files}, name
        assert all(size > 0 and len(digest) == 64 for _file, size, digest in files), name
    for code in list_language_codes():
        assert code == "en" or lp.find_pack(code, "en"), code
    assert lp.find_pack("ja", "es").name == "opus-mt-ja-es"
    assert lp.find_pack("en", "ja") is None  # its model is too poor to offer


# --- DeepL ----------------------------------------------------------------


def _answer(monkeypatch, status=200, body=None):
    sent = []

    def post(url, **kwargs):
        sent.append((url, kwargs))
        return SimpleNamespace(status_code=status, json=lambda: json.loads(body or "x"))

    monkeypatch.setattr(deepl_backend.requests, "post", post)
    return sent


def test_deepl_request_and_answer(monkeypatch):
    sent = _answer(monkeypatch, body='{"translations": [{"text": "dog"}, {"text": "cat"}]}')
    backend = deepl_backend.DeepLBackend("secret:fx")
    assert backend.translate_batch(["perro", "gato"], "es", "en") == ["dog", "cat"]
    url, options = sent[0]
    assert url == "https://api-free.deepl.com/v2/translate"
    assert options["json"] == {"text": ["perro", "gato"], "source_lang": "ES", "target_lang": "EN-US"}
    assert options["headers"] == {"Authorization": "DeepL-Auth-Key secret:fx"}
    _answer(monkeypatch, body='{"translations": [{"text": "狗"}]}')
    assert deepl_backend.DeepLBackend("paid")._url.startswith("https://api.deepl.com")


@pytest.mark.parametrize("status, words", [(403, "didn't accept your key"), (456, "monthly limit"), (429, "refusing"), (500, "code 500")])
def test_deepl_problems_reach_the_user_in_plain_words(monkeypatch, status, words):
    _answer(monkeypatch, status)
    with pytest.raises(deepl_backend.DeepLError) as error:
        deepl_backend.DeepLBackend("k").translate("hola", "es", "zh-cn")
    combined = f"Offline translation failed (No offline language pack); online fallback failed ({error.value})"
    for message in (str(error.value), combined):
        assert explain_translation_error(message) == str(error.value) and words in message
    assert is_busy_error(str(error.value)) is (status == 429)


def test_key_is_kept_out_of_the_backup(tmp_path, monkeypatch):
    from immersion_app.core.data_backup import export_backup
    import zipfile

    path = tmp_path / "state" / "deepl_key.txt"
    monkeypatch.setattr(deepl_key, "DEEPL_KEY_PATH", path)
    deepl_key.write_deepl_key(" abc:fx \n")
    (path.parent / "sentence_miner_user_data.json").write_text("{}")
    assert deepl_key.read_deepl_key() == "abc:fx"
    export_backup(tmp_path / "b.zip", tmp_path)
    assert not any("deepl" in name for name in zipfile.ZipFile(tmp_path / "b.zip").namelist())
    deepl_key.write_deepl_key("")
    assert not path.exists() and deepl_key.read_deepl_key() == ""
