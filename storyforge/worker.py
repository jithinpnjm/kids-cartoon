"""Worker process: claims jobs from the queue and runs them with bounded concurrency.

Run as its own process (`python -m storyforge worker`), separate from the API, so media work
(provider calls, FFmpeg) never blocks the API. Several workers may run; leases keep them apart.
"""
from __future__ import annotations

import logging
import os
import socket
import threading
import time
import uuid
from concurrent.futures import Future, ThreadPoolExecutor

from .studio import Studio

log = logging.getLogger("storyforge.worker")


class Worker:
    def __init__(self, studio: Studio, concurrency: int | None = None, poll: float = 0.5):
        self.s = studio
        self.id = f"{socket.gethostname()}:{os.getpid()}:{uuid.uuid4().hex[:6]}"
        self.concurrency = concurrency or studio.settings.worker_concurrency
        self.poll = poll
        self._stop = threading.Event()
        self._running: dict[str, Future] = {}
        self._lock = threading.Lock()

    def _heartbeats(self):
        while not self._stop.wait(max(1.0, self.s.settings.lease_seconds / 3)):
            with self._lock:
                ids = list(self._running)
            for jid in ids:
                self.s.queue.heartbeat(jid, self.id)

    def _run(self, job):
        try:
            r = self.s.execute(job, self.id)
            log.info("job %s %s -> %s", job["id"], job["agent_id"], r["status"])
        except Exception:  # noqa: BLE001
            log.exception("job %s crashed", job["id"])
        finally:
            with self._lock:
                self._running.pop(job["id"], None)

    def tick(self, pool: ThreadPoolExecutor) -> int:
        """Claim as many ready jobs as free slots allow. Returns how many were started."""
        started = 0
        while True:
            with self._lock:
                if len(self._running) >= self.concurrency:
                    break
            job = self.s.queue.claim(self.id, self.s.settings.capability_limits, gate=self.s._budget_gate)
            if not job:
                break
            with self._lock:
                self._running[job["id"]] = pool.submit(self._run, job)
            started += 1
        return started

    def run_until_idle(self, timeout: float = 60.0) -> None:
        """Process until nothing is queued or running (tests, CLI `run`)."""
        self.s.queue.recover()
        deadline = time.time() + timeout
        with ThreadPoolExecutor(self.concurrency) as pool:
            while time.time() < deadline:
                self.tick(pool)
                with self._lock:
                    busy = bool(self._running)
                ready = self.s.db.scalar("SELECT COUNT(*) FROM jobs WHERE status IN ('queued','running')")
                if not busy and not ready:
                    return
                time.sleep(0.02 if busy or ready else self.poll)
        raise TimeoutError("queue did not drain in time")

    def run_forever(self) -> None:
        log.info("worker %s up (concurrency %s)", self.id, self.concurrency)
        rec = self.s.queue.recover()
        if any(rec.values()):
            log.info("recovered after restart: %s", rec)
        hb = threading.Thread(target=self._heartbeats, daemon=True)
        hb.start()
        with ThreadPoolExecutor(self.concurrency) as pool:
            last_recover = time.time()
            while not self._stop.is_set():
                n = self.tick(pool)
                if time.time() - last_recover > self.s.settings.lease_seconds:
                    self.s.queue.recover()
                    last_recover = time.time()
                if not n:
                    self._stop.wait(self.poll)

    def stop(self):
        self._stop.set()
