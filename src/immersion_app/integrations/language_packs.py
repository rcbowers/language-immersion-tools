"""Offline translation models that can be downloaded from inside the app.

OPUS-MT models by the University of Helsinki, already converted for CTranslate2, so neither
PyTorch nor a conversion is needed. Every file is pinned to a commit and checked by its hash.
They go where ``MarianMTTranslationBackend`` keeps the models it converts itself.
"""

from __future__ import annotations

import hashlib
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import requests

from immersion_app.core.language_config import get_marian_language_code
from immersion_app.core.paths import CT2_MODEL_DIR
from immersion_app.integrations.language_pack_catalogue import PACKS
from immersion_app.integrations.translation_backends import CT2_REQUIRED_FILES, MarianMTTranslationBackend

_CHUNK = 256 * 1024
_TIMEOUT_S = 20


class DownloadCancelled(Exception):
    pass


class PackError(RuntimeError):
    """The message can be shown to the user."""


@dataclass(frozen=True)
class LanguagePack:
    name: str  # opus-mt-es-en
    revision: str
    files: tuple[tuple[str, int, str], ...]  # (name, bytes, SHA-256)

    @property
    def size(self) -> int:
        return sum(size for _name, size, _digest in self.files)

    def url(self, file_name: str) -> str:
        return f"https://huggingface.co/manancode/{self.name}-ctranslate2-android/resolve/{self.revision}/{file_name}"


def _model_name(source: str, target: str) -> str:
    codes = get_marian_language_code(source), get_marian_language_code(target)
    return MarianMTTranslationBackend.model_name(*codes).rsplit("/", 1)[-1]


def _folder(name: str, root: Path | None) -> Path:
    return (root or CT2_MODEL_DIR) / f"{name}-int8"


def find_pack(source: str, target: str) -> LanguagePack | None:
    """The pack for a pair of the app's language codes."""
    name = _model_name(source, target)
    entry = PACKS.get(name)
    return LanguagePack(name, *entry) if entry else None


def is_installed(source: str, target: str, root: Path | None = None) -> bool:
    folder = _folder(_model_name(source, target), root)
    return all((folder / name).exists() for name in CT2_REQUIRED_FILES)


def download_pack(
    pack: LanguagePack,
    on_progress: Callable[[float], None] = lambda share: None,
    is_cancelled: Callable[[], bool] = lambda: False,
    root: Path | None = None,
) -> Path:
    """Download and check ``pack``. It appears in its folder only when it is complete."""
    folder = _folder(pack.name, root)
    partial = folder.with_name(f"{folder.name}.download")
    shutil.rmtree(partial, ignore_errors=True)
    try:
        partial.mkdir(parents=True)
        if shutil.disk_usage(partial).free < pack.size * 1.1:
            raise PackError(f"There isn't enough free space: the pack needs {pack.size // 10**6} MB.")
        done = 0
        for name, _size, digest in pack.files:
            seen = hashlib.sha256()
            with requests.get(pack.url(name), stream=True, timeout=_TIMEOUT_S) as response:
                response.raise_for_status()
                with open(partial / name, "wb") as handle:
                    for chunk in response.iter_content(_CHUNK):
                        if is_cancelled():
                            raise DownloadCancelled
                        handle.write(chunk)
                        seen.update(chunk)
                        done += len(chunk)
                        on_progress(min(1.0, done / pack.size))
            if seen.hexdigest() != digest:
                raise PackError("The download was damaged. Try again.")
        shutil.rmtree(folder, ignore_errors=True)
        partial.replace(folder)
    except requests.RequestException as exc:
        raise PackError("The download didn't work. Check your internet, then try again.") from exc
    except OSError as exc:
        raise PackError(f"The pack couldn't be saved: {exc.strerror or exc}") from exc
    finally:
        shutil.rmtree(partial, ignore_errors=True)
    return folder
