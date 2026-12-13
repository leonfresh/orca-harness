"""Offline check of builder_run's per-job folder + tab pinning. No builder is started."""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import builder_run as br  # noqa: E402

ws = tempfile.mkdtemp(prefix="orca-tabs-")
orch = os.path.join(ws, ".orchestrator")
os.makedirs(orch, exist_ok=True)

checks = []
# No pointer yet: the flat folder, as before.
checks.append(("no job -> flat .orchestrator", br.orch_dir(ws) == orch))

with open(os.path.join(orch, "current-job.txt"), "w", encoding="utf-8") as fh:
    fh.write("20261214-011048-89c228")
job = br.current_job(ws)
checks.append(("pointer read", job == "20261214-011048-89c228"))
checks.append(("job -> jobs/<id>", br.orch_dir(ws) == os.path.join(orch, "jobs", job)))
checks.append(("tab title names the job", br.tab_title(ws) == "orca \u00b7 " + job))

shim = br.write_tab_shim(ws)
text = open(shim, encoding="utf-8").read()
checks.append(("shim pins ORCH_JOB", 'set "ORCH_JOB=%s"' % job in text))
checks.append(("shim passes --job", ("--job \"%s\"" % job) in text.replace("''", "")))

# A one-job tab must not follow a newer pointer (the queue moves on).
os.environ["ORCH_JOB"] = job
with open(os.path.join(orch, "current-job.txt"), "w", encoding="utf-8") as fh:
    fh.write("20261214-020000-next")
checks.append(("pinned tab keeps its job", br.orch_dir(ws) == os.path.join(orch, "jobs", job)))
del os.environ["ORCH_JOB"]

# The session map stays shared, not per job.
checks.append(("session map is shared", br.sessions_path(ws) == os.path.join(orch, "builder-sessions.json")))
checks.append(("thread pointer is shared",
               os.path.join(orch, "orch-thread.txt") == os.path.join(br.orch_root(ws), "orch-thread.txt")))

bad = [n for n, ok in checks if not ok]
for n, ok in checks:
    print(("PASS  " if ok else "FAIL  ") + n)
print("\n%d/%d passed" % (len(checks) - len(bad), len(checks)))
sys.exit(1 if bad else 0)
