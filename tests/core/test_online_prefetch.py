"""Pacing of background translation over the internet."""

from __future__ import annotations

import pytest

from immersion_app.core import online_prefetch as op


@pytest.fixture
def pacer(qapp):
    now, sent = [0.0], []
    pacer = op.OnlinePrefetcher(sent.append, clock=lambda: now[0])
    pacer.now, pacer.sent = now, sent
    return pacer


def test_twenty_quick_page_turns_send_only_the_last_page(qtbot, pacer):
    for page in range(20):
        pacer.request([f"word{page}"])
    assert pacer.sent == []
    qtbot.waitUntil(lambda: pacer.sent == [["word19"]], timeout=3000)


def test_batches_are_limited_and_one_at_a_time(pacer):
    pacer.request([f"w{i}" for i in range(50)] + ["with\nbreak"])
    pacer._send_next()
    pacer._send_next()  # the first is still under way
    assert [len(batch) for batch in pacer.sent] == [op.BATCH_TEXTS]
    pacer.succeeded()
    assert pacer._timer.interval() == op.BETWEEN_BATCHES_MS
    pacer._send_next()
    assert [len(batch) for batch in pacer.sent] == [op.BATCH_TEXTS, 10]
    pacer.succeeded()
    pacer.request(["x" * 600, "y" * 600])
    pacer._send_next()
    assert len(pacer.sent[-1]) == 1


def test_errors_pause_longer_each_time_and_success_resets(pacer):
    pacer.request(["a"])
    pacer._send_next()
    pacer.failed()
    pacer.request(["b"])
    assert pacer._timer.interval() == op.FIRST_PAUSE_S * 1000
    pacer.now[0] = op.FIRST_PAUSE_S
    pacer._send_next()
    pacer.failed()
    pacer.request(["c"])
    assert pacer._timer.interval() == 2 * op.FIRST_PAUSE_S * 1000
    for _ in range(10):
        pacer.back_off()
    assert pacer._pause_s == op.LONGEST_PAUSE_S
    pacer._send_next()
    pacer.succeeded()
    assert pacer._pause_s == 0


def test_nothing_is_sent_before_it_is_allowed(pacer):
    pacer.set_allowed(False)
    pacer.request(["a"])
    pacer._send_next()
    assert pacer.sent == [] and not pacer._timer.isActive()
    pacer.set_allowed(True)
    assert pacer._timer.isActive()
