"""Offline check of the Orca Harness job queue: no model, no server, no GPU.

Run: python orca-harness/test_queue.py
"""
import os
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import server  # noqa: E402

ws = tempfile.mkdtemp(prefix="orca-queue-")
# Keep the test's fake jobs out of the real run history.
server.RUNS = tempfile.mkdtemp(prefix="orca-queue-runs-")
app = server.App(workspace=ws, profile="hyper-gpt", model="gpt-6.3-asterisk",
                 port=4399, context_window=60000)

launched = []
lock = threading.Lock()


def fake_launch(job):
    with lock:
        launched.append(job.id)


app._launch_job = fake_launch

a = app.start_job("first job: build the thing")
time.sleep(0.3)
b = app.start_job("second job: after the first")
c = app.start_job("third job: behind the second")
time.sleep(0.3)

checks = []
checks.append(("first job started, not queued", a.status == "starting"))
checks.append(("second job queued", b.status == "queued"))
checks.append(("third job queued", c.status == "queued"))
checks.append(("queue holds 2", len(app.pending) == 2))
checks.append(("only the first launched", launched == [a.id]))
checks.append(("each job has its own folder",
               a.orch_dir != b.orch_dir and b.orch_dir != c.orch_dir
               and a.orch_dir.endswith(a.id)))
checks.append(("state lists running + queue",
               [row["status"] for row in app.job_list()] == ["starting", "queued", "queued"]))

# The first job ends: the second must start by itself.
app._finish(a, "done", None)
deadline = time.time() + 5
while time.time() < deadline and b.id not in launched:
    time.sleep(0.05)
checks.append(("second launched after the first ended", launched == [a.id, b.id]))
checks.append(("second is now the active job", app.job is b and b.status == "starting"))
checks.append(("queue holds 1", [j.id for j in app.pending] == [c.id]))

# Stopping clears what is still waiting.
app.stop_job = app.stop_job  # keep the real one; it kills builders, so stub the kill
app.kill_builder = lambda: []
app.stop_job()
checks.append(("stop clears the queue", app.pending == []))

bad = [name for name, ok in checks if not ok]
for name, ok in checks:
    print(("PASS  " if ok else "FAIL  ") + name)
print()
print("%d/%d passed" % (len(checks) - len(bad), len(checks)))
sys.exit(1 if bad else 0)
