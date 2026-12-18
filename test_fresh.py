"""Offline checks of the fresh-Worker-session flow and the Settings update button.

Covers (no model, no GPU, no network):
- Worker profiles keep only a high auto-compact safety limit;
- rollout_context reads the latest token_count usage from the rollout tail;
- choose_resume forces a fresh session on .orchestrator/builder-fresh or past the threshold;
- finish_watch reports Worker context + step and resets the step on a fresh session;
- check_for_update / install_update_zip / perform_update and the result-turn context line.

Run: python orca-harness/test_fresh.py
"""
import json
import os
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import builder_run  # noqa: E402
import server  # noqa: E402

checks = []


def check(name, ok):
    checks.append((name, bool(ok)))


def token_event(used, window=155648):
    return json.dumps({
        "timestamp": "2026-12-15T03:10:57.852Z",
        "type": "event_msg",
        "payload": {"type": "token_count", "info": {
            "last_token_usage": {"input_tokens": used - 100, "output_tokens": 100,
                                 "total_tokens": used},
            "model_context_window": window}},
    }) + "\n"


def write_rollout(root, session, lines):
    folder = os.path.join(root, "sessions", "2026", "12", "15")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, "rollout-2026-12-15T03-00-00-%s.jsonl" % session)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("".join(lines))
    return path


# ------------------------------------------------ builder profile compact safety
with tempfile.TemporaryDirectory() as tmp:
    old = os.environ.get("ORCH_BUILDER_CODEX_HOME")
    os.environ["ORCH_BUILDER_CODEX_HOME"] = tmp
    builder_run.ensure_builder_profile({"url": "http://127.0.0.1:8097",
                                        "model": "qwen4", "max_model_len": 163840})
    text = open(os.path.join(tmp, "orch-builder.config.toml"), encoding="utf-8").read()
    check("builder profile sets high safety compact limit",
          "model_auto_compact_token_limit = 139264" in text)
    legacy = os.path.join(tmp, "hyperqwen.config.toml")
    with open(legacy, "w", encoding="utf-8") as fh:
        fh.write('model = "qwen4"\nmodel_context_window = 163840\n'
                 "model_auto_compact_token_limit = 60000\n\n[model_providers.hyperqwen]\n")
    builder_run.ensure_compact_safety(legacy)
    updated = open(legacy, encoding="utf-8").read()
    check("legacy profile lifts the old 60k limit",
          "model_auto_compact_token_limit = 139264" in updated
          and "60000" not in updated and "[model_providers.hyperqwen]" in updated)

    # ------------------------------------------------ rollout context reading
    sess = "01a2725b-9244-7781-a1c1-2d8ac996cb1a"
    rollout = write_rollout(tmp, sess, [
        '{"type":"session_meta","payload":{"cwd":"x"}}\n',
        token_event(42000, 155648),
        '{"type":"event_msg","payload":{"type":"other"}}\n',
        token_event(59876, 155648),
        '{"type":"event_msg","payload":{"type":"token_count","info":null}}\n',
    ])
    ctx = builder_run.rollout_context(rollout)
    check("rollout_context reads last valid token_count",
          ctx.get("used") == 59876 and ctx.get("window") == 155648)

    # ------------------------------------------------ choose_resume / builder-fresh
    workdir = os.path.join(tmp, "ws")
    orch = os.path.join(workdir, ".orchestrator")
    os.makedirs(orch, exist_ok=True)
    thread = "thread-1"
    with open(os.path.join(orch, "orch-thread.txt"), "w", encoding="utf-8") as fh:
        fh.write(thread)
    with open(os.path.join(orch, "builder-sessions.json"), "w", encoding="utf-8") as fh:
        json.dump({"threads": {thread: {"session": sess, "steps": 3}}}, fh)
    # 59876 >= 45000 -> automatic fresh; write an under-threshold rollout to test resume first
    sess2 = "01a2725b-9244-7781-a1c1-2d8ac996cb22"
    with open(os.path.join(orch, "builder-sessions.json"), "w", encoding="utf-8") as fh:
        json.dump({"threads": {thread: {"session": sess2, "steps": 3}}}, fh)
    low_sess = "11111111-1111-1111-1111-111111111111"
    write_rollout(tmp, low_sess, [token_event(30000, 155648)])
    with open(os.path.join(orch, "builder-sessions.json"), "w", encoding="utf-8") as fh:
        json.dump({"threads": {thread: {"session": low_sess, "steps": 3}}}, fh)
    resume, why = builder_run.choose_resume(workdir)
    check("under threshold resumes the mapped session", resume == low_sess and why == "")

    with open(builder_run.fresh_marker(workdir), "w", encoding="utf-8") as fh:
        fh.write("")
    resume, why = builder_run.choose_resume(workdir)
    check("builder-fresh forces a fresh session and consumes the marker",
          resume == "" and "requested" in why and not os.path.exists(builder_run.fresh_marker(workdir)))

    high_sess = "22222222-2222-2222-2222-222222222222"
    write_rollout(tmp, high_sess, [token_event(59876, 155648)])
    with open(os.path.join(orch, "builder-sessions.json"), "w", encoding="utf-8") as fh:
        json.dump({"threads": {thread: {"session": high_sess, "steps": 3}}}, fh)
    resume, why = builder_run.choose_resume(workdir)
    check("past threshold starts a fresh session automatically",
          resume == "" and "context" in why)

    # ------------------------------------------------ finish_watch result context/step
    job = "job-test"
    os.environ["ORCH_JOB"] = job
    with open(os.path.join(orch, "builder-sessions.json"), "w", encoding="utf-8") as fh:
        json.dump({"threads": {thread: {"session": high_sess, "steps": 7}}}, fh)
    builder_run.finish_watch(workdir, os.path.join(workdir, "task-1.md"), "", rollout,
                             "PASS", 0, 0.0)
    result = json.load(open(builder_run.result_path(workdir), encoding="utf-8"))
    check("finish_watch stores context and step 1 for a fresh session",
          result.get("context", {}).get("used") == 59876 and result.get("step") == 1
          and result.get("resumed") is False)
    os.environ.pop("ORCH_JOB", None)
    if old is None:
        os.environ.pop("ORCH_BUILDER_CODEX_HOME", None)
    else:
        os.environ["ORCH_BUILDER_CODEX_HOME"] = old

# ------------------------------------------------ server update check + install
check("parse_version compares tags", server.parse_version("v0.2.6") > server.parse_version("0.2.5"))


def fake_release(tag="v0.2.6"):
    return {"tag": tag, "url": "https://github.com/leonfresh/orca-harness/releases/tag/" + tag,
            "published_at": "2026-12-15T00:00:00Z",
            "assets": [{"name": "Orca-Harness-win64.zip",
                        "browser_download_url": "https://github.com/leonfresh/orca-harness/releases/download/%s/Orca-Harness-win64.zip" % tag,
                        "size": 10}]}


info = server.check_for_update(force=True, fetcher=fake_release, current="0.2.5")
check("newer release is detected with its zip asset",
      info["update_available"] and info["latest"] == "v0.2.6"
      and info["asset"].get("name") == "Orca-Harness-win64.zip")
same = server.check_for_update(force=True, fetcher=lambda: fake_release("v0.2.5"), current="0.2.5")
check("same version is not an update", not same["update_available"])


def boom():
    raise RuntimeError("offline")


err = server.check_for_update(force=True, fetcher=boom, current="0.2.5")
check("offline check reports an error without crashing", not err["update_available"] and "offline" in err["error"])

with tempfile.TemporaryDirectory() as tmp:
    # Non-portable checkout: apply refuses and points at the release page.
    root = os.path.join(tmp, "checkout")
    os.makedirs(root)
    with open(os.path.join(root, "server.py"), "w", encoding="utf-8") as fh:
        fh.write("old\n")
    res = server.perform_update(root=root, fetcher=lambda: fake_release("v0.2.6"))
    check("non-portable build gets release url instead of self-update",
          not res.get("ok") and res.get("portable") is False and "releases/tag/v0.2.6" in res.get("url", ""))

    # Portable install: zip installs app files only, keeps runtime and blocks zip-slip.
    portable = os.path.join(tmp, "Orca-Harness-win64")
    os.makedirs(os.path.join(portable, "static"))
    open(os.path.join(portable, "Orca Harness.cmd"), "w").close()
    open(os.path.join(portable, "python.exe"), "w").close()
    with open(os.path.join(portable, "python312.dll"), "w") as fh:
        fh.write("runtime")
    with open(os.path.join(portable, "server.py"), "w") as fh:
        fh.write("old server")
    with open(os.path.join(portable, "static", "app.js"), "w") as fh:
        fh.write("old app")
    zpath = os.path.join(tmp, "new.zip")
    with zipfile.ZipFile(zpath, "w") as zf:
        zf.writestr("server.py", "new server")
        zf.writestr("builder_run.py", "new builder")
        zf.writestr("static/app.js", "new app")
        zf.writestr("python.exe", "new python")
        zf.writestr("python312.dll", "new runtime")
        zf.writestr("desktop.ini", "ignore")
        zf.writestr("../evil.txt", "nope")
    out = server.install_update_zip(zpath, portable)
    check("portable update copies app files",
          open(os.path.join(portable, "server.py")).read() == "new server"
          and open(os.path.join(portable, "builder_run.py")).read() == "new builder"
          and open(os.path.join(portable, "static", "app.js")).read() == "new app"
          and out["copied"] == 3)
    check("portable update leaves the runtime and skips traversal",
          open(os.path.join(portable, "python.exe")).read() == ""
          and open(os.path.join(portable, "python312.dll")).read() == "runtime"
          and not os.path.exists(os.path.join(tmp, "evil.txt")))

# ------------------------------------------------ director profile reload + worker tools note
with tempfile.TemporaryDirectory() as tmp:
    ws = os.path.join(tmp, "ws")
    os.makedirs(ws)
    profile_file = os.path.join(tmp, "test.config.toml")
    with open(profile_file, "w", encoding="utf-8") as fh:
        fh.write('developer_instructions = """OLD_PROFILE_INSTRUCTIONS"""\n')
    app = server.App(workspace=ws, profile="test", model="gpt-test", port=4399,
                     profile_file=profile_file)
    before = app._director_instructions() or ""
    check("director reads the profile's instructions",
          "OLD_PROFILE_INSTRUCTIONS" in before)
    with open(profile_file, "w", encoding="utf-8") as fh:
        fh.write('developer_instructions = """NEW_PROFILE_INSTRUCTIONS"""\n')
    after = app._director_instructions() or ""
    check("director profile edits reload without restart",
          "NEW_PROFILE_INSTRUCTIONS" in after and "OLD_PROFILE_INSTRUCTIONS" not in after)
    check("director is told the worker's real tools",
          "does NOT have" in after and "`read_exact`" in after
          and "`write_file`" in after and "`exec_command`" in after)

# ------------------------------------------------ result turn context line
line = server.format_worker_context({"context": {"used": 59876, "window": 155648}, "step": 7})
check("worker context line formats used/window and step",
      line == "Worker context: 60k / 156k \u00b7 step 7")

# ------------------------------------------------ repeated builder failure guard
repair = server.director_savings_instructions({"localRepair": True})
check("localRepair lets the Worker loop fix-and-recheck instead of one correction",
      "3 cycles" in repair and "at most one targeted correction" not in repair.lower()
      and "one correction" not in repair.lower())
check("failure verdict reads rc and the report's first line",
      server.App._builder_report_failed({"rc": 1, "report": "**PASS**"})
      and server.App._builder_report_failed({"rc": 0, "report": "**FAIL**\n- x"})
      and server.App._builder_report_failed({"rc": 0, "report": "FAIL - 0 pass 2 fail"})
      and server.App._builder_report_failed({"rc": 0, "report": "PASS: not yet; fixture failure"})
      and server.App._builder_report_failed(
          {"rc": 0, "report": "**PASS**", "trace": "verdict: THRASHED"})
      and not server.App._builder_report_failed(
          {"rc": 0, "report": "**PASS** - 9 pass, 0 fail, no failures"})
      and not server.App._builder_report_failed({"rc": 0, "report": "Done. All good."}))
with tempfile.TemporaryDirectory() as tmp:
    ws = os.path.join(tmp, "ws")
    os.makedirs(ws)
    profile_file = os.path.join(tmp, "test.config.toml")
    with open(profile_file, "w", encoding="utf-8") as fh:
        fh.write('developer_instructions = """test profile"""\n')
    app = server.App(workspace=ws, profile="test", model="gpt-test", port=4399,
                     profile_file=profile_file)
    turn_ok = app._result_turn({"rc": 0, "report": "**PASS** - ok"}, [])
    check("a passing step adds no failure notice", "Harness notice" not in turn_ok
          and "Harness note" not in turn_ok)
    turn_one = app._result_turn({"rc": 1, "report": "**FAIL** - x"}, [], fail_streak=1)
    check("first failure asks for a fix-and-recheck loop without forbidden tools",
          "up to 3 cycles" in turn_one and "never ask for read_exact" in turn_one)
    turn_two = app._result_turn({"rc": 1, "report": "**FAIL** - x"}, [], fail_streak=2)
    check("repeated failure notice names the loop and the stop rule",
          "failed 2 builder steps in a row" in turn_two
          and "Do NOT send another brief" in turn_two
          and "report the blocker to Leon" in turn_two)

failed = [name for name, ok in checks if not ok]
print("%d/%d checks passed" % (len(checks) - len(failed), len(checks)))
if failed:
    print("FAILED: " + "; ".join(failed))
    sys.exit(1)
