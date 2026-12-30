"""Models load once, and finished, failed or timed-out work leaves nothing behind."""

import gc
import os
import threading
import time
import weakref
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as Timeout

import pytest

from app.models.image import detector
from app.models.text import nlp
from app.services import analysis
from tests.helpers import finish_analysis, photo


def test_a_model_requested_by_many_threads_is_loaded_once(monkeypatch):
    monkeypatch.setattr(nlp, "_loaded", {})
    made = []

    def load():
        time.sleep(0.05)
        made.append(object())
        return made[-1]

    with ThreadPoolExecutor(8) as pool:
        got = list(pool.map(lambda _: nlp._get("x", load), range(8)))
    assert len(made) == 1 and all(g is made[0] for g in got)


def test_weights_are_loaded_on_the_calling_thread():
    from transformers.utils import is_env_variable_true

    assert is_env_variable_true("HF_DEACTIVATE_ASYNC_LOAD"), os.environ.get("HF_DEACTIVATE_ASYNC_LOAD")


@pytest.mark.parametrize("fails", [False, True])
def test_pictures_are_released_after_the_work(monkeypatch, fails):
    def logit(x):
        if fails:
            raise RuntimeError("CUDA out of memory")
        return 0.0, "cpu"

    monkeypatch.setattr(detector, "_logit", logit)
    picture = photo()
    gone = weakref.ref(picture)
    try:
        analysis.call(detector.predict, picture, timeout=30)
    except RuntimeError:
        assert fails
    else:
        assert not fails
    del picture
    finish_analysis()
    gc.collect()
    assert gone() is None
    assert detector._lock.acquire(timeout=1)  # a failure must not block the next picture
    detector._lock.release()


def test_timed_out_work_is_dropped_from_the_queue():
    release, ran = threading.Event(), []
    analysis.submit(release.wait, 30)
    try:
        with pytest.raises(Timeout):
            analysis.call(ran.append, "late", timeout=0.05)
    finally:
        release.set()
    finish_analysis()
    assert not ran
    assert analysis.call(lambda: "next", timeout=30) == "next"
