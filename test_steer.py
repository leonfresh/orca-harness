"""Offline checks for Orca Harness' worker steering and stale-report hiding.
No director, no builder model, no GPU. The console injection is tested against a
tiny throwaway console process, never the real Worker tab.

Run: python orca-harness/test_steer.py
"""
import ast
import json
import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import server  # noqa: E402
import builder_run as br  # noqa: E402

ROOT = HERE
ws = tempfile.mkdtemp(prefix="orca-steer-")
server.RUNS = tempfile.mkdtemp(prefix="orca-steer-runs-")
orch = os.path.join(ws, ".orchestrator")
os.makedirs(orch, exist_ok=True)

app = server.App(workspace=ws, profile="hyper-gpt", model="gpt-6.3-asterisk",
                 port=4398, context_window=60000)
app._launch_job = lambda job: None
app._last_result_kick = time.time()


class FakeServer:
    def __init__(self):
        self.calls = []

    def ensure(self):
        pass

    def request(self, method, params, timeout=120):
        self.calls.append((method, params))
        if method == "turn/steer":
            return {"turnId": params.get("expectedTurnId")}
        return {}


fake = FakeServer()
app.server = fake
checks = []


def check(name, ok):
    checks.append((name, bool(ok)))


def write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh)


def make_run(job_id, thread_id):
    write_json(os.path.join(server.RUNS, job_id, "run.json"),
               {"id": job_id, "thread_id": thread_id, "status": "done"})


# ---------------------------------------------------------------- targeting
job = app.start_job("job a: work on the thing")
job.status = "running"
job.thread_id = "thread-A"
job.active_turn_id = "turn-1"
app.job = job

step_same = "20261215-121000-aaaaaa"
make_run(step_same, "thread-A")
task = os.path.join(orch, "task-1.md")
with open(task, "w", encoding="utf-8") as fh:
    fh.write("build the thing")
write_json(os.path.join(orch, "builder-last-task.json"),
           {"task": task, "resume": "", "job": step_same, "at": time.time()})
# No "job" key here: the tab may be running a dispatcher from before that field.
write_json(os.path.join(orch, "builder-active.json"),
           {"pid": 4321, "task": task, "started": time.time()})

sent = []


def record_send(pid, job_id, say, steer_id):
    sent.append((pid, job_id, say, steer_id))
    return True


app._send_builder_steer = record_send

app.steer("btw add the thing", thread_id="thread-A")
check("director got turn/steer", any(m == "turn/steer" for m, _ in fake.calls))
check("builder steered once on same thread", len(sent) == 1)
check("builder got step job through the launcher pointer", sent and sent[0][1] == step_same)
check("builder got console pid", sent and sent[0][0] == 4321)
check("builder text is tagged as Leon's steer",
      sent and sent[0][2] == "[steer from Leon] btw add the thing")

# A step from another director thread must NOT be steered.
make_run(step_same, "thread-OTHER")
app.steer("for another session", thread_id="thread-A")
check("other thread's builder step is left alone", len(sent) == 1)

# With the job field present the active marker decides the session.
step_same2 = "20261215-121100-bbbbbb"
make_run(step_same2, "thread-A")
write_json(os.path.join(orch, "builder-active.json"),
           {"pid": 4322, "task": task, "job": step_same2, "started": time.time()})
app.steer("second steer", thread_id="thread-A")
check("active job field is honoured", len(sent) == 2 and sent[-1][1] == step_same2)

# No running builder -> the director still gets the steer, nothing else.
os.remove(os.path.join(orch, "builder-active.json"))
app.steer("nobody to steer", thread_id="thread-A")
check("no active worker means no builder steer", len(sent) == 2)

# Resuming a thread with a follow-up while its builder still works also steers it.
step_live = "20261215-121150-cccccc"
make_run(step_live, "thread-A")
write_json(os.path.join(orch, "builder-active.json"),
           {"pid": 4323, "task": task, "job": step_live, "started": time.time()})
job.status = "done"
app.job = None
app.last_job = job
app.steer("follow-up add", thread_id="thread-A")
check("idle follow-up on same session steers running worker",
      len(sent) == 3 and sent[-1][1] == step_live)

# ------------------------------------------------------- real console typing
# A throwaway hidden console plays the TUI: builder_run --steer must type the
# message and Enter into its input buffer exactly as if Leon had typed it.
if os.name == "nt":
    reader_src = (
        "import msvcrt, sys, time\n"
        "out = sys.argv[1]\n"
        "end = time.time() + 15\n"
        "with open(out, 'w', encoding='utf-8') as fh:\n"
        "    while time.time() < end:\n"
        "        if msvcrt.kbhit():\n"
        "            ch = msvcrt.getwch()\n"
        "            fh.write(repr(ch) + '\\n'); fh.flush()\n"
        "            if ch == '\\r': break\n"
        "        time.sleep(0.05)\n"
    )
    reader = os.path.join(ws, "console_reader.py")
    with open(reader, "w", encoding="utf-8") as fh:
        fh.write(reader_src)

    def spawn_reader(tag):
        out = os.path.join(ws, "console_out_%s.txt" % tag)
        p = subprocess.Popen([sys.executable, reader, out],
                             creationflags=0x08000000)   # CREATE_NO_WINDOW
        time.sleep(1.0)
        return p, out

    def read_keys(out, p):
        time.sleep(0.4)
        try:
            p.wait(timeout=5)
        except Exception:
            p.terminate()
        if not os.path.exists(out):
            return ""
        with open(out, encoding="utf-8") as fh:
            return "".join(ast.literal_eval(line) for line in fh if line.strip())

    # 1) builder_run.py --steer PID FILE types the text + Enter into that console.
    child, out1 = spawn_reader("one")
    msg_file = os.path.join(ws, "steer-msg.txt")
    with open(msg_file, "w", encoding="utf-8") as fh:
        fh.write("[steer from Leon] hi there")
    res = subprocess.run([sys.executable, os.path.join(ROOT, "builder_run.py"),
                          "--steer", str(child.pid), msg_file],
                         capture_output=True, text=True, timeout=20)
    got = read_keys(out1, child)
    check("console injector typed the steer + Enter",
          res.returncode == 0 and got == "[steer from Leon] hi there\r")

    # 2) Full _steer_builder path: writes the message, spawns the injector, mirrors
    #    the steer into the step's builder.log and publishes the SSE event.
    app._send_builder_steer = type(app)._send_builder_steer.__get__(app, type(app))
    step_real = "20261215-121200-dddddd"
    make_run(step_real, "thread-A")
    with open(task, "w", encoding="utf-8") as fh:
        fh.write("build the thing")
    child2, out2 = spawn_reader("two")
    write_json(os.path.join(orch, "builder-active.json"),
               {"pid": child2.pid, "task": task, "job": step_real, "started": time.time()})
    q, _replay = server.HUB.subscribe()
    ok = app._steer_builder("also make the button blue", "thread-A")
    got2 = read_keys(out2, child2)
    evs = []
    try:
        while True:
            evs.append(q.get_nowait())
    except Exception:
        pass
    server.HUB.unsubscribe(q)
    child_log = os.path.join(orch, "jobs", step_real, "builder.log")
    log_text = open(child_log, encoding="utf-8").read() if os.path.exists(child_log) else ""
    check("_steer_builder succeeds against a live console", ok)
    check("live console received the full steer",
          got2 == "[steer from Leon] also make the button blue\r")
    check("steer is mirrored into the step's builder.log",
          "steer\n[steer from Leon] also make the button blue" in log_text)
    check("page is told with a builder_steer event",
          any(e.get("type") == "builder_steer" and e.get("job_id") == step_real for e in evs))
else:
    print("SKIP  console injector (Windows only)")

# ------------------------------------------------------- stale Done popup
app._send_builder_steer = lambda *a: True
app.job = None
app.pending = []
app.worker_hidden = False
job_b = app.start_job("job b: another turn")
job_b.status = "done"
job_b.thread_id = "thread-A"
job_b.started = time.time() - 200
job_b.orch_dir = os.path.join(orch, "jobs", job_b.id)
os.makedirs(job_b.orch_dir, exist_ok=True)
app.job = None
app.pending = []
app.last_job = job_b
app.worker_hidden = False
app.known[job_b.id] = job_b
report = os.path.join(job_b.orch_dir, "builder-report.md")
with open(report, "w", encoding="utf-8") as fh:
    fh.write("Done. Everything passed.")
old = time.time() - 100
os.utime(report, (old, old))
step_b = job_b.id
make_run(step_b, "thread-A")
write_json(os.path.join(orch, "builder-last-task.json"),
           {"task": task, "resume": "", "job": step_b, "at": time.time()})
try:
    os.remove(os.path.join(orch, "builder-active.json"))
except OSError:
    pass

st = app.state()
check("finished step's report is shown when the Worker is idle",
      st.get("report") == "Done. Everything passed.")

# Worker starts a NEW step after that report was written: popup must disappear.
write_json(os.path.join(orch, "builder-active.json"),
           {"pid": 5000, "task": task, "job": job_b.id, "started": time.time()})
with open(os.path.join(job_b.orch_dir, "builder.log"), "a", encoding="utf-8") as fh:
    fh.write("\n--- builder step ---\ncodex\nworking again\n")
st = app.state()
check("old Done popup is hidden once the Worker works again", st.get("report") is None)

# That new step finishes and writes its own report -> shown again.
time.sleep(0.05)
with open(report, "w", encoding="utf-8") as fh:
    fh.write("Done again. Fresh report.")
st = app.state()
check("new step's own report is shown after it finishes",
      st.get("report") == "Done again. Fresh report.")

bad = [name for name, ok in checks if not ok]
for name, ok in checks:
    print(("PASS  " if ok else "FAIL  ") + name)
print("\n%d/%d passed" % (len(checks) - len(bad), len(checks)))
sys.exit(1 if bad else 0)
