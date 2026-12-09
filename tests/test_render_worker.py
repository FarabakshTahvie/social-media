import threading

import pytest

from apps.workflows.render import BrowserWorker


class FakeBrowser:
    def is_connected(self):
        return True


def test_worker_runs_on_dedicated_thread_and_survives_exceptions():
    worker = BrowserWorker(launch=lambda: (None, FakeBrowser()))
    caller_id = threading.get_ident()
    seen = []

    def job1(browser):
        seen.append((threading.current_thread().name, threading.get_ident()))
        return "ok1"

    def job2(browser):
        seen.append((threading.current_thread().name, threading.get_ident()))
        raise RuntimeError("boom")

    def job3(browser):
        seen.append((threading.current_thread().name, threading.get_ident()))
        return "ok3"

    assert worker.run(job1) == "ok1"
    with pytest.raises(RuntimeError, match="boom"):
        worker.run(job2)
    assert worker.run(job3) == "ok3"

    assert len(seen) == 3
    assert all(name == "render-worker" and tid != caller_id for name, tid in seen)
    assert len({tid for _, tid in seen}) == 1
