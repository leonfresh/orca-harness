"""Offline check of the compaction -> next-turn handoff (no model, no GPU).

Reproduces the 2026-12-15 failure: after an automatic thread compaction, the
harness woke on the ContextCompaction item (which lands ~30 ms before the
compact turn's turn/completed) and sent turn/start while the app-server still
considered the Compact turn active -> ActiveTurnNotSteerable { turn_kind:
Compact } and Leon's message was lost.

Run: python orca-harness/test_compact.py
"""
import os
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import server  # noqa: E402

checks = []


def check(name, ok):
    checks.append((name, bool(ok)))


class FakeAppServer:
    """thread/compact/start runs a Compact turn: turn/started, a ContextCompaction
    item, and only later turn/completed. turn/start is rejected until that last
    event, like the real app-server's ActiveTurnNotSteerable { Compact }."""

    def __init__(self, app, thread_id, fail_first_turn_start=False):
        self.app = app
        self.thread_id = thread_id
        self.calls = []
        self.turn_ready = threading.Event()
        self.item_done = threading.Event()
        self.fail_first_turn_start = fail_first_turn_start
        self.turn_start_rejects = 0
        self.turn_start_state = None
        self.finish_called = False

    def ensure(self):
        pass

    def request(self, method, params, timeout=120):
        self.calls.append((method, dict(params or {})))
        if method == "thread/resume":
            return {"thread": {"id": self.thread_id}}
        if method == "thread/compact/start":
            threading.Thread(target=self._compact_turn, daemon=True).start()
            return {}
        if method == "turn/start":
            if not self.turn_ready.is_set() or self.fail_first_turn_start:
                self.fail_first_turn_start = False
                self.turn_start_rejects += 1
                raise RuntimeError(
                    "turn/start: failed to submit turn input: "
                    "ActiveTurnNotSteerable { turn_kind: Compact }")
            job = self.app.job
            self.turn_start_state = (job.turn_id, job.active_turn_id, job.status)
            return {"turn": {"id": "turn-real"}}
        return {}

    def _compact_turn(self):
        time.sleep(0.05)
        self.app.on_notification("turn/started", {
            "threadId": self.thread_id, "turn": {"id": "compact-turn"}})
        self.app.on_notification("item/completed", {
            "threadId": self.thread_id,
            "item": {"type": "contextCompaction", "id": "compact-item"}})
        self.item_done.set()
        time.sleep(0.25)          # the real gap is ~36 ms
        self.turn_ready.set()
        self.app.on_notification("turn/completed", {
            "threadId": self.thread_id,
            "turn": {"id": "compact-turn", "status": "completed"}})


def run_case(name, fail_first_turn_start=False):
    ws = tempfile.mkdtemp(prefix="orca-compact-")
    server.RUNS = tempfile.mkdtemp(prefix="orca-compact-runs-")
    app = server.App(workspace=ws, profile="hyper-gpt", model="gpt-6.3-asterisk",
                     port=4397, context_window=60000)
    app.dev_instructions = ""
    app._director_instructions = lambda: "test instructions"
    app._last_result_kick = time.time()
    fake = FakeAppServer(app, "thread-A", fail_first_turn_start)
    app.server = fake
    app.thread_tokens = 81481
    app.compact_at = 45000
    app.compacted_from = 0

    job = server.Job("ofc add sfx and animation", kind="resume", thread_id="thread-A")
    job.orch_dir = os.path.join(app._orch_path(), "jobs", job.id)
    app.job = job
    app.known[job.id] = job
    app.job_done.clear()

    app._launch_job(job)          # runs synchronously: resume -> compact -> turn/start

    check(name + ": compaction actually ran",
          any(m == "thread/compact/start" for m, _ in fake.calls))
    check(name + ": job is running on the real turn, not the compact turn",
          job.status == "running" and job.turn_id == "turn-real"
          and job.active_turn_id == "turn-real" and not job.error)
    check(name + ": compact turn/started never became the job's turn",
          fake.turn_start_state == (None, None, "starting"))
    check(name + ": turn/start carried Leon's message",
          any(m == "turn/start" and "ofc add sfx and animation" in str(p.get("input"))
              for m, p in fake.calls))
    check(name + ": thread size reset after compaction", app.thread_tokens == 0)
    if fail_first_turn_start:
        check(name + ": one rejected turn/start was retried, not fatal",
              fake.turn_start_rejects == 1)
    else:
        check(name + ": no turn/start was sent while the Compact turn was active",
              fake.turn_start_rejects == 0)


run_case("compact item before turn/completed")
run_case("late Compact rejection is retried", fail_first_turn_start=True)

bad = [n for n, ok in checks if not ok]
for n, ok in checks:
    print(("PASS  " if ok else "FAIL  ") + n)
print("\n%d/%d passed" % (len(checks) - len(bad), len(checks)))
sys.exit(1 if bad else 0)
