#!/usr/bin/env python3
"""
Translation Backend Abstraction
Provides online (Google Translate) and offline (MarianMT, via CTranslate2 when
installed) translation backends.
"""

import asyncio
import gc
import inspect
import logging
import threading
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

def _normalize_casing(text: str, src_lang: str) -> str:
    """Lowercase headings (ALL CAPS or Title Case), which MarianMT translates badly.

    "Conducción De Calor" comes out as "Heat Driving" but "conducción de calor" as
    "heat conduction". Single capitalised words and short all-caps acronyms are kept.
    """
    words = [word for word in text.split() if any(char.isalpha() for char in word)]
    if not words:
        return text
    if text.isupper():
        return text.lower() if len(words) > 1 or len(words[0]) > 4 else text
    # German capitalises every noun, so Title Case means nothing there.
    if src_lang != "de" and len(words) > 1 and all(w[0].isupper() for w in words if len(w) > 3 or w == words[0]):
        return text.lower()
    return text


def _restore_casing(original: str, normalized: str, translated: str) -> str:
    """Re-capitalise the translation of a lowercased heading."""
    if normalized == original or not translated:
        return translated
    # Nothing to translate (usually a proper name): keep it as written.
    if translated.casefold() == normalized.casefold():
        return original
    return translated[0].upper() + translated[1:]


# Thread-local storage so each thread pool worker gets its own Translator/httpx.Client.
# httpx.Client is not safe for concurrent use from multiple threads.
_online_tls = threading.local()


class TranslationBackend(ABC):
    """Abstract base class for translation backends."""

    @abstractmethod
    def translate(self, text: str, src_lang: str, dest_lang: str) -> str:
        """
        Translate text from source language to destination language.

        Args:
            text: Text to translate
            src_lang: Source language code (e.g., 'es')
            dest_lang: Destination language code (e.g., 'en')

        Returns:
            Translated text

        Raises:
            Exception: If translation fails
        """
        pass

    @abstractmethod
    def is_available(self) -> bool:
        """
        Check if this backend is available for use.

        Returns:
            True if backend can be used, False otherwise
        """
        pass

    @abstractmethod
    def get_name(self) -> str:
        """
        Get the name of this backend.

        Returns:
            Backend name (e.g., 'Online', 'Offline')
        """
        pass


class OnlineTranslationBackend(TranslationBackend):
    """Google Translate backend for online translation."""

    def __init__(self):
        self._is_async = None

    # --- Sync path helpers ---

    def _get_translator(self):
        """Return a per-thread Translator instance (thread-local, not shared)."""
        if not hasattr(_online_tls, 'translator') or _online_tls.translator is None:
            from googletrans import Translator
            # 2-second read timeout — default is 5s, which means all concurrent
            # requests timeout simultaneously and flood the main-thread event queue.
            # Must pass httpx.Timeout (not a float) because googletrans 4.0.0rc1
            # sets client.timeout directly, bypassing httpx's own float→Timeout
            # conversion, causing AttributeError('float has no as_dict') on 0.13.x.
            try:
                import httpx as _httpx
                # googletrans otherwise converts non-200 responses into a
                # synthetic result whose text is the original input.  That is
                # indistinguishable from a real translation to callers and can
                # silently put the source word on an Anki card's back.
                _online_tls.translator = Translator(
                    timeout=_httpx.Timeout(2.0), raise_exception=True
                )
            except TypeError:
                _online_tls.translator = Translator(raise_exception=True)
        return _online_tls.translator

    def _reset_translator(self):
        """Discard this thread's sync Translator so the next call creates a fresh one."""
        _online_tls.translator = None

    # --- Async path helpers ---

    def _run_async(self, coro):
        """Run a coroutine on a persistent per-thread event loop.

        asyncio.run() creates AND tears down a full event loop on every call.
        The teardown (shutdown_asyncgens, shutdown_default_executor, loop.close)
        runs pure-Python async cleanup that holds the GIL for hundreds of ms,
        stalling the Qt main thread.  By keeping one loop alive per worker
        thread we pay that cost only once.
        """
        loop = getattr(_online_tls, 'async_loop', None)
        if loop is None or loop.is_closed():
            loop = asyncio.new_event_loop()
            _online_tls.async_loop = loop
        return loop.run_until_complete(coro)

    async def _get_tls_async_translator(self):
        """Return (or lazily create) the per-thread persistent async Translator.

        Creating a new Translator + httpx.AsyncClient on every call then
        immediately closing it via `async with` is the primary source of
        per-translation GIL-holding teardown.  We create it once per thread
        and keep the HTTP connection pool alive.
        """
        if getattr(_online_tls, 'async_translator', None) is None:
            from googletrans import Translator
            try:
                import httpx as _httpx
                t = Translator(timeout=_httpx.Timeout(2.0), raise_exception=True)
            except TypeError:
                t = Translator(raise_exception=True)
            # __aenter__ initialises the httpx.AsyncClient inside Translator
            if hasattr(t, '__aenter__'):
                await t.__aenter__()
            _online_tls.async_translator = t
        return _online_tls.async_translator

    def _reset_async_translator(self):
        """Close and discard the per-thread async Translator on error."""
        translator = getattr(_online_tls, 'async_translator', None)
        if translator is not None and hasattr(translator, '__aexit__'):
            loop = getattr(_online_tls, 'async_loop', None)
            if loop and not loop.is_closed():
                try:
                    loop.run_until_complete(translator.__aexit__(None, None, None))
                except Exception:
                    pass
        _online_tls.async_translator = None

    # --- Variant detection ---

    def _is_async_variant(self):
        """Detect if googletrans is using async variant."""
        if self._is_async is None:
            try:
                from googletrans import Translator
                self._is_async = inspect.iscoroutinefunction(Translator.translate)
            except Exception:
                self._is_async = False
        return self._is_async

    # --- Public translation methods ---

    def translate(self, text: str, src_lang: str, dest_lang: str) -> str:
        """Translate using Google Translate API."""
        logger.debug(f"OnlineTranslation request: '{text[:50]}...' [{src_lang} -> {dest_lang}]")
        try:
            from googletrans import Translator  # noqa: F401 — confirm installed
        except ImportError:
            logger.error("googletrans library not installed")
            raise RuntimeError("googletrans library not installed. Install with: pip install googletrans==4.0.0-rc1")

        if self._is_async_variant():
            try:
                result = self._run_async(self._translate_async(text, src_lang, dest_lang))
            except Exception:
                self._reset_async_translator()
                raise
            logger.info(f"Online translation completed: '{text[:30]}...' -> '{result[:30]}...'")
            return result

        # Sync variant — reuse per-thread httpx.Client
        try:
            result = self._get_translator().translate(text, src=src_lang, dest=dest_lang)
            translated = self._extract_translation_text(result)
            logger.info(f"Online translation completed: '{text[:30]}...' -> '{translated[:30]}...'")
            return translated
        except Exception as e:
            self._reset_translator()
            logger.debug(f"Online translation failed for '{text[:30]}...': {e}")
            raise

    async def _translate_async(self, text: str, src_lang: str, dest_lang: str) -> str:
        """Translate using the persistent per-thread Translator (no per-call create/destroy)."""
        trans = await self._get_tls_async_translator()
        result = await trans.translate(text, src=src_lang, dest=dest_lang)
        return self._extract_translation_text(result)

    def translate_batch(self, texts: list[str], src_lang: str, dest_lang: str) -> list[str]:
        """Translate multiple texts. For online mode individual tasks are used (batch API is unreliable)."""
        if not texts:
            return []

        logger.debug(f"Online batch translation: {len(texts)} texts [{src_lang} -> {dest_lang}]")
        try:
            from googletrans import Translator  # noqa: F401 — confirm installed
        except ImportError:
            logger.error("googletrans library not installed")
            raise RuntimeError("googletrans library not installed. Install with: pip install googletrans==4.0.0-rc1")

        if self._is_async_variant():
            try:
                result = self._run_async(self._translate_batch_async(texts, src_lang, dest_lang))
            except Exception:
                self._reset_async_translator()
                raise
            logger.debug(f"Online batch translation completed: {len(result)} translations")
            return result

        # Sync variant — reuse per-thread httpx.Client
        try:
            results = self._get_translator().translate(texts, src=src_lang, dest=dest_lang)
            if not isinstance(results, list):
                results = [results]
            translations = [self._extract_translation_text(r) for r in results]
            logger.debug(f"Online batch translation completed: {len(translations)} translations")
            return translations
        except Exception as e:
            self._reset_translator()
            raise

    async def _translate_batch_async(self, texts: list[str], src_lang: str, dest_lang: str) -> list[str]:
        """Batch translate using the persistent per-thread Translator."""
        trans = await self._get_tls_async_translator()
        results = await trans.translate(texts, src=src_lang, dest=dest_lang)
        if not isinstance(results, list):
            results = [results]
        return [self._extract_translation_text(r) for r in results]

    def _extract_translation_text(self, result):
        """Extract translated text from googletrans result object."""
        translated_text = getattr(result, "text", None)
        if translated_text is None:
            raise RuntimeError(f"Unexpected translation result type: {type(result).__name__}")
        return translated_text

    def is_available(self) -> bool:
        """Check if googletrans is installed."""
        try:
            import googletrans
            return True
        except ImportError:
            return False

    def get_name(self) -> str:
        return "Online"


class OfflineTranslationBackend(TranslationBackend):
    """Argostranslate backend for offline translation."""

    def __init__(self):
        self._initialized = False
        self._models_downloaded = False

    def translate(self, text: str, src_lang: str, dest_lang: str) -> str:
        """Translate using argostranslate offline models."""
        try:
            import argostranslate.package
            import argostranslate.translate
        except ImportError:
            raise RuntimeError(
                "argostranslate library not installed. Install with: pip install argostranslate"
            )

        # Lazy initialization - only load models on first use
        if not self._initialized:
            self._initialize_models(src_lang, dest_lang)

        # Perform translation
        try:
            translated = argostranslate.translate.translate(text, src_lang, dest_lang)
            if translated is None or translated == "":
                raise RuntimeError("Translation returned empty result")
            return translated
        except Exception as e:
            raise RuntimeError(f"Offline translation failed: {str(e)}")

    def _initialize_models(self, src_lang: str, dest_lang: str):
        """
        Initialize argostranslate and download models if needed.
        This is called lazily on first translation to avoid startup delay.
        """
        import argostranslate.package
        import argostranslate.translate

        # Update package index
        try:
            argostranslate.package.update_package_index()
        except Exception as e:
            raise RuntimeError(
                f"Failed to update package index. Check internet connection: {str(e)}"
            )

        # Get available packages
        available_packages = argostranslate.package.get_available_packages()

        # Find the package for our language pair
        package_to_install = None
        for pkg in available_packages:
            if pkg.from_code == src_lang and pkg.to_code == dest_lang:
                package_to_install = pkg
                break

        if package_to_install is None:
            raise RuntimeError(
                f"No translation model found for {src_lang} -> {dest_lang}. "
                f"Available language pairs may not include this combination."
            )

        # Check if package is already installed
        installed_packages = argostranslate.package.get_installed_packages()
        already_installed = any(
            p.from_code == src_lang and p.to_code == dest_lang
            for p in installed_packages
        )

        # Download and install if needed
        if not already_installed:
            try:
                download_path = package_to_install.download()
                argostranslate.package.install_from_path(download_path)
                self._models_downloaded = True
            except Exception as e:
                raise RuntimeError(
                    f"Failed to download translation models. Check internet connection: {str(e)}"
                )

        self._initialized = True

    def is_available(self) -> bool:
        """Check if argostranslate is installed."""
        try:
            import argostranslate.package
            import argostranslate.translate
            return True
        except ImportError:
            return False

    def get_name(self) -> str:
        return "Offline"

    def models_were_downloaded(self) -> bool:
        """Check if models were downloaded during initialization."""
        return self._models_downloaded


# Wider than the models' default of 4, which picked "heat driving" for "conducción del
# calor" in a long sentence. About 40% slower on a sentence.
_BEAM_SIZE = 8


class _TorchMarianEngine:
    """MarianMT through transformers/torch: the slow path, used when CTranslate2 isn't available."""

    def __init__(self, tokenizer, model, device: str):
        self.tokenizer = tokenizer
        self.model = model
        self.device = device

    def translate(self, texts: list[str]) -> list[str]:
        import torch

        encoded = self.tokenizer(texts, return_tensors="pt", padding=True, truncation=True, max_length=512)
        encoded = {k: v.to(self.device) for k, v in encoded.items()}
        with torch.no_grad():
            translated_tokens = self.model.generate(**encoded, num_beams=_BEAM_SIZE)
        return self.tokenizer.batch_decode(translated_tokens, skip_special_tokens=True)


class _CT2MarianEngine:
    """MarianMT converted to CTranslate2 (int8): about 4x faster on CPU, loads in about a second.

    Tokenizes with the model's own SentencePiece files, so torch and transformers are
    never imported once the model has been converted.
    """

    BEAM_SIZE = _BEAM_SIZE
    MAX_LENGTH = 512

    def __init__(self, model_dir: Path):
        import ctranslate2
        import sentencepiece

        device = "cuda" if ctranslate2.get_cuda_device_count() > 0 else "cpu"
        # "default" keeps the int8 weights, or the nearest type the device supports.
        self.translator = ctranslate2.Translator(str(model_dir), device=device, compute_type="default")
        self.device = device
        self.source_sp = sentencepiece.SentencePieceProcessor(model_file=str(model_dir / "source.spm"))
        self.target_sp = sentencepiece.SentencePieceProcessor(model_file=str(model_dir / "target.spm"))

    def translate(self, texts: list[str]) -> list[str]:
        batch = [self.source_sp.encode(text, out_type=str) + ["</s>"] for text in texts]
        results = self.translator.translate_batch(
            batch,
            beam_size=self.BEAM_SIZE,
            max_input_length=self.MAX_LENGTH,
            max_decoding_length=self.MAX_LENGTH,
        )
        return [self.target_sp.decode(result.hypotheses[0]) for result in results]

    def alternatives(self, text: str) -> list[str]:
        """Every hypothesis the beam search ends with for *text*, best first."""
        result = self.translator.translate_batch(
            [self.source_sp.encode(text, out_type=str) + ["</s>"]],
            beam_size=self.BEAM_SIZE,
            num_hypotheses=self.BEAM_SIZE,
            max_input_length=self.MAX_LENGTH,
            max_decoding_length=self.MAX_LENGTH,
        )[0]
        return [self.target_sp.decode(tokens) for tokens in result.hypotheses]


_CT2_REQUIRED_FILES = ("model.bin", "source.spm", "target.spm")

# The Helsinki-NLP repos ship only old-format PyTorch pickles, which current
# torch/transformers refuse to load. These are the safetensors copies made by
# Hugging Face's conversion bot (open pull requests), pinned to exact commits.
_SAFETENSORS_REVISIONS = {
    "Helsinki-NLP/opus-mt-es-en": "725b7965a8cac11ebe80ea671e72e0b7e8b28a9f",
    "Helsinki-NLP/opus-mt-ja-en": "7e57f9dd9714983703666445b3f74c5639e0744a",
    "Helsinki-NLP/opus-mt-fr-en": "25dae73a7f59379147b2da71deeab6462132e7b8",
    "Helsinki-NLP/opus-mt-it-en": "d43c8316fd1645309b94b88ec52b13e505cc91d9",
    "Helsinki-NLP/opus-mt-zh-en": "badebd2bdd4cdfde141a969df82a0f2c4e3b1dfe",
}


def _pinned(model_name: str) -> dict:
    """``revision=`` keyword for models that need a specific commit."""
    revision = _SAFETENSORS_REVISIONS.get(model_name)
    return {"revision": revision} if revision else {}


class MarianMTTranslationBackend(TranslationBackend):
    """Offline translation with the Helsinki-NLP MarianMT models.

    Runs them through CTranslate2 when it is installed: the Hugging Face model is
    converted to int8 once per language pair (cached under *ct2_cache_dir*) and later
    sessions load the converted copy directly. Without CTranslate2, or if the
    conversion fails, it falls back to transformers/torch.
    """

    def __init__(self, ct2_cache_dir: Path | None = None):
        self._models = {}  # Cache: {"{src}-{tgt}": engine with .translate(texts)}
        self._model_locks = {}  # Thread safety: {"{src}-{tgt}": Lock}
        self._global_lock = threading.Lock()
        self._device_name: str | None = None
        self._ct2_cache_dir = ct2_cache_dir

    @property
    def _device(self) -> str:
        """Best torch device, detected on first use (importing torch takes seconds)."""
        if self._device_name is None:
            self._device_name = self._determine_device()
        return self._device_name

    def preload(self, src_lang: str, dest_lang: str) -> None:
        """Load the model for a language pair now so the first translation is fast."""
        self._get_or_load_model(src_lang, dest_lang)

    def _determine_device(self) -> str:
        """Detect the best available device for inference."""
        try:
            import torch

            if torch.cuda.is_available():
                return "cuda"
            elif hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
                return "mps"
            else:
                return "cpu"
        except ImportError:
            return "cpu"

    def _get_model_name(self, src_lang: str, dest_lang: str) -> str:
        """Generate MarianMT model name for language pair."""
        # Special case: Japanese uses "jap" not "ja"
        src_code = "jap" if src_lang == "jap" else src_lang
        dest_code = "jap" if dest_lang == "jap" else dest_lang
        # opus-mt-jap-en was trained on Bible text; ja-en handles everyday dialogue.
        if (src_code, dest_code) == ("jap", "en"):
            src_code = "ja"

        return f"Helsinki-NLP/opus-mt-{src_code}-{dest_code}"

    def _get_or_load_model(self, src_lang: str, dest_lang: str):
        """
        Load or retrieve cached model for language pair.
        Thread-safe lazy loading with per-model locks.

        Returns:
            The engine for the pair (an object with ``translate(texts) -> list[str]``).
        """
        pair_key = f"{src_lang}-{dest_lang}"

        # Fast path: model already loaded
        if pair_key in self._models:
            logger.debug(f"MarianMT model cache HIT: {pair_key}")
            return self._models[pair_key]

        # Acquire global lock for model loading
        with self._global_lock:
            # Double-check after acquiring lock
            if pair_key in self._models:
                logger.debug(f"MarianMT model cache HIT (after lock): {pair_key}")
                return self._models[pair_key]

            model_name = self._get_model_name(src_lang, dest_lang)
            engine = self._load_ct2_engine(model_name) or self._load_torch_engine(model_name)
            self._models[pair_key] = engine
            self._model_locks[pair_key] = threading.Lock()
            return engine

    # ---- CTranslate2 (fast path) -----------------------------------------
    def _ct2_model_dir(self, model_name: str) -> Path:
        if self._ct2_cache_dir is None:
            from immersion_app.core.paths import CT2_MODEL_DIR

            self._ct2_cache_dir = CT2_MODEL_DIR
        return Path(self._ct2_cache_dir) / f"{model_name.rsplit('/', 1)[-1]}-int8"

    def _load_ct2_engine(self, model_name: str):
        """The CTranslate2 engine for the pair, or None to fall back to torch."""
        try:
            import ctranslate2  # noqa: F401
            import sentencepiece  # noqa: F401
        except ImportError:
            logger.info("ctranslate2 not installed; using the slower transformers/torch MarianMT path")
            return None
        model_dir = self._ct2_model_dir(model_name)
        try:
            if not all((model_dir / name).exists() for name in _CT2_REQUIRED_FILES):
                self._convert_to_ct2(model_name, model_dir)
            engine = _CT2MarianEngine(model_dir)
        except Exception as e:
            logger.warning(f"CTranslate2 unavailable for {model_name} ({e}); using transformers/torch")
            return None
        logger.info(f"MarianMT model loaded with CTranslate2: {model_name} on {engine.device}")
        return engine

    @staticmethod
    def _convert_to_ct2(model_name: str, model_dir: Path) -> None:
        """Convert the Hugging Face model to int8 once (downloads it first if needed)."""
        import shutil

        from ctranslate2.converters import TransformersConverter

        logger.info(f"Converting {model_name} for CTranslate2 (one time, may download the model)")
        model_dir.parent.mkdir(parents=True, exist_ok=True)
        staging = model_dir.with_name(model_dir.name + ".partial")
        shutil.rmtree(staging, ignore_errors=True)
        TransformersConverter(model_name, copy_files=["source.spm", "target.spm"], **_pinned(model_name)).convert(
            str(staging), quantization="int8", force=True
        )
        shutil.rmtree(model_dir, ignore_errors=True)
        staging.replace(model_dir)  # only a complete conversion ever lands at model_dir

    # ---- transformers/torch (fallback) -----------------------------------
    def _load_torch_engine(self, model_name: str):
        try:
            from transformers import MarianMTModel, MarianTokenizer
            import torch  # noqa: F401
        except ImportError:
            logger.error("transformers or torch not installed")
            raise RuntimeError(
                "transformers or torch not installed. Install with: "
                "pip install transformers torch sentencepiece sacremoses"
            )

        try:
            # Download and load model (auto-downloads to ~/.cache/huggingface/hub/)
            logger.info(f"Loading MarianMT model: {model_name} (device: {self._device})")
            tokenizer = MarianTokenizer.from_pretrained(model_name, **_pinned(model_name))
            model = MarianMTModel.from_pretrained(model_name, **_pinned(model_name))
            model = model.to(self._device)
            model.eval()  # Set to evaluation mode
            logger.info(f"MarianMT model loaded successfully: {model_name} on {self._device}")
            return _TorchMarianEngine(tokenizer, model, self._device)
        except Exception as e:
            logger.error(f"Failed to load MarianMT model {model_name}: {e}", exc_info=True)
            raise RuntimeError(
                f"Failed to load model {model_name}. "
                f"Ensure internet connection for first download or try online mode. "
                f"Error: {str(e)}"
            )

    def _translate_with_model(self, texts: list[str], src_lang: str, dest_lang: str) -> list[str]:
        """Translate a batch of texts with the pair's engine (one call at a time per model)."""
        if not texts:
            return []

        engine = self._get_or_load_model(src_lang, dest_lang)
        with self._model_locks[f"{src_lang}-{dest_lang}"]:
            normalized = [_normalize_casing(text, src_lang) for text in texts]
            translated = engine.translate(normalized)
            return [_restore_casing(*item) for item in zip(texts, normalized, translated)]

    def alternatives(self, text: str, src_lang: str, dest_lang: str) -> list[str]:
        """Candidate translations of *text*, best first; empty on the torch fallback."""
        engine = self._get_or_load_model(src_lang, dest_lang)
        if not hasattr(engine, "alternatives"):
            return []
        normalized = _normalize_casing(text, src_lang)
        with self._model_locks[f"{src_lang}-{dest_lang}"]:
            candidates = engine.alternatives(normalized)
        return [_restore_casing(text, normalized, candidate) for candidate in candidates]

    def translate(self, text: str, src_lang: str, dest_lang: str) -> str:
        """
        Translate text from source language to destination language.

        Args:
            text: Text to translate
            src_lang: Source language code (e.g., 'es', 'jap')
            dest_lang: Destination language code (e.g., 'en')

        Returns:
            Translated text
        """
        if not text or not text.strip():
            return ""

        logger.debug(f"MarianMT translation: '{text[:50]}...' [{src_lang} -> {dest_lang}]")
        try:
            # Use batch translation with single item
            translations = self._translate_with_model([text], src_lang, dest_lang)
            result = translations[0] if translations else ""
            logger.info(f"MarianMT translation completed: '{text[:30]}...' -> '{result[:30]}...'")
            return result
        except Exception as e:
            logger.error(f"MarianMT translation failed for '{text[:30]}...': {e}", exc_info=True)
            raise RuntimeError(f"MarianMT translation failed: {str(e)}")

    def translate_batch(self, texts: list[str], src_lang: str, dest_lang: str) -> list[str]:
        """
        Translate multiple texts in a single batch request.
        This is 3-5x faster than individual translations.

        Args:
            texts: List of texts to translate
            src_lang: Source language code
            dest_lang: Destination language code

        Returns:
            List of translated texts in the same order as input
        """
        if not texts:
            return []

        logger.info(f"MarianMT batch translation: {len(texts)} texts [{src_lang} -> {dest_lang}]")
        try:
            result = self._translate_with_model(texts, src_lang, dest_lang)
            logger.info(f"MarianMT batch translation completed: {len(result)} translations")
            return result
        except Exception as e:
            # Fallback: if batch fails, translate one by one
            logger.warning(f"MarianMT batch translation failed, falling back to individual requests: {e}")
            return [self.translate(text, src_lang, dest_lang) for text in texts]

    def clear_model_cache(self):
        """
        Clear all cached models from memory.
        Call this when changing languages to free up memory.
        """
        logger.info(f"Clearing MarianMT model cache ({len(self._models)} models)")
        self._models.clear()
        self._model_locks.clear()
        gc.collect()

        # Free GPU memory only if the torch path ever ran on CUDA (don't import torch for it).
        if self._device_name == "cuda":
            try:
                import torch

                torch.cuda.empty_cache()
            except ImportError:
                pass

        logger.info("MarianMT model cache cleared")

    def is_available(self) -> bool:
        """Check if transformers and torch are installed."""
        try:
            import transformers
            import torch
            import sentencepiece
            import sacremoses
            return True
        except ImportError:
            return False

    def get_name(self) -> str:
        return "MarianMT"
