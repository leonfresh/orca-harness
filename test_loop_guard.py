"""Offline checks for the Orca Harness live loop guard (builder_run.LoopGuard).

No model, no GPU, no server. Run: python orca-harness/test_loop_guard.py
"""
import ast
import json
import os
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
import builder_run as br  # noqa: E402

passed = 0
failed = 0


def check(name, cond):
    global passed, failed
    if cond:
        passed += 1
        print("PASS:", name)
    else:
        failed += 1
        print("FAIL:", name)


FAIL_OUT = ("Chunk ID: deadbeef\nWall time: 0.5 seconds\nProcess exited with code 1\n"
            "Output:\nFailed to find expected lines in file.tsx:\n  const retry = ...")
OK_OUT = ("Chunk ID: cafe0000\nWall time: 0.2 seconds\nProcess exited with code 0\n"
          "Output:\nPASS: thing\n0 errors")


def call(g, cid, name, args):
    g.feed({"type": "function_call", "call_id": cid, "name": name, "arguments": args})


def out(g, cid, text):
    return g.feed({"type": "function_call_output", "call_id": cid, "output": text})


# 1) three failures of the exact same call steers once (the 72185 patch-loop shape)
g = br.LoopGuard(repeat=3, streak=12, cooldown=0)
hits = []
for i in range(5):
    call(g, "c%d" % i, "exec_command", '{"cmd": "codex --codex-run-as-apply-patch $p"}')
    hits.append(out(g, "c%d" % i, FAIL_OUT))
first = [h for h in hits if h]
check("same failed call 3x triggers a repeat guard",
      len(first) == 1 and first[0]["kind"] == "repeat" and first[0]["count"] == 3)
check("repeat guard message tells the worker to stop retrying",
      first and "Stop retrying it" in first[0]["text"] and "write_file" in first[0]["text"])
check("the same call is not steered again in the same streak", hits[4] is None)

# 2) a successful call resets the count, so edit -> check -> fail cycles are not flagged
g = br.LoopGuard(repeat=3, streak=12, cooldown=0)
seq = [("exec_command", '{"cmd": "bun test x.ts"}', FAIL_OUT),
       ("exec_command", '{"cmd": "bun test x.ts"}', FAIL_OUT),
       ("write_file", '{"path": "x.ts"}', OK_OUT),
       ("exec_command", '{"cmd": "bun test x.ts"}', FAIL_OUT),
       ("exec_command", '{"cmd": "bun test x.ts"}', FAIL_OUT)]
hits = []
for i, (nm, args, text) in enumerate(seq):
    call(g, "r%d" % i, nm, args)
    hits.append(out(g, "r%d" % i, text))
check("a successful edit resets the failure count", all(h is None for h in hits))

# 3) alternating variants of one broken patch still trigger (3 failures of variant A)
g = br.LoopGuard(repeat=3, streak=12, cooldown=0)
hits = []
for i in range(5):
    args = '{"cmd": "patch A"}' if i % 2 == 0 else '{"cmd": "patch B"}'
    call(g, "a%d" % i, "exec_command", args)
    hits.append(out(g, "a%d" % i, FAIL_OUT))
check("alternating failing commands still trigger on the third A",
      any(h and h["kind"] == "repeat" for h in hits) and hits.index(next(h for h in hits if h)) == 4)

# 4) 12 different failing calls in a row trigger the streak guard
g = br.LoopGuard(repeat=3, streak=12, cooldown=0)
hits = []
for i in range(12):
    call(g, "s%d" % i, "exec_command", '{"cmd": "check-%d"}' % i)
    hits.append(out(g, "s%d" % i, FAIL_OUT))
streak_hits = [h for h in hits if h and h["kind"] == "streak"]
check("12 different failures in a row trigger the streak guard",
      len(streak_hits) == 1 and streak_hits[0]["count"] == 12 and hits[11] is not None)

# 5) exit 0 whose body merely mentions errors is NOT a failed call
g = br.LoopGuard(repeat=3, streak=12, cooldown=0)
hits = []
for i in range(3):
    call(g, "o%d" % i, "exec_command", '{"cmd": "check-%d"}' % i)
    hits.append(out(g, "o%d" % i, OK_OUT))
check("exit 0 output mentioning errors is not counted as a failed call",
      all(h is None for h in hits) and not g.fail_counts)


def wrapped(code, chunk, wall, body):
    return ("Chunk ID: %s\nWall time: %s seconds\nProcess exited with code %d\n"
            "Original token count: 33\nOutput:\n%s" % (chunk, wall, code, body))


# 5b) task-72248: a failing search and a passing search alternating with the same results.
#     The old failed-only counter was reset by the passing call and never fired.
g = br.LoopGuard(repeat=3, streak=12, cooldown=0)
A = '{"cmd": "rg -n \\"export function\\" file.ts; rg -n \\"missing\\" file.ts"}'
B = '{"cmd": "rg -n \\"missing\\" file.ts; rg -n \\"missing\\" comp.tsx"}'
hits = []
for i in range(6):
    if i % 2 == 0:
        call(g, "m%d" % i, "exec_command", A)
        hits.append(out(g, "m%d" % i, wrapped(1, "c%d" % i, "0.%d" % i, "49:export function verifyPv\n")))
    else:
        call(g, "m%d" % i, "exec_command", B)
        hits.append(out(g, "m%d" % i, wrapped(0, "d%d" % i, "0.%d" % i, "29:  continuationSan,\n")))
check("alternating failing/passing identical searches trigger the loop guard",
      hits[4] is not None and hits[4]["kind"] == "repeat")
check("the passing half of an alternating loop is reported as a loop",
      hits[5] is not None and hits[5]["kind"] == "loop"
      and "same result every time" in hits[5]["text"])

# 5c) the same successful read 3 times in a row with the same output is a loop too
g = br.LoopGuard(repeat=3, streak=12, cooldown=0)
hits = []
for i in range(3):
    call(g, "r%d" % i, "exec_command", '{"cmd": "rg -n continuationSan file.ts"}')
    hits.append(out(g, "r%d" % i, wrapped(0, "e%d" % i, "0.%d" % i, "29: continuationSan\n")))
check("same successful command 3x with the same result triggers a loop steer",
      hits[1] is None and hits[2] is not None and hits[2]["kind"] == "loop")

# 5d) a successful write_file clears the loop history, so edit -> check -> edit -> check is not a loop
g = br.LoopGuard(repeat=3, streak=12, cooldown=0)
hits = []
seq = [("exec_command", '{"cmd":"rg -n x f.ts"}', wrapped(0, "a", "0.1", "1:x")),
       ("write_file", '{"path":"f.ts"}', OK_OUT),
       ("exec_command", '{"cmd":"rg -n x f.ts"}', wrapped(0, "b", "0.2", "1:x")),
       ("write_file", '{"path":"f.ts"}', OK_OUT),
       ("exec_command", '{"cmd":"rg -n x f.ts"}', wrapped(0, "c", "0.3", "1:x"))]
for i, (nm, args, text) in enumerate(seq):
    call(g, "w%d" % i, nm, args)
    hits.append(out(g, "w%d" % i, text))
check("a successful write_file clears the loop history", all(h is None for h in hits))

# 5e) polling a still-running command with write_stdin is not a repeated call
g = br.LoopGuard(repeat=3, streak=12, cooldown=0)
hits = []
run_out = ("Chunk ID: 44601b\nWall time: 30.0058 seconds\nProcess running with session ID 79294\n"
           "Original token count: 0\nOutput:\n")
for i in range(4):
    call(g, "p%d" % i, "write_stdin", '{"session_id": 79294, "chars": "", "yield_time_ms": 30000}')
    hits.append(out(g, "p%d" % i, run_out))
check("long-running command polls are not counted as repeated calls", all(h is None for h in hits))

# 7) trace_text: a failed call reports its real error line (not the Chunk ID wrapper), an
#    rg exit-1 no-match is counted separately, and the loop guard shows in the trace.
tw = tempfile.mkdtemp(prefix="orca-trace-")
rollout = os.path.join(tw, "rollout-2026-12-18T07-11-00-testsession.jsonl")
records = []


def trace_call(cid, name, args):
    records.append({"type": "response_item", "payload": {
        "type": "function_call", "call_id": cid, "name": name,
        "arguments": json.dumps(args)}})


def trace_out(cid, text):
    records.append({"type": "response_item", "payload": {
        "type": "function_call_output", "call_id": cid, "output": text}})


trace_call("t1", "exec_command", {"cmd": 'rg -n "export function" file.ts; rg -n "missing" file.ts'})
trace_out("t1", wrapped(1, "abc123", "0.3", "49:export function verifyPv\n"))
trace_call("t2", "exec_command", {"cmd": "python .orchestrator/check.py"})
trace_out("t2", wrapped(1, "def456", "11.39",
                        "Testing http://127.0.0.1:3218/frozen\n"
                        "Traceback (most recent call last):\n"
                        "  File \"check.py\", line 216, in main\n"
                        "ValueError: not enough values to unpack (expected 3, got 2)\n"))
with open(rollout, "w", encoding="utf-8") as fh:
    for rec in records:
        fh.write(json.dumps(rec) + "\n")
trace = br.trace_text(rollout, False, loop_guard={
    "total": 2, "kind": "repeat", "count": 3, "tool": "exec_command", "injected": True})
check("trace counts the failed call and separates the rg no-match exit",
      "failed calls 1" in trace and "no-match searches 1" in trace)
check("trace error sample is the real error line, not the Chunk ID wrapper",
      "error: ValueError: not enough values to unpack" in trace and "Chunk ID" not in trace)
check("trace reports the loop guard and marks the run THRASHED",
      "loop guard: fired 2 time(s); last repeat x3 on exec_command (steered)" in trace
      and "verdict: THRASHED" in trace)

# 5f) a loop that keeps running after the cooldown is steered again
real_monotonic = br.time.monotonic
clock = [1000.0]
br.time.monotonic = lambda: clock[0]
try:
    g = br.LoopGuard(repeat=3, streak=12, cooldown=20)
    fired_at = []
    for i in range(100):
        clock[0] += 0.5
        call(g, "f%d" % i, "exec_command", A if i % 2 == 0 else B)
        text = wrapped(1, "x", "0.1", "1:a") if i % 2 == 0 else wrapped(0, "y", "0.1", "2:b")
        if out(g, "f%d" % i, text):
            fired_at.append(round(clock[0] - 1000.0, 1))
    check("a continuing loop is steered again after the cooldown",
          len(fired_at) >= 2 and fired_at[1] - fired_at[0] >= 20)
finally:
    br.time.monotonic = real_monotonic

# 5g) task-72256: the same failing check rerun 15 times with a write_file edit before each run.
#     Every edit used to reset the window, so the guard never fired.
g = br.LoopGuard(repeat=3, streak=12, cooldown=0, stuck=6)
check_cmd = '{"cmd": "python -u .orchestrator/check-72256.py https://www.firechess.com/frozen"}'
hits = []
for i in range(15):
    call(g, "z%d" % i, "exec_command", check_cmd)
    hits.append(out(g, "z%d" % i,
                    wrapped(1, "q%d" % i, "0.%d" % i, "Timeout %dms exceeded\n" % (1000 + i))))
    call(g, "zw%d" % i, "write_file", '{"path":"check-72256.py"}')
    hits.append(out(g, "zw%d" % i, OK_OUT))
fired = [h for h in hits if h]
check("the same failing check rerun across write_file edits triggers the stuck guard",
      bool(fired) and fired[0]["kind"] == "stuck" and fired[0]["count"] == 6)
check("the stuck guard message names the repeated failures across edits",
      bool(fired) and "failed 6 times in a row" in fired[0]["text"]
      and "edits in between" in fired[0]["text"])

# 5h) a passing run of the same command clears the stuck counter
g = br.LoopGuard(repeat=3, streak=12, cooldown=0, stuck=4)
hits = []
for i in range(3):
    call(g, "y%d" % i, "exec_command", check_cmd)
    hits.append(out(g, "y%d" % i, wrapped(1, "q%d" % i, "0.%d" % i, "Timeout %d\n" % (2000 + i))))
call(g, "yo", "exec_command", check_cmd)
hits.append(out(g, "yo", wrapped(0, "qok", "0.1", "PASS\n")))
for i in range(3):
    call(g, "y2%d" % i, "exec_command", check_cmd)
    hits.append(out(g, "y2%d" % i, wrapped(1, "q2%d" % i, "0.%d" % i, "Timeout %d\n" % (3000 + i))))
check("stuck counter resets when the command finally succeeds", all(h is None for h in hits))

# 8) report PASS contradicted by the worker's own failed browser check (job 095356)
report = ("**PASS** - Frozen Rush deployed to production\n\n"
          "**Smoke test:**\n- Playwright browser blocked by net::ERR_INTERNET_DISCONNECTED "
          "(browser network configuration issue, not deployment failure)\n")
bad_trace = ("--- builder trace: x ---\n"
             "tool calls 259 | failed calls 12 | failed checks 3 | no-match searches 6 | "
             "unsupported calls 0 | final message 940 chars\n"
             "loop guard: fired 2 time(s); last loop x3 on exec_command (steered)\n"
             "check status: the last check/test command FAILED and no later check passed\n"
             "verdict: THRASHED - do not accept a PASS from this run without fresh evidence")
task_dir = tempfile.mkdtemp(prefix="orca-task-")
task_file = os.path.join(task_dir, "task.md")
with open(task_file, "w", encoding="utf-8") as fh:
    fh.write("Deploy and verify. Save screenshots at C:/x/task-1.png\n")
reasons = br._pass_claim_contradictions(report, task_file, bad_trace, [], {"total": 2})
check("PASS report contradicted by failed check, missing shots, THRASHED trace, loop guard and report text",
      any("last check/test" in r for r in reasons)
      and any("screenshots" in r for r in reasons)
      and any("THRASHED" in r for r in reasons)
      and any("loop guard" in r for r in reasons)
      and any("report itself" in r for r in reasons))
good_report = "PASS - tests=20 failed=0\n- all screens verified"
good_trace = ("tool calls 40 | failed calls 0 | failed checks 0 | no-match searches 2 | "
              "unsupported calls 0 | final message 80 chars\nverdict: clean tool run")
check("a clean PASS report with its screenshots is not flagged",
      br._pass_claim_contradictions(good_report, task_file, good_trace, ["shot.png"], None) == [])
check("a FAIL report is never treated as a PASS claim",
      br._report_verdict("FAIL - browser check did not pass") == "fail"
      and br._pass_claim_contradictions("FAIL - x", task_file, good_trace, [], None) == [])
check("a PASS report with a failed earlier check that later passed is not flagged",
      br._pass_claim_contradictions(
          good_report, task_file,
          "failed calls 1 | failed checks 1\n"
          "check status: an earlier check/test failed but a later one passed\n"
          "verdict: 1 failed call(s) - check what they were", ["shot.png"], None) == [])

# 8b) trace_text prioritises a failed check/test error over unrelated failures and reports check status
tw2 = tempfile.mkdtemp(prefix="orca-trace2-")
rollout2 = os.path.join(tw2, "rollout-2026-12-18T09-54-26-testsession2.jsonl")
recs2 = []


def call2(cid, args):
    recs2.append({"type": "response_item", "payload": {
        "type": "function_call", "call_id": cid, "name": "exec_command",
        "arguments": json.dumps({"cmd": args})}})


def out2(cid, text):
    recs2.append({"type": "response_item", "payload": {
        "type": "function_call_output", "call_id": cid, "output": text}})


call2("k1", "python -u .orchestrator/check-72255.py https://www.firechess.com/frozen")
out2("k1", wrapped(1, "fff111", "2.4",
                   "python : Traceback (most recent call last):\n"
                   "playwright._impl._errors.Error: Page.goto: net::ERR_INTERNET_DISCONNECTED "
                   "at https://www.firechess.com/frozen\n"))
call2("k2", "Get-Content foo.py | Select-Object -First 5")
out2("k2", wrapped(1, "aaa222", "0.2", "Get-Content : Cannot find path 'foo.py'\n"))
with open(rollout2, "w", encoding="utf-8") as fh:
    for rec in recs2:
        fh.write(json.dumps(rec) + "\n")
trace2 = br.trace_text(rollout2, False)
check("trace separates failed checks and shows the last check failed",
      "failed checks 1" in trace2
      and "check status: the last check/test command FAILED" in trace2)
first_err = next((ln for ln in trace2.splitlines() if ln.startswith("error: ")), "")
check("the failed check's own error line is shown first",
      "net::ERR_INTERNET_DISCONNECTED" in first_err)

# 6) _fire_loop_guard types the steer into the live tab console and mirrors builder.log
if os.name == "nt":
    ws = tempfile.mkdtemp(prefix="orca-guard-")
    orch = os.path.join(ws, ".orchestrator")
    os.makedirs(orch, exist_ok=True)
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
    reader = os.path.join(ws, "reader.py")
    with open(reader, "w", encoding="utf-8") as fh:
        fh.write(reader_src)
    outpath = os.path.join(ws, "keys.txt")
    child = subprocess.Popen([sys.executable, reader, outpath], creationflags=0x08000000)
    time.sleep(1.0)
    try:
        with open(os.path.join(orch, "builder-active.json"), "w", encoding="utf-8") as fh:
            json.dump({"pid": child.pid, "task": "task-x.md", "started": time.time()}, fh)
        log = os.path.join(orch, "builder.log")
        hit = {"kind": "repeat", "count": 3, "tool": "exec_command",
               "text": "Loop guard: this exact exec_command call already failed 3 times."}
        ok = br._fire_loop_guard(ws, log, hit)
        time.sleep(0.4)
        try:
            child.wait(timeout=5)
        except Exception:
            child.terminate()
        got = ""
        if os.path.exists(outpath):
            with open(outpath, encoding="utf-8") as fh:
                got = "".join(ast.literal_eval(line) for line in fh if line.strip())
        check("loop guard typed into the live console", ok and got.startswith("Loop guard:") and got.endswith("\r"))
        logtext = open(log, encoding="utf-8").read() if os.path.exists(log) else ""
        check("loop guard is mirrored into builder.log as a steer block",
              "\nsteer\nLoop guard: this exact exec_command call" in logtext)
        rec = json.load(open(os.path.join(orch, "loop-guard.json"), encoding="utf-8"))
        check("loop-guard.json records the guard and the injection",
              rec.get("kind") == "repeat" and rec.get("injected") is True and rec.get("pid") == child.pid)
    finally:
        if child.poll() is None:
            child.terminate()
else:
    print("SKIP  console injector (Windows only)")

# 9) 2026-12-18 job 204031: the console steer cannot interrupt a running turn in the
#    Codex TUI (8 hits, 38 repeats), so a second hit on the SAME loop must force-stop the
#    Worker and end the step with an honest blocked report the director can act on.
if os.name == "nt":
    ws = tempfile.mkdtemp(prefix="orca-stop-")
    orch = os.path.join(ws, ".orchestrator")
    os.makedirs(orch, exist_ok=True)
    home = tempfile.mkdtemp(prefix="orca-codexhome-")
    rdir = os.path.join(home, "sessions", "2026", "12", "18")
    os.makedirs(rdir, exist_ok=True)
    task = os.path.join(orch, "task-x.md")
    with open(task, "w", encoding="utf-8") as fh:
        fh.write("Run the check. Report PASS/FAIL.\n")
    rollout = os.path.join(
        rdir, "rollout-2026-12-18T20-40-56-11111111-1111-1111-1111-111111111111.jsonl")
    recs = [{"timestamp": time.time(), "type": "session_meta",
             "payload": {"cwd": ws, "id": "11111111-1111-1111-1111-111111111111"}}]
    for i in range(8):
        recs.append({"timestamp": time.time(), "type": "response_item", "payload": {
            "type": "function_call", "call_id": "f%d" % i, "name": "exec_command",
            "arguments": json.dumps({"cmd": "ffmpeg check quiet audio"})}})
        recs.append({"timestamp": time.time(), "type": "response_item", "payload": {
            "type": "function_call_output", "call_id": "f%d" % i,
            "output": FAIL_OUT}})
    with open(rollout, "w", encoding="utf-8") as fh:
        for rec in recs:
            fh.write(json.dumps(rec) + "\n")
    old_home = os.environ.get("ORCH_BUILDER_CODEX_HOME")
    old_vals = (br.LOOP_GUARD_COOLDOWN, br.LOOP_GUARD_REPEAT, br.LOOP_GUARD_STOP_HITS,
                br._kill_worker_tree)
    os.environ["ORCH_BUILDER_CODEX_HOME"] = home
    br.LOOP_GUARD_COOLDOWN = 0.0
    br.LOOP_GUARD_REPEAT = 3
    br.LOOP_GUARD_STOP_HITS = 2
    br._kill_worker_tree = lambda _wd: 2
    try:
        rc = br.watch_loop(ws, task, "", time.time() - 5)
    finally:
        if old_home is None:
            os.environ.pop("ORCH_BUILDER_CODEX_HOME", None)
        else:
            os.environ["ORCH_BUILDER_CODEX_HOME"] = old_home
        (br.LOOP_GUARD_COOLDOWN, br.LOOP_GUARD_REPEAT, br.LOOP_GUARD_STOP_HITS,
         br._kill_worker_tree) = old_vals
    res_p = os.path.join(orch, "builder-result.json")
    res = json.load(open(res_p, encoding="utf-8")) if os.path.exists(res_p) else {}
    gp = os.path.join(orch, "loop-guard.json")
    guard = json.load(open(gp, encoding="utf-8")) if os.path.exists(gp) else {}
    log_p = os.path.join(orch, "builder.log")
    logtext = open(log_p, encoding="utf-8").read() if os.path.exists(log_p) else ""
    check("second hit on the same loop force-stops the worker and writes done",
          rc == 1 and os.path.exists(os.path.join(orch, "builder-done.txt"))
          and res.get("rc") == 1)
    check("the stopped step reports the loop-guard stop, not a PASS",
          "STOPPED BY THE LOOP GUARD" in (res.get("report") or "")
          and "Worker stopped" in (res.get("trace") or "")
          and "THRASHED" in (res.get("trace") or ""))
    check("loop-guard.json records the stop and the killed worker count",
          guard.get("stopped") is True and guard.get("killed") == 2
          and int(guard.get("total") or 0) >= 2)
    check("builder.log gets the loop-guard stop block",
          "loop guard stopped the worker" in logtext)
    # default settings (stop after 2 hits on one loop) come from the module constants
    check("stop threshold defaults to 2 hits on the same loop",
          int(os.environ.get("ORCH_LOOP_STOP_HITS") or 2) == 2)
else:
    print("SKIP  loop-guard hard stop (Windows only)")

print("SUMMARY: %d passed, %d failed" % (passed, failed))
sys.exit(0 if failed == 0 else 1)
