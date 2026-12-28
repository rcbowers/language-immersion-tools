"""Tests for TranslationService state handling: staleness, upgrades, prefetch, availability."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from immersion_app.core import online_prefetch as op
from immersion_app.core import translation_service as ts


class _Pool:
    def __init__(self):
        self.tasks = []
        self.cleared = False
        self.waited = None

    def start(self, task):
        self.tasks.append(task)

    def run_all(self):
        tasks, self.tasks = self.tasks, []
        for task in tasks:
            task.run()

    def clear(self):
        self.cleared = True
        self.tasks.clear()

    def waitForDone(self, ms):
        self.waited = ms


class _Backend:
    def __init__(self, fail_on=(), batch=True):
        self.fail_on = set(fail_on)
        self.calls = []
        self.batch_calls = []
        self.cache_cleared = False
        if batch:
            self.translate_batch = self._translate_batch

    def translate(self, text, src, dest):
        self.calls.append((text, src, dest))
        if text in self.fail_on:
            raise RuntimeError(f"cannot translate {text}")
        return f"<{text}>"

    def _translate_batch(self, texts, src, dest):
        self.batch_calls.append((list(texts), src, dest))
        return [f"<{t}>" for t in texts]

    def clear_model_cache(self):
        self.cache_cleared = True


class _Recorder:
    def __init__(self, signal):
        self.calls = []
        signal.connect(lambda *args: self.calls.append(args))


@pytest.fixture
def pools():
    return _Pool(), _Pool()


@pytest.fixture
def service(pools):
    main_pool, prefetch_pool = pools
    service = ts.TranslationService("es", "en", mode="online", thread_pool=main_pool)
    service._prefetch_pool = prefetch_pool
    service._online_backend = _Backend()
    service._offline_backend = _Backend()
    return service


# --- request lifecycle ---------------------------------------------------


def test_empty_text_is_ignored(service, pools):
    assert service.translate_async("") is None
    assert pools[0].tasks == []


def test_visible_request_runs_on_main_pool_and_caches(service, pools):
    ready = _Recorder(service.translation_ready)
    request_id = service.translate_async("hola")
    assert request_id == 1 and len(pools[0].tasks) == 1 and not pools[1].tasks
    pools[0].run_all()
    assert ready.calls == [(1, "hola", "<hola>", True)]
    assert service.cached_translation("hola") == "<hola>"
    assert service._translation_requests == {} and service._translation_requests_by_key == {}


def test_prefetch_request_uses_prefetch_pool(service, pools):
    service.translate_async("hola", visible=False)
    assert len(pools[1].tasks) == 1 and not pools[0].tasks


def test_visible_request_upgrades_inflight_prefetch(service, pools):
    ready = _Recorder(service.translation_ready)
    first = service.translate_async("hola", visible=False)
    second = service.translate_async("hola", visible=True)
    assert first == second
    assert len(pools[1].tasks) == 1 and not pools[0].tasks  # no duplicate task
    pools[1].run_all()
    assert ready.calls == [(first, "hola", "<hola>", True)]  # delivered as visible


def test_prefetch_request_does_not_downgrade_visible(service, pools):
    service.translate_async("hola", visible=True)
    assert service.translate_async("hola", visible=False) == 1
    assert service._translation_requests[1]["visible"] is True


def test_cached_text_emits_immediately_with_id_zero(service, pools):
    service.translation_cache[("es", "en", "hola")] = "hello"
    ready = _Recorder(service.translation_ready)
    assert service.translate_async("hola", visible=False) == 0
    assert ready.calls == [(0, "hola", "hello", False)]
    assert pools[0].tasks == [] and pools[1].tasks == []


def test_each_mode_uses_only_its_own_translator_and_codes(service):
    service.set_languages("ja", "zh")
    offline, online = _Backend(), _Backend()
    service._offline_backend, service._online_backend = offline, online
    service.translate("x")
    assert online.calls == [("x", "ja", "zh-cn")] and offline.calls == []
    service.set_mode("offline")
    service.translate("y")
    assert offline.calls == [("y", "jap", "zh")] and len(online.calls) == 1


def test_offline_only_never_goes_online(service, pools):
    offline, online = _Backend(fail_on={"hola"}), _Backend()
    service._offline_backend, service._online_backend = offline, online
    service.set_mode("offline")
    failed = _Recorder(service.translation_failed)
    service.translate_async("hola")
    pools[0].run_all()
    service.prefetch_async(["hola"])
    offline._translate_batch = offline.translate_batch = lambda *a: (_ for _ in ()).throw(RuntimeError("no model"))
    pools[1].run_all()
    assert failed.calls[0][2] == "cannot translate hola"
    assert online.calls == [] and online.batch_calls == [] and service.online_prefetcher._waiting == []


def test_set_mode_emits(service):
    changed = _Recorder(service.mode_changed)
    service.set_mode("offline")
    assert changed.calls == [("offline",)] and service.translation_mode == "offline"


# --- staleness -----------------------------------------------------------


def test_language_change_drops_late_success(service, pools):
    ready = _Recorder(service.translation_ready)
    service.translate_async("hola")
    task = pools[0].tasks.pop()
    service.set_languages("fr", "en")  # clears cache, bumps context version
    task.run()  # the old result arrives late
    assert ready.calls == []
    assert service.translation_cache == {}
    assert service._translation_requests_by_key == {}  # key freed, not leaked


def test_language_change_drops_late_failure(service, pools):
    service._online_backend = _Backend(fail_on={"hola"})
    failed = _Recorder(service.translation_failed)
    service.translate_async("hola")
    task = pools[0].tasks.pop()
    service.set_languages("fr", "en")
    task.run()
    assert failed.calls == []


def test_set_languages_clears_cache_and_backends(service):
    service.translation_cache[("es", "en", "x")] = "y"
    version = service._translation_context_version
    service.set_languages("it", "en")
    assert service.translation_cache == {}
    assert service._translation_context_version == version + 1
    assert service._online_backend is None and service._offline_backend is None


def test_unknown_request_result_is_ignored(service):
    ready = _Recorder(service.translation_ready)
    failed = _Recorder(service.translation_failed)
    service._on_translation_done(99, "x", "y", True)
    service._on_translation_failed(99, "x", "err", True)
    assert ready.calls == [] and failed.calls == []


# --- failure paths -------------------------------------------------------


def test_failure_carries_visible_flag_and_frees_request(service, pools):
    service._online_backend = _Backend(fail_on={"hola", "adios"})
    failed = _Recorder(service.translation_failed)
    service.translate_async("hola", visible=True)
    service.translate_async("adios", visible=False)
    pools[0].run_all()
    pools[1].run_all()
    assert failed.calls[0] == (1, "hola", "cannot translate hola", True)
    assert failed.calls[1] == (2, "adios", "cannot translate adios", False)
    assert service._translation_requests == {} and service._translation_requests_by_key == {}
    assert service.translation_cache == {}


def test_failed_request_can_be_retried(service, pools):
    service._online_backend = _Backend(fail_on={"hola"})
    service.translate_async("hola")
    pools[0].run_all()
    service._online_backend.fail_on.clear()  # backend recovers
    ready = _Recorder(service.translation_ready)
    new_id = service.translate_async("hola")
    assert new_id == 2  # a genuinely new request, not the dead one
    pools[0].run_all()
    assert ready.calls == [(2, "hola", "<hola>", True)]


# --- prefetch ------------------------------------------------------------


def test_prefetch_disabled_does_nothing(service, pools):
    service.set_prefetch_enabled(False)
    service.prefetch_async(["a", "b"])
    assert pools[0].tasks == [] and pools[1].tasks == []


def test_online_prefetch_sends_one_batch_of_unknown_words(service, pools):
    service.prefetch_async(["a", "Casa", "b", "a", ""], known={"casa"})
    assert pools[0].tasks == [] and pools[1].tasks == []  # the page has to stay open for a moment
    service.online_prefetcher._send_next()
    batch_ready = _Recorder(service.batch_ready)
    pools[1].run_all()
    assert service._online_backend.batch_calls == [(["a", "b"], "es", "en")]
    assert batch_ready.calls == [(["a", "b"], ["<a>", "<b>"])]
    assert service.cached_translation("a") == "<a>"


def test_prefetch_skips_cached_and_inflight(service, pools):
    service.translation_cache[("es", "en", "cached")] = "x"
    service.translate_async("inflight")
    service.prefetch_async(["cached", "inflight", "new"])
    assert service.online_prefetcher._waiting == ["new"]


def test_prefetch_with_nothing_to_fetch_starts_no_work(service, pools):
    service.translation_cache[("es", "en", "a")] = "x"
    service.prefetch_async(["a", ""])
    service.online_prefetcher._send_next()
    assert pools[0].tasks == [] and pools[1].tasks == []


def test_failed_offline_batch_continues_online_without_known_words(pools):
    service = ts.TranslationService("es", "en", thread_pool=pools[0])
    service._prefetch_pool = pools[1]
    offline, online = _Backend(), _Backend()
    offline.preload = lambda *codes: (_ for _ in ()).throw(RuntimeError("no pack"))
    service._offline_backend, service._online_backend = offline, online
    service.prefetch_async(["casa", "perro"], known={"casa"})
    pools[1].run_all()
    assert service.online_prefetcher._waiting == ["perro"]
    assert online.calls == []  # nothing is sent word by word


def test_a_busy_service_pauses_prefetching(service, pools):
    service._online_backend.fail_on = {"hola"}
    service._online_backend.translate = lambda *a: (_ for _ in ()).throw(RuntimeError('Unexpected status code "429"'))
    service.translate_async("hola")
    pools[0].run_all()
    assert service.online_prefetcher._pause_s == op.FIRST_PAUSE_S


def test_deepl_translates_only_clicks(service, pools):
    service.set_deepl_key("k:fx")
    service.prefetch_async(["a"])
    assert service.online_prefetcher._waiting == [] and service.uses_google is False
    assert type(service._online_backend).__name__ == "DeepLBackend"
    service.set_deepl_key("")
    service._get_translation_backend()
    assert type(service._online_backend).__name__ == "OnlineTranslationBackend"


# --- tasks ---------------------------------------------------------------


def test_translate_task_success_and_failure():
    ok = ts.TranslateTask(3, "hola", "es", "en", _Backend(), True)
    done = _Recorder(ok.signals.finished)
    ok.run()
    assert done.calls == [(3, "hola", "<hola>", True)]
    bad = ts.TranslateTask(4, "hola", "es", "en", _Backend(fail_on={"hola"}), False)
    failed = _Recorder(bad.signals.failed)
    bad.run()
    assert failed.calls == [(4, "hola", "cannot translate hola", False)]


# --- availability --------------------------------------------------------


def test_availability_probe_exception_becomes_false_for_that_mode():
    def probe(mode):
        if mode == "online":
            raise RuntimeError("no network stack")
        return True

    task = ts.AvailabilityTask(probe=probe)
    done = _Recorder(task.signals.finished)
    task.run()
    assert done.calls == [({"online": False, "offline": True},)]


def test_check_availability_async_updates_state_and_emits(service, pools, monkeypatch):
    monkeypatch.setattr(ts, "probe_mode_available", lambda mode: mode == "offline")
    real_init = ts.AvailabilityTask.__init__

    def init(self, probe=None):  # default arg was bound at import time; force the patched probe
        real_init(self, probe=ts.probe_mode_available)

    monkeypatch.setattr(ts.AvailabilityTask, "__init__", init)
    changed = _Recorder(service.availability_changed)
    assert service.availability == {"online": None, "offline": None}
    service.check_availability_async()
    pools[0].run_all()
    assert service.availability == {"online": False, "offline": True}
    assert changed.calls == [({"online": False, "offline": True},)]


def test_probe_offline_requires_all_packages(monkeypatch):
    present = {"transformers", "torch", "sentencepiece"}
    monkeypatch.setattr(ts.importlib.util, "find_spec", lambda name: object() if name in present else None)
    assert ts.probe_mode_available("offline") is True
    present.discard("sentencepiece")
    assert ts.probe_mode_available("offline") is False
    present.clear()
    assert ts.probe_mode_available("offline") is False


def test_probe_offline_is_satisfied_by_a_language_pack(monkeypatch):
    monkeypatch.setattr(ts.importlib.util, "find_spec", lambda name: None)
    monkeypatch.setattr(ts, "is_installed", lambda *pair: pair == ("es", "en"))
    assert ts.probe_mode_available("offline", "es", "en") is True
    assert ts.probe_mode_available("offline", "fr", "en") is False


def test_probe_offline_never_imports_torch(monkeypatch):
    import sys

    monkeypatch.delitem(sys.modules, "torch", raising=False)
    monkeypatch.setattr(ts.importlib.util, "find_spec", lambda name: object())
    ts.probe_mode_available("offline")
    assert "torch" not in sys.modules


def test_probe_online_false_without_network(monkeypatch):
    def refuse(*a, **k):
        raise OSError("unreachable")

    monkeypatch.setattr(ts.socket, "create_connection", refuse)
    assert ts.probe_mode_available("online") is False


def test_probe_online_checks_backend_when_network_up(monkeypatch):
    class _Conn:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    monkeypatch.setattr(ts.socket, "create_connection", lambda *a, **k: _Conn())
    monkeypatch.setattr(ts.OnlineTranslationBackend, "is_available", lambda self: True)
    assert ts.probe_mode_available("online") is True
    monkeypatch.setattr(ts.OnlineTranslationBackend, "is_available", lambda self: False)
    assert ts.probe_mode_available("online") is False


# --- shutdown ------------------------------------------------------------


def test_shutdown_disables_prefetch_and_clears_pool(service, pools):
    service.translate_async("queued", visible=False)
    service.shutdown(timeout_ms=123)
    assert service.prefetch_enabled is False
    assert pools[1].cleared is True and pools[1].waited == 123
    service.prefetch_async(["more"])
    assert pools[1].tasks == []


def test_real_prefetch_pool_is_limited_to_two_threads():
    service = ts.TranslationService("es", "en")
    assert service._prefetch_pool.maxThreadCount() == 2


def test_automatic_uses_offline_and_shares_cache_across_workers(pools):
    main, prefetch = pools
    service = ts.TranslationService("es", "en", thread_pool=main)
    service._prefetch_pool = prefetch
    offline, online = _Backend(), _Backend()
    service._offline_backend, service._online_backend = offline, online
    backends = _Recorder(service.backend_changed)
    assert service.translate("hola") == "<hola>"
    assert service.translate_async("hola") == 0
    assert main.tasks == []
    assert service.block_translator([["hola", "adios"]])() == "<hola> <adios>"
    assert [call[0] for call in offline.calls] == ["hola", "adios"]
    assert online.calls == []
    assert backends.calls == [("offline",)]


def test_automatic_falls_back_to_online_for_language_pair(pools):
    service = ts.TranslationService("es", "en", thread_pool=pools[0])
    offline, online = _Backend(fail_on={"hola"}), _Backend()
    service._offline_backend, service._online_backend = offline, online
    assert service.translate("hola") == "<hola>"
    assert service.active_backend == "online"
    assert service.translate("adios") == "<adios>"
    assert [call[0] for call in offline.calls] == ["hola", "adios"]
    assert [call[0] for call in online.calls] == ["hola"]
    assert service.active_backend == "offline"


def test_automatic_failure_does_not_cache_unusable_translation(pools):
    service = ts.TranslationService("es", "en", thread_pool=pools[0])
    service._offline_backend = _Backend(fail_on={"hola"})
    service._online_backend = _Backend(fail_on={"hola"})
    failed = _Recorder(service.translation_failed)
    service.translate_async("hola")
    pools[0].run_all()
    assert "Offline translation failed" in failed.calls[0][2]
    assert "online fallback failed" in failed.calls[0][2]
    assert service.cached_translation("hola") is None


def test_automatic_old_worker_cannot_change_new_language_cache_or_status(pools):
    service = ts.TranslationService("es", "en", thread_pool=pools[0])
    service._offline_backend, service._online_backend = _Backend(), _Backend()
    service.translate_async("hola")
    service.set_languages("fr", "en")
    pools[0].run_all()
    assert service.translation_cache == {}
    assert service.active_backend is None


def test_automatic_prefetch_uses_batch_and_shares_results(pools):
    service = ts.TranslationService("es", "en", thread_pool=pools[0])
    service._prefetch_pool = pools[1]
    offline, online = _Backend(), _Backend()
    service._offline_backend, service._online_backend = offline, online
    service.prefetch_async(["hola", "adios"])
    pools[1].run_all()
    assert offline.batch_calls[0][0] == ["hola", "adios"]
    assert service.translate("hola") == "<hola>"
    assert offline.calls == []


def test_unavailable_local_model_is_not_reloaded_for_every_word(pools):
    service = ts.TranslationService("es", "en", thread_pool=pools[0])
    offline, online = _Backend(), _Backend()
    attempts = []

    def unavailable(*codes):
        attempts.append(codes)
        raise RuntimeError("model unavailable")

    offline.preload = unavailable
    service._offline_backend, service._online_backend = offline, online
    assert service.translate("hola") == "<hola>"
    assert service.translate("adios") == "<adios>"
    assert attempts == [("es", "en")]
    assert offline.calls == []
    assert len(online.calls) == 2


def test_same_source_and_target_language_is_explained():
    from immersion_app.core.fallback_translator import AutomaticBackend

    backend = AutomaticBackend(None, None, "en", "en", lambda _mode: None, {})
    with pytest.raises(RuntimeError, match="both English"):
        backend.translate("Hola")


def test_a_word_gets_the_meaning_its_sentence_uses(pools):
    main, _prefetch = pools
    service = ts.TranslationService("es", "en", thread_pool=main)
    texts = {"banco": "bank", "Se sentó en el banco.": "He sat on the bench."}
    offline = SimpleNamespace(
        translate=lambda text, *_codes: texts[text], alternatives=lambda *_: ["bank", "Bench", "bench"])
    service._offline_backend, service._online_backend = offline, _Backend()
    translate = service.word_translator([["Se sentó en el banco."]])
    assert translate("banco") == "bench"

    def broken(*_args):
        raise RuntimeError("no alternatives")

    offline.alternatives = broken
    assert translate("banco") == "bank"


def test_a_word_translated_online_is_left_as_it_is(pools):
    main, _prefetch = pools
    service = ts.TranslationService("es", "en", mode="online", thread_pool=main)
    service._online_backend = online = _Backend()
    assert service.word_translator([["Se sentó en el banco."]])("banco") == "<banco>"
    assert [call[0] for call in online.calls] == ["banco"]
