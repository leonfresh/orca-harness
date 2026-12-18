#!/usr/bin/env python3
"""Run the local builder as the REAL Codex TUI in ONE persistent Windows Terminal tab,
stream that run into the Orch Lab's Builder column, and hand the result to the
director as its next turn.

Why the harness owns this: a resumed TUI shows its history at the moment it opens
and never live-syncs another client's turns, so a viewer attached to a thread
somebody else drives is a mirror, not the work. For Leon to watch the real thing,
the process that does the work must be the visible terminal.

Three consequences of that, all fixed here:

* One tab, not one per step. A small dispatcher runs in the tab and reuses it for
  every step (and every job) until it is closed.
* The director's shell command must NOT stay open for the whole run: Codex kills a
  command after ~10 minutes, which left the TUI running and holding the lock (the
  744 stall). The command now returns at once; when the step finishes the harness
  sends the director the report, trace and shots as a new turn.
* The second column mirrors the run's own rollout into .orchestrator/builder.log,
  in the shape the column already understands (exec / codex / result blocks).

Usage, from the workspace root (the director calls this instead of qwen-exec):
    C:\\Users\\leonf\\NextJs\\orca-harness\\builder-run.cmd .orchestrator\\task-N.md
"""
from __future__ import annotations

import argparse
import hashlib
from datetime import datetime, timezone
import base64
import glob
import json
import mimetypes
import os
import re
import shutil
import struct
import subprocess
import sys
import time
import urllib.request
from collections import Counter, deque

ORCH = ".orchestrator"
ORCH_ROOT = os.path.dirname(os.path.abspath(__file__))
STATE_FILE = os.path.join(ORCH_ROOT, "state.json")
from savings import (build_repo_map, compact_report_text, dedup_shots_for_director,
                     load_savings, trace_scope_for_fresh)
BUILDER_PROFILE = "orch-builder"
NODE = r"C:\nvm4w\nodejs\node.exe"
CODEX_JS = r"C:\nvm4w\nodejs\node_modules\@openai\codex\bin\codex.js"
CODEX_CMD = r"C:\nvm4w\nodejs\codex.cmd"
DEFAULT_CODEX_HOME = r"C:\Users\leonf\ai-os\dashboard\data\codex\raw-local"
CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0
RUN_CAP = 60 * 50            # a run that goes this long is lost
POLL = 0.5
TAB_TITLE = "qwen-hyper \u00b7 orca-harness"
IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".webp")
# Self-heal is process-level only: it never edits code or the workspace, it writes a marker under
# .orchestrator, logs a receipt and lets Leon/the harness act. "off" disables all of it.
SELF_HEAL = (os.environ.get("ORCH_SELF_HEAL") or "process").strip().lower()
STALL_SECS = float(os.environ.get("ORCH_STALL_SECS") or 300)   # builder.log silent this long = stalled
STALL_EVERY = 5.0      # sample cadence; long enough to stay cheap, short enough to notice a stall
# Worker sessions are never routinely auto-compacted (229 compactions = 2 h 37 m of one
# thread on the 3090, Leon 2026-12-15). The profile keeps only a high safety limit; a
# fresh Worker session starts instead when context passes FRESH_AT_TOKENS or when the
# Orchestrator writes `.orchestrator/builder-fresh` before builder-run.
FRESH_AT_TOKENS = int(os.environ.get("ORCH_FRESH_TOKENS") or 45000)
COMPACT_SAFETY_FRACTION = 0.85

STATUS = re.compile(r"unsupported call|Invalid base64|Process exited with code [1-9]|"
                    r"exit code [1-9]\b|Traceback \(most recent call last\)|HTTP [45]\d\d|"
                    r"not recognized as the name of a cmdlet", re.I)

# Live loop guard (2026-12-16): on task-72185 the worker retried one failing patch 160
# times because its argument quoting was wrong. Steer it out as soon as a call repeats.
# 2026-12-18: task-72248 alternated two search commands ~400 times, one exiting 0 and
# one exiting 1, so the failed-call-only counter reset on every other call and never
# fired. The guard now counts identical calls with the same output, success included.
# 2026-12-18 10:45: task-72256 reran the same failing check 15 times with a write_file
# between runs, so every edit reset the history; LOOP_GUARD_STUCK counts failures of
# the same command across edits and only resets when that command succeeds.
LOOP_GUARD_ON = (os.environ.get("ORCH_LOOP_GUARD") or "1").strip().lower() not in ("0", "off", "false", "no")
LOOP_GUARD_REPEAT = int(os.environ.get("ORCH_LOOP_REPEAT") or 3)
LOOP_GUARD_STREAK = int(os.environ.get("ORCH_LOOP_STREAK") or 12)
LOOP_GUARD_COOLDOWN = float(os.environ.get("ORCH_LOOP_COOLDOWN") or 20.0)
LOOP_GUARD_WINDOW = int(os.environ.get("ORCH_LOOP_WINDOW") or 8)
LOOP_GUARD_STUCK = int(os.environ.get("ORCH_LOOP_STUCK") or 6)
# 2026-12-18 20:40 (job 204031): the console steer cannot interrupt a running turn in the
# Codex TUI - the guard fired 8 times ("steered"), the text never reached the rollout,
# and the Worker reran the same failing ffmpeg check 38 times. After this many hits on
# the SAME loop the watcher now force-stops the Worker and ends the step as blocked, so
# the director gets an honest report instead of waiting for a loop that never ends.
LOOP_GUARD_STOP_HITS = int(os.environ.get("ORCH_LOOP_STOP_HITS") or 2)


# --------------------------------------------------------------------- helpers
def orch_root(workdir: str) -> str:
    """The shared .orchestrator folder: the pointers and maps that outlive one job."""
    return os.path.join(workdir, ORCH)


def current_job(workdir: str) -> str:
    """The job this step belongs to: pinned in the tab's environment, else the harness
    pointer `<workdir>/.orchestrator/current-job.txt` written just before the launch."""
    pinned = (os.environ.get("ORCH_JOB") or "").strip()
    if pinned:
        return pinned
    try:
        with open(os.path.join(orch_root(workdir), "current-job.txt"), "r",
                  encoding="utf-8") as fh:
            return fh.read(400).strip()
    except OSError:
        return ""


def orch_dir(workdir: str) -> str:
    """One folder per job: .orchestrator/jobs/<id>/ holds that job's log, report, shots
    and tab markers, so two runs can never truncate each other (2026-12-13). A run with
    no job id - an old task file, a hand-run qwen-exec - keeps the flat folder."""
    job = current_job(workdir)
    if job:
        return os.path.join(orch_root(workdir), "jobs", job)
    return orch_root(workdir)


def read_text(path: str, limit: int = 4096) -> str:
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            return fh.read(limit).strip()
    except OSError:
        return ""


def read_json(path: str) -> dict:
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def write_json(path: str, data: dict) -> None:
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2)
    except OSError as exc:
        print("[builder] could not write %s: %s" % (path, exc))


def read_queue(path: str) -> list:
    """The builder queue is a JSON ARRAY, and read_json above only returns dicts - which
    is why a queued step never popped (2026-12-14). Never read the queue with read_json."""
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


# --------------------------------------------------- the chosen local builder model
def builder_choice() -> dict:
    """The server + model picked in Settings (state.json, written by server.py)."""
    choice = read_json(STATE_FILE).get("builder") or {}
    if isinstance(choice, dict) and choice.get("url") and choice.get("model"):
        return choice
    return {}


def compact_safety_limit(window: int) -> int:
    """The one auto-compaction limit left in a Worker profile: a safety net near the top
    of the window instead of the old routine limit that compacted every step."""
    if window > 0:
        return max(8000, int(window * COMPACT_SAFETY_FRACTION))
    return 140000


def ensure_compact_safety(path: str, window: int = 0) -> None:
    """Lift model_auto_compact_token_limit in an existing profile to the safety net
    (replacing e.g. the old 60k routine limit), leaving everything else in the file alone."""
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            text = fh.read()
    except OSError:
        return
    if not window:
        m = re.search(r"(?m)^\s*model_context_window\s*=\s*(\d+)", text)
        window = int(m.group(1)) if m else 0
    wanted = compact_safety_limit(window)
    line = "model_auto_compact_token_limit = %d" % wanted
    pat = re.compile(r"(?m)^\s*model_auto_compact_token_limit\s*=\s*\d+[ \t]*$")
    if pat.search(text):
        new = pat.sub(line, text, count=1)
    else:
        m = re.search(r"(?m)^\s*model_context_window\s*=\s*\d+[ \t]*$", text)
        if m:
            new = text[:m.end()] + "\n" + line + text[m.end():]
        else:
            new = text.rstrip("\n") + "\n" + line + "\n"
    if new != text:
        try:
            with open(path, "w", encoding="utf-8", newline="") as fh:
                fh.write(new)
        except OSError:
            pass


def ensure_builder_profile(choice: dict) -> None:
    """A Codex profile in the builder's own CODEX_HOME that points at the chosen server.

    Codex reads `-p <name>` as $CODEX_HOME/<name>.config.toml, so writing this file is
    all it takes to move the builder onto Ollama, LM Studio, another vLLM, etc."""
    base = str(choice.get("url") or "").rstrip("/")
    if not base.endswith("/v1"):
        base += "/v1"
    model = str(choice.get("model") or "qwen4").replace('"', "")
    lines = [
        "# Written by orca-harness builder_run.py from Settings > Local builder model.",
        'model = "%s"' % model,
        'model_provider = "orchbuilder"',
    ]
    try:
        window = int(choice.get("max_model_len") or 0)
    except (TypeError, ValueError):
        window = 0
    if window > 0:
        lines.append("model_context_window = %d" % window)
    lines.append("model_auto_compact_token_limit = %d" % compact_safety_limit(window))
    lines += [
        "",
        "[model_providers.orchbuilder]",
        'name = "Orch Lab builder"',
        'base_url = "%s"' % base,
        'env_key = "LOCAL_API_KEY"',
        'wire_api = "responses"',
        "",
    ]
    path = os.path.join(codex_home(), BUILDER_PROFILE + ".config.toml")
    try:
        os.makedirs(codex_home(), exist_ok=True)
        current = read_text(path)
        wanted = "\n".join(lines)
        if current != wanted:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(wanted)
    except OSError as exc:
        print("[builder] could not write the builder profile: %s" % exc)


def builder_target() -> tuple:
    """(profile, model) for this run: the saved choice, or the legacy hyperqwen default."""
    choice = builder_choice()
    if choice:
        ensure_builder_profile(choice)
        return BUILDER_PROFILE, str(choice["model"])
    legacy = os.path.join(codex_home(), "hyperqwen.config.toml")
    if os.path.isfile(legacy):
        ensure_compact_safety(legacy)
        return "hyperqwen", "qwen4"
    raise RuntimeError(
        "No local Worker model is selected. Open Settings > Local Worker model "
        "(or run the setup wizard) and pick a model first.")


# ------------------------------------------------------- the eyes, for a blind builder
IMAGE_REJECT = re.compile(
    r"at most 0 image|image\(s\) may be provided|does not support image|"
    r"image input.*not supported", re.I)


def image_rejection(text: str) -> bool:
    return bool(IMAGE_REJECT.search(str(text or "")))


def vision_choice() -> dict:
    v = read_json(STATE_FILE).get("vision") or {}
    if isinstance(v, dict) and v.get("url") and v.get("model"):
        return v
    return {}


def describe_shots_text(workdir: str, since: float, limit: int = 3) -> str:
    """Describe this run's new screenshots with the configured vision model.

    The builder cannot accept images; when a task still makes it try, the harness
    routes the picture to the local vision server and hands back text instead."""
    vision = vision_choice()
    if not vision:
        return ""
    shots = [p for _stamp, p in run_shots(workdir, since)][-limit:]
    if not shots:
        return ""
    base = str(vision.get("url") or "").rstrip("/")
    api = base + ("/chat/completions" if base.endswith("/v1") else "/v1/chat/completions")
    lines, described = [], {}
    for path in shots:
        try:
            with open(path, "rb") as fh:
                raw = fh.read(8 * 1024 * 1024)
        except OSError:
            continue
        mime = mimetypes.guess_type(path)[0] or "image/png"
        payload = {
            "model": vision.get("model"),
            "max_tokens": 220,
            "temperature": 0,
            "messages": [{"role": "user", "content": [
                {"type": "text", "text":
                 "Name the visible defects in this screenshot and where they are: layout, "
                 "overlaps, missing content, clipped text. Short."},
                {"type": "image_url", "image_url": {
                    "url": "data:%s;base64,%s" % (mime, base64.b64encode(raw).decode("ascii"))}},
            ]}],
        }
        try:
            req = urllib.request.Request(api, data=json.dumps(payload).encode("utf-8"),
                                         headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=120) as resp:
                data = json.loads(resp.read(2_000_000).decode("utf-8", "replace"))
            text = (((data.get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()
        except Exception as exc:
            text = "(vision check failed: %s)" % str(exc)[:120]
        if text:
            described[path] = " ".join(text.split())
            lines.append("- %s:\n  %s" % (os.path.basename(path), described[path]))
    if described:
        write_json(os.path.join(orch_dir(workdir), "shots-vision.json"),
                   {"shots": described, "model": vision.get("model"),
                    "url": vision.get("url"), "at": time.time()})
    return ("Vision model's read of this step's shots (the builder cannot receive images):\n"
            + "\n".join(lines)) if lines else ""


def codex_home() -> str:
    """The BUILDER's own Codex home, never the director's.

    The director's app-server forces CODEX_HOME=~/.codex into the environment of every
    command it runs, so reading os.environ["CODEX_HOME"] here would drag the builder
    onto the director's OpenAI config (and its session store). Pin the local home.
    On another machine: set ORCH_BUILDER_CODEX_HOME, or the harness keeps its own
    ~/.codex-orch so it never edits the Codex install you use by hand.
    """
    pinned = os.environ.get("ORCH_BUILDER_CODEX_HOME")
    if pinned:
        return pinned
    if os.path.isdir(DEFAULT_CODEX_HOME):
        return DEFAULT_CODEX_HOME
    return os.path.join(os.path.expanduser("~"), ".codex-orch")


def env_for_builder() -> dict:
    env = dict(os.environ)
    env["CODEX_HOME"] = codex_home()
    env["LOCAL_API_KEY"] = env.get("LOCAL_API_KEY") or "local"
    return env


def pid_alive(pid: int) -> bool:
    if os.name != "nt":
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False
    try:
        import ctypes
        handle = ctypes.windll.kernel32.OpenProcess(0x1000, False, int(pid))
        if not handle:
            return False
        ctypes.windll.kernel32.CloseHandle(handle)
        return True
    except Exception:
        return False


def builder_pids(workdir: str) -> list[int]:
    """node processes running Codex in this folder (any subcommand)."""
    if os.name != "nt":
        return []
    w = workdir.replace("'", "''").lower()
    ps = ("$w = '" + w + "'; "
          "Get-CimInstance Win32_Process -Filter \"Name='node.exe'\" | "
          "Where-Object { $_.CommandLine -and $_.CommandLine.Contains('codex') -and "
          "$_.CommandLine.ToLower().Contains($w) -and "
          "$_.ProcessId -ne " + str(os.getpid()) + " } | "
          "Select-Object -ExpandProperty ProcessId")
    try:
        out = subprocess.check_output(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps],
            stderr=subprocess.DEVNULL, timeout=25, creationflags=CREATE_NO_WINDOW)
        return [int(x) for x in out.decode("utf-8", "replace").split() if x.strip().isdigit()]
    except Exception:
        return []


def kill_pids(pids: list[int]) -> None:
    for pid in pids:
        try:
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"],
                           capture_output=True, creationflags=CREATE_NO_WINDOW)
        except OSError:
            pass


def clear_report(report: str) -> None:
    try:
        if os.path.exists(report):
            os.remove(report)
    except OSError:
        pass


def session_path(workdir: str) -> str:
    return os.path.join(orch_root(workdir), "builder-session.json")


def sessions_path(workdir: str) -> str:
    """Every director thread's builder session, so switching between director
    sessions resumes the matching builder instead of starting a fresh one."""
    return os.path.join(orch_root(workdir), "builder-sessions.json")


def load_session(workdir: str) -> dict:
    return read_json(session_path(workdir))


def _session_map(workdir: str) -> dict:
    data = read_json(sessions_path(workdir))
    threads = data.get("threads")
    return threads if isinstance(threads, dict) else {}


def session_for_thread(workdir: str, thread: str) -> str:
    entry = _session_map(workdir).get(thread or "") or {}
    return str(entry.get("session") or "").strip()


def remember_session(workdir: str, thread: str, session: str, steps=None) -> None:
    if not thread or not session:
        return
    threads = _session_map(workdir)
    prev = threads.get(thread) or {}
    threads[thread] = {
        "session": session,
        "steps": int(steps if steps is not None else (prev.get("steps") or 0)) + (0 if steps is not None else 1),
        "updated": time.time(),
    }
    write_json(sessions_path(workdir), {"threads": threads})


def session_to_resume(workdir: str) -> str:
    """The builder session that belongs to the CURRENT director thread.

    A new director session maps to nothing, so the builder starts fresh; an older
    director session that comes back maps to its own builder session and resumes it.
    """
    thread = read_text(os.path.join(orch_root(workdir), "orch-thread.txt")).strip()
    if thread:
        mapped = session_for_thread(workdir, thread)
        if mapped:
            return mapped
    data = load_session(workdir)
    sid = str(data.get("session") or "").strip()
    stored = str(data.get("thread") or "").strip()
    if not sid:
        return ""
    if thread and stored and thread != stored:
        return ""            # a different director thread is a different job
    return sid


def rollout_context(rollout: str | None, max_bytes: int = 8 * 1024 * 1024) -> dict:
    """Latest context usage from a rollout's token_count events: {'used', 'window'}.
    Reads backwards in chunks, so a 250 MB rollout costs only a few KB."""
    if not rollout:
        return {}
    try:
        size = os.path.getsize(rollout)
        with open(rollout, "rb") as fh:
            chunk = 512 * 1024
            while True:
                start = max(0, size - chunk)
                fh.seek(start)
                blob = fh.read(size - start)
                lines = blob.split(b"\n")
                if start > 0:
                    lines = lines[1:]
                for raw in reversed(lines):
                    if b"token_count" not in raw:
                        continue
                    try:
                        rec = json.loads(raw.decode("utf-8", "replace"))
                    except ValueError:
                        continue
                    if rec.get("type") != "event_msg":
                        continue
                    payload = rec.get("payload") or {}
                    if payload.get("type") != "token_count":
                        continue
                    info = payload.get("info")
                    if not isinstance(info, dict):
                        continue
                    usage = info.get("last_token_usage") or {}
                    if not isinstance(usage, dict):
                        continue
                    used = usage.get("total_tokens")
                    if used is None:
                        used = (int(usage.get("input_tokens") or 0)
                                + int(usage.get("output_tokens") or 0))
                    used = int(used or 0)
                    window = int(info.get("model_context_window") or 0)
                    if used > 0:
                        return {"used": used, "window": window}
                if start == 0 or chunk >= max_bytes:
                    return {}
                chunk = min(chunk * 2, max_bytes)
    except (OSError, ValueError, TypeError):
        return {}


def session_context(workdir: str, session: str) -> dict:
    """Context usage of a Worker session (its rollout lives in the builder's CODEX_HOME)."""
    if not session:
        return {}
    root = os.path.join(codex_home(), "sessions")
    rollout = find_rollout(root, 0, workdir, session)
    return rollout_context(rollout) if rollout else {}


def fresh_marker(workdir: str) -> str:
    """The Orchestrator writes this file before builder-run to force a fresh Worker."""
    return os.path.join(orch_root(workdir), "builder-fresh")


def choose_resume(workdir: str) -> tuple[str, str]:
    """(session to resume or '', why a fresh session is used instead).

    A fresh Worker wins when the Orchestrator wrote `.orchestrator/builder-fresh`, or when
    the mapped Worker session's context passed FRESH_AT_TOKENS. Routine auto-compaction is
    off, so a fresh session with the Orchestrator's stand-alone task brief replaces it."""
    resume = session_to_resume(workdir)
    marker = fresh_marker(workdir)
    if os.path.exists(marker):
        try:
            os.remove(marker)
        except OSError:
            pass
        return "", "requested by the Orchestrator"
    if resume and FRESH_AT_TOKENS > 0:
        ctx = session_context(workdir, resume)
        used = int(ctx.get("used") or 0)
        if used and used >= FRESH_AT_TOKENS:
            return "", "worker context %dk reached %dk" % (
                round(used / 1000), round(FRESH_AT_TOKENS / 1000))
    return resume, ""


def rollout_session_id(path: str) -> str:
    m = re.search(r"-([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})\.jsonl$",
                  os.path.basename(path))
    return m.group(1) if m else ""


def rollout_identity(path: str | None) -> tuple:
    """Stable fingerprint of one rollout generation for pre/post-run comparison."""
    if not path:
        return ("",)
    try:
        stat = os.stat(path)
    except OSError:
        return (os.path.normcase(os.path.abspath(path)),)
    with open(path, "rb") as fh:
        head = fh.read(4096)
    return (os.path.normcase(os.path.abspath(path)), stat.st_dev,
            stat.st_ino, stat.st_size, int(stat.st_mtime_ns),
            hashlib.sha256(head).hexdigest())


def rollout_timestamp(rec: dict) -> float:
    """Parse rollout timestamps, including ISO 8601 strings used by real files."""
    value = rec.get("timestamp") if isinstance(rec, dict) else None
    if isinstance(value, bool):
        return 0.0
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return 0.0
        try:
            parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError:
            return 0.0
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.timestamp()
    return 0.0


def find_rollout(root: str, since: float, workdir: str, session: str) -> str | None:
    if not os.path.isdir(root):
        return None
    if session:
        hits = glob.glob(os.path.join(root, "**", "rollout-*%s.jsonl" % session), recursive=True)
        if hits:
            try:
                return max(hits, key=os.path.getmtime)
            except OSError:
                return None
    best, best_t = None, 0.0
    for dirpath, _dirs, files in os.walk(root):
        for name in files:
            if not name.endswith(".jsonl"):
                continue
            path = os.path.join(dirpath, name)
            try:
                stamp = os.path.getmtime(path)
            except OSError:
                continue
            if stamp < since - 5 or stamp <= best_t:
                continue
            try:
                with open(path, "r", encoding="utf-8", errors="replace") as fh:
                    first = json.loads(fh.readline() or "{}")
                cwd = str(((first.get("payload") or {}).get("cwd") or "")).lower()
            except (OSError, ValueError):
                cwd = ""
            if cwd == workdir.lower():
                best, best_t = path, stamp
    return best


def png_size(path: str):
    try:
        with open(path, "rb") as fh:
            head = fh.read(24)
        if head[:8] != b"\x89PNG\r\n\x1a\n":
            return None
        return struct.unpack(">II", head[16:24])
    except OSError:
        return None


def set_title(text: str) -> None:
    if os.name != "nt":
        return
    try:
        import ctypes
        ctypes.windll.kernel32.SetConsoleTitleW(text)
    except Exception:
        pass


# ------------------------------------------------------------- tab markers
# One tab serves the whole folder, so its markers are FLAT (.orchestrator/, not per job):
# the launcher and the tab must always agree on where the queue and the "a step is
# running" lock live, whatever current-job.txt happens to say at that moment.
def tab_ready(workdir: str) -> str:
    return os.path.join(orch_root(workdir), "builder-tab.ready.json")


def tab_request(workdir: str) -> str:
    return os.path.join(orch_root(workdir), "builder-request.json")


def tab_active(workdir: str) -> str:
    return os.path.join(orch_root(workdir), "builder-active.json")


def queue_path(workdir: str) -> str:
    return os.path.join(orch_root(workdir), "builder-queue.json")


def result_path(workdir: str) -> str:
    return os.path.join(orch_dir(workdir), "builder-result.json")


def done_path(workdir: str) -> str:
    return os.path.join(orch_dir(workdir), "builder-done.txt")


def stall_path(workdir: str) -> str:
    return os.path.join(orch_root(workdir), "builder-stall.json")


def self_heal_on() -> bool:
    return SELF_HEAL != "off"


def heal_receipt(workdir: str, job: str, action: str, reason: str, outcome: str) -> None:
    """One line per recovery attempt, in .orchestrator/log.md only. Never required for a run to work."""
    if not self_heal_on():
        return
    try:
        with open(os.path.join(orch_root(workdir), "log.md"), "a", encoding="utf-8") as fh:
            fh.write("- %s | job %s | %s | %s | %s\n"
                     % (time.strftime("%Y-%m-%d %H:%M:%S"), job or "-", action, reason, outcome))
    except OSError:
        pass


def tab_is_live(workdir: str) -> bool:
    ready = read_json(tab_ready(workdir))
    if not ready:
        return False
    if os.path.normcase(str(ready.get("workdir") or "")) != os.path.normcase(workdir):
        return False
    # A marker left by an install that has since been renamed or deleted (orch-lab ->
    # orca-harness, 2026-12-14) names a pid that is alive but cannot serve: its script
    # is gone. Treat that as no tab, so ensure_tab opens a clean one instead of handing
    # the next step to a ghost.
    script = str(ready.get("script") or "")
    if not script or not os.path.isfile(script):
        return False
    if os.path.normcase(script) != os.path.normcase(os.path.abspath(__file__)):
        return False
    return pid_alive(int(ready.get("pid") or 0))


def tab_title(workdir: str) -> str:
    """One tab serves the whole folder, so its title names the harness, not a job."""
    return TAB_TITLE


def write_tab_shim(workdir: str) -> str:
    shim = os.path.join(orch_dir(workdir), "builder-tab.cmd")
    os.makedirs(os.path.dirname(shim), exist_ok=True)
    py = os.path.abspath(sys.executable)
    script = os.path.abspath(__file__)

    def q(p: str) -> str:
        return '"' + p.replace('"', '""') + '"'

    lines = [
        "@echo off",
        'set "CODEX_HOME=%s"' % codex_home(),
        'set "LOCAL_API_KEY=%s"' % (os.environ.get("LOCAL_API_KEY") or "local"),
        "cd /d %s" % q(workdir),
        "%s %s --tab %s" % (q(py), q(script), q(workdir)),
    ]
    with open(shim, "w", encoding="utf-8", newline="\r\n") as fh:
        fh.write("\n".join(lines) + "\n")
    return shim


def ensure_tab(workdir: str) -> bool:
    """The one builder tab for this folder. A live tab is reused; a dead one (or a
    marker pointing at a script that no longer exists) is replaced once."""
    if tab_is_live(workdir):
        return True
    try:
        os.remove(tab_ready(workdir))
    except OSError:
        pass
    shim = write_tab_shim(workdir)
    try:
        subprocess.Popen(["wt.exe", "-w", "0", "new-tab", "--title", tab_title(workdir),
                          "--suppressApplicationTitle", "cmd", "/k", "call", shim],
                         cwd=workdir)
    except OSError as exc:
        print("[builder] could not open Windows Terminal: %s" % exc)
        return False
    deadline = time.time() + 20
    while time.time() < deadline:
        if tab_is_live(workdir):
            return True
        time.sleep(0.3)
    print("[builder] the builder tab did not come up; running this step headless")
    return False


# ---------------------------------------------------------------- the TUI
def codex_cli() -> list[str]:
    """The codex entry point: this machine's node install, else `codex` on PATH."""
    if os.path.isfile(NODE) and os.path.isfile(CODEX_JS):
        return [NODE, CODEX_JS]
    exe = shutil.which("codex")
    return [exe] if exe else [NODE, CODEX_JS]


def codex_cmd() -> str:
    """The .cmd shim for `codex exec`, else whatever `codex` resolves to."""
    if os.path.isfile(CODEX_CMD):
        return CODEX_CMD
    return shutil.which("codex") or CODEX_CMD


def tui_argv(workdir: str, resume: str, prompt: str) -> list[str]:
    profile, model = builder_target()
    if resume:
        return codex_cli() + ["resume", resume, "-p", profile, "-m", model, "-C", workdir,
                              "-a", "never", "-s", "danger-full-access", "--no-alt-screen", prompt]
    return codex_cli() + ["-p", profile, "-m", model, "-a", "never",
                          "-s", "danger-full-access", "--no-alt-screen", prompt]


def write_done(workdir: str, rc: int) -> None:
    try:
        with open(done_path(workdir), "w", encoding="utf-8") as fh:
            fh.write(str(rc))
    except OSError:
        pass


# ------------------------------------------------------------- the mirror
def render_event(rec: dict) -> str:
    """The shape buildWorkerNodes() already understands: exec / codex / result."""
    kind = rec.get("type")
    payload = rec.get("payload") or {}
    if kind == "response_item":
        item = payload.get("type")
        if item == "function_call":
            name = payload.get("name") or "?"
            args = payload.get("arguments") or ""
            try:
                parsed = json.loads(args) if isinstance(args, str) else (args or {})
            except ValueError:
                parsed = {}
            if name == "exec_command" and isinstance(parsed, dict) and parsed.get("cmd"):
                cmd = str(parsed["cmd"])
            elif isinstance(parsed, dict) and parsed.get("path"):
                cmd = "%s %s" % (name, parsed["path"])
            elif isinstance(parsed, dict) and parsed.get("file_path"):
                cmd = "%s %s" % (name, parsed["file_path"])
            else:
                cmd = name
            return "\nexec\n%s\n" % " ".join(cmd.split())[:400]
        if item == "function_call_output":
            text = str(payload.get("output") or "")
            bad = bool(STATUS.search(" ".join(text.split())[:220]))
            lines = text.splitlines() or [text]
            head = "\n".join(lines[:16])
            if len(lines) > 16:
                head += "\n  ... [%d more lines]" % (len(lines) - 16)
            return " %s:\n%s\n" % ("failed" if bad else "succeeded", head)
        if item == "message" and payload.get("role") == "assistant" \
                and payload.get("status") == "completed":
            text = "".join((part.get("text") or "")
                           for part in (payload.get("content") or [])
                           if isinstance(part, dict))
            return "\ncodex\n%s\n" % text if text.strip() else ""
        if item == "reasoning":
            parts = list(payload.get("summary") or []) + list(payload.get("content") or [])
            text = "\n".join(str(p) for p in parts if str(p).strip())
            return "\nthinking\n%s\n" % text if text.strip() else ""
    elif kind == "event_msg" and payload.get("type") == "task_started":
        return "\n--- builder step ---\n"
    return ""


def _append(log: str, text: str) -> None:
    try:
        with open(log, "a", encoding="utf-8", errors="replace") as fh:
            fh.write(text)
            fh.flush()
    except OSError:
        pass


def _output_hash(text: str) -> str:
    """Hash a tool output after dropping the volatile wrapper lines (Chunk ID, Wall time,
    Original token count) and per-test timings, so the same command returning the same
    answer always matches even across runs (task-72248)."""
    keep = []
    for line in str(text or "").splitlines():
        s = line.strip()
        if s.startswith(("Chunk ID:", "Wall time:", "Original token count:")):
            continue
        keep.append(re.sub(r"\[\s*\d+(?:\.\d+)?\s*(?:ms|s|\u00b5s|ns)\s*\]", "[time]", line))
    return hashlib.sha1("\n".join(keep).encode("utf-8", "replace")).hexdigest()[:12]


def _is_mutation_call(name: str) -> bool:
    """A tool call that changes files clears the loop history. write_stdin does not."""
    n = (name or "").lower()
    if n in ("write_stdin", "write_stdin_output"):
        return False
    return any(part in n for part in ("write", "patch", "edit"))


class LoopGuard:
    """Steer the local builder out of a retry loop while it is still running.

    Three loop shapes are caught:
      * the same tool call returning the same result LOOP_GUARD_REPEAT times inside a
        sliding window of LOOP_GUARD_WINDOW completed calls since the last successful
        write_file (success included: task-72248 alternated a failing search and a
        passing search ~400 times, and counting only failures let the passing call
        reset it);
      * the same command failing LOOP_GUARD_STUCK times in a row even when write_file
        edits happen between the runs (task-72256 reran one check 15 times with an edit
        before each run, so the window reset every time);
      * LOOP_GUARD_STREAK failed calls in a row.
    A successful write_file/apply_patch clears the window so the normal edit -> run
    test -> fix cycle is not flagged, and a command still running ("Process running
    with session ID") is not counted as a returned call."""

    def __init__(self, repeat: int | None = None, streak: int | None = None,
                 cooldown: float | None = None, window: int | None = None,
                 stuck: int | None = None):
        self.repeat = LOOP_GUARD_REPEAT if repeat is None else repeat
        self.streak_limit = LOOP_GUARD_STREAK if streak is None else streak
        self.cooldown = LOOP_GUARD_COOLDOWN if cooldown is None else cooldown
        self.window = LOOP_GUARD_WINDOW if window is None else max(int(window), 1)
        self.stuck_limit = LOOP_GUARD_STUCK if stuck is None else max(int(stuck), 1)
        self.pending = {}
        self.history = deque(maxlen=self.window)
        self.loop_seen = Counter()
        self.fail_counts = Counter()
        self.stuck_fails = Counter()
        self.stuck_fired = {}
        self.streak = 0
        self.fired = {}
        self.streak_fired = False
        self.last_fire = -1e9

    def _reset(self):
        self.history.clear()
        self.loop_seen.clear()
        self.fail_counts.clear()
        self.streak = 0
        self.fired.clear()
        self.streak_fired = False

    def feed(self, payload: dict):
        kind = payload.get("type")
        if kind == "function_call":
            cid = payload.get("call_id")
            if cid:
                self.pending[cid] = (str(payload.get("name") or "?"),
                                     str(payload.get("arguments") or ""))
            return None
        if kind != "function_call_output":
            return None
        cid = payload.get("call_id")
        name, args = self.pending.pop(cid, ("?", "")) if cid else ("?", "")
        out = str(payload.get("output") or "")
        # Polling a command that is still running is normal, not a returned call.
        if "Process running with session ID" in out[:300]:
            return None
        head = " ".join(out.split())[:220]
        failed = bool(STATUS.search(head))
        if _is_mutation_call(name) and not failed:
            self._reset()
            return None
        key = (name, args)
        h = _output_hash(out)
        sig = (key, h)
        self.history.append((key, h, failed))
        self.loop_seen[sig] += 1
        if failed:
            self.streak += 1
            self.fail_counts[key] += 1
            self.stuck_fails[key] += 1
        else:
            self.streak = 0
            self.streak_fired = False
            self.stuck_fails.pop(key, None)
            self.stuck_fired.pop(("stuck", key), None)
        same = sum(1 for k, hh, _f in self.history if k == key and hh == h)
        hit = None
        if same >= self.repeat:
            hit = ("repeat" if failed else "loop", same, name)
        elif failed and self.stuck_fails[key] >= self.stuck_limit:
            hit = ("stuck", self.stuck_fails[key], name)
        elif self.streak >= self.streak_limit and not self.streak_fired:
            hit = ("streak", self.streak, name)
        if not hit:
            return None
        now = time.monotonic()
        if now - self.last_fire < self.cooldown:
            return None
        if hit[0] == "streak":
            self.streak_fired = True
            self.last_fire = now
            text = ("Loop guard: the last %d tool calls all failed. Stop, read the actual error, "
                    "change method, or stop and report the blocker." % self.streak)
        elif hit[0] == "stuck":
            loop_id = ("stuck", key)
            total = self.stuck_fails[key]
            prev = self.stuck_fired.get(loop_id)
            if prev is not None and (total < prev[0] + self.repeat
                                     or now - prev[1] < self.cooldown):
                return None
            self.stuck_fired[loop_id] = (total, now)
            self.last_fire = now
            text = ("Loop guard: this exact %s call has now failed %d times in a row, even with "
                    "edits in between. Stop repeating it - read the latest error, change "
                    "approach, or stop and report the blocker to the director." % (name, hit[1]))
        else:
            loop_id = (hit[0], key)
            total = self.loop_seen[sig]
            prev = self.fired.get(loop_id)
            if prev is not None and (total < prev[0] + self.repeat
                                     or now - prev[1] < self.cooldown):
                return None
            self.fired[loop_id] = (total, now)
            self.last_fire = now
            if hit[0] == "repeat":
                text = ("Loop guard: this exact %s call has already failed %d times with the "
                        "same result and nothing changed in between. Stop retrying it - "
                        "change method (write_file or run_python) or stop and report the "
                        "blocker." % (name, hit[1]))
            else:
                text = ("Loop guard: this exact %s call has now run %d times and returned the "
                        "same result every time (success included). Stop repeating it - read "
                        "the output you already have, change method (write_file or run_python), "
                        "or stop and report the blocker." % (name, hit[1]))
        return {"kind": hit[0], "count": hit[1], "tool": name, "text": text,
                "loop": (name if hit[0] == "streak" else "%s|%s" % (hit[0], args))}


def _steer_into_tab(pid: int, text: str, workdir: str) -> int:
    """Type text into the live tab's console from a throw-away helper process.

    inject_console_text calls FreeConsole/AttachConsole, which detaches THIS process
    from its own console. The watcher's stdout is the tab console, so calling it
    in-process made the next print() fail (invalid handle) and killed the watcher
    right after the first live steer (2026-12-18, job 080258). The child process
    does the console dance and the watcher keeps its console."""
    steer_file = os.path.join(orch_dir(workdir), "loop-guard-steer.txt")
    try:
        with open(steer_file, "w", encoding="utf-8") as fh:
            fh.write(text)
        proc = subprocess.run(
            [sys.executable, os.path.abspath(__file__), "--steer", str(pid), steer_file],
            capture_output=True, timeout=15)
        try:
            data = json.loads(proc.stdout.decode("utf-8", "replace") or "{}")
        except ValueError:
            data = {}
        return int(data.get("chars") or 0) if data.get("ok") else 0
    except Exception:
        return 0
    finally:
        try:
            os.remove(steer_file)
        except OSError:
            pass


def _fire_loop_guard(workdir: str, log: str, hit: dict) -> bool:
    """Type a loop-guard steer into the live Worker tab and show it in builder.log."""
    text = "".join(ch for ch in str(hit.get("text") or "")
                   if 32 <= ord(ch) <= 0xD7FF or 0xE000 <= ord(ch) <= 0xFFFF)
    if not text:
        return False
    pid = 0
    try:
        pid = int(read_json(tab_active(workdir)).get("pid") or 0)
    except (OSError, ValueError, TypeError):
        pid = 0
    written = 0
    if pid and pid_alive(pid):
        written = _steer_into_tab(pid, text, workdir)
    try:
        with open(log, "a", encoding="utf-8") as fh:
            fh.write("\nsteer\n%s\n" % text)
    except OSError:
        pass
    try:
        path = os.path.join(orch_dir(workdir), "loop-guard.json")
        prev = read_json(path)
        entry = {"at": round(time.time(), 3), "kind": hit.get("kind"),
                 "count": hit.get("count"), "tool": hit.get("tool"), "pid": pid,
                 "injected": bool(written), "chars": written}
        hits = prev.get("hits") if isinstance(prev.get("hits"), list) else []
        hits.append(entry)
        record = dict(entry)
        record["total"] = int(prev.get("total") or 0) + 1
        record["hits"] = hits[-50:]
        write_json(path, record)
    except OSError:
        pass
    try:
        print("[builder] loop guard (%s x%s on %s): %s" %
              (hit.get("kind"), hit.get("count"), hit.get("tool"),
               "steered" if written else "console inject failed"), flush=True)
    except OSError:
        pass
    return bool(written)


def _kill_worker_tree(workdir: str) -> int:
    """Force-stop the Worker TUI and its codex child. Only node.exe/codex.exe processes
    whose command line names the builder profile are touched; the tab dispatcher and the
    watcher are left alone."""
    if os.name != "nt":
        return 0
    ps = ("Get-CimInstance Win32_Process | Where-Object { ($_.Name -eq 'node.exe' -or "
          "$_.Name -eq 'codex.exe') -and $_.CommandLine -like '*%s*' } | "
          "ForEach-Object { $_.ProcessId }" % BUILDER_PROFILE)
    killed = 0
    try:
        res = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps],
                             capture_output=True, text=True, timeout=20)
        pids = [tok for tok in (res.stdout or "").split() if tok.isdigit()]
    except Exception:
        pids = []
    for pid in pids:
        try:
            r = subprocess.run(["taskkill", "/F", "/T", "/PID", pid],
                               capture_output=True, timeout=15)
            if r.returncode == 0:
                killed += 1
        except Exception:
            pass
    return killed


def _loop_guard_stop(workdir: str, log: str, hit: dict, hits: int, rollout: str | None,
                     task: str, resume: str, since: float,
                     trace_scope: tuple | None) -> None:
    """The steer was ignored: stop the Worker and end the step with an honest blocked
    report so the director can re-plan (2026-12-18 job 204031: 8 steers, 38 repeats)."""
    kind = hit.get("kind") or "loop"
    count = hit.get("count") or "?"
    tool = hit.get("tool") or "?"
    message = ("BUILDER STEP STOPPED BY THE LOOP GUARD: the Worker repeated the same %s call "
               "%s times (%s) and did not change course after %d steer attempt(s). The Worker "
               "was force-stopped, so there is NO report for this step and it is unverified. "
               "Do not send the same instruction again: write a different, smaller task that "
               "names what kept failing and a different approach." % (tool, count, kind, hits))
    killed = _kill_worker_tree(workdir)
    _append(log, "\n--- loop guard stopped the worker (%s x%s on %s), %d process(es) "
                 "terminated ---\n%s\n" % (kind, count, tool, killed, message))
    try:
        path = os.path.join(orch_dir(workdir), "loop-guard.json")
        rec = read_json(path)
        rec["stopped"] = True
        rec["stopped_at"] = round(time.time(), 3)
        rec["killed"] = killed
        write_json(path, rec)
    except OSError:
        pass
    finish_watch(workdir, task, resume, rollout, message, 1, since, trace_scope)


def watch_loop(workdir: str, task: str, resume: str, since: float) -> int:
    report = os.path.join(orch_dir(workdir), "builder-report.md")
    log = os.path.join(orch_dir(workdir), "builder.log")
    root = os.path.join(codex_home(), "sessions")
    rollout = find_rollout(root, since, workdir, resume)
    trace_scope = (rollout, 0, None, False)
    if rollout:
        try:
            trace_scope = (rollout, os.path.getsize(rollout),
                           rollout_identity(rollout), bool(resume))
        except OSError:
            trace_scope = (rollout, 0, None, bool(resume))
    try:
        if resume:
            # Same builder session, next step: keep the earlier steps on screen and
            # mark the seam. Steering the director used to wipe this column.
            with open(log, "a", encoding="utf-8") as fh:
                fh.write("\n\n--- next step in this session ---\n")
        else:
            open(log, "wb").close()
    except OSError:
        pass
    pos = os.path.getsize(rollout) if (rollout and resume) else 0
    pending = b""
    last_message = ""
    deadline = time.time() + RUN_CAP
    guard = LoopGuard() if LOOP_GUARD_ON else None
    guard_seen = {}
    while time.time() < deadline:
        if rollout is None:
            rollout = find_rollout(root, since, workdir, resume)
            if rollout:
                pos = os.path.getsize(rollout) if resume else 0
                trace_scope = (rollout, pos, rollout_identity(rollout), bool(resume))
        if rollout and os.path.exists(rollout):
            try:
                with open(rollout, "rb") as fh:
                    fh.seek(pos)
                    chunk = fh.read()
                    pos = fh.tell()
            except OSError:
                chunk = b""
            pending += chunk
            lines = pending.split(b"\n")
            pending = lines.pop() if lines else b""
            rendered = []
            guard_hits = []
            for raw in lines:
                try:
                    rec = json.loads(raw.decode("utf-8", "replace"))
                except ValueError:
                    continue
                text = render_event(rec)
                if text:
                    rendered.append(text)
                if guard:
                    payload = rec.get("payload")
                    if isinstance(payload, dict):
                        try:
                            hit = guard.feed(payload)
                        except Exception:
                            hit = None
                        if hit:
                            guard_hits.append(hit)
                payload = rec.get("payload") or {}
                if isinstance(payload, dict) and payload.get("type") == "task_complete":
                    if (payload.get("completed_at") or 0) >= since - 5:
                        last_message = str(payload.get("last_agent_message") or "")
                        err = payload.get("error")
                        emsg = str(err.get("message") or "") if isinstance(err, dict) else ""
                        if not last_message and emsg:
                            # An image sent to the text-only builder kills the turn and
                            # used to return silence. Report it, and route the picture
                            # to the vision model when one is configured.
                            last_message = ("BUILDER STEP FAILED before it could report:\n"
                                            + emsg[:800])
                            _append(log, "\n--- builder error ---\n" + emsg[:800] + "\n")
                            if image_rejection(emsg):
                                read = describe_shots_text(workdir, since)
                                if read:
                                    last_message += "\n\n" + read
                                    _append(log, "\n" + read + "\n")
                        if rendered:
                            _append(log, "".join(rendered))
                        finish_watch(workdir, task, resume, rollout, last_message, 0, since, trace_scope)
                        return 0
            if rendered:
                _append(log, "".join(rendered))
            for hit in guard_hits:
                lid = hit.get("loop") or (hit.get("kind"), hit.get("tool"))
                guard_seen[lid] = guard_seen.get(lid, 0) + 1
                _fire_loop_guard(workdir, log, hit)
                if guard_seen[lid] >= LOOP_GUARD_STOP_HITS:
                    _loop_guard_stop(workdir, log, hit, guard_seen[lid], rollout,
                                     task, resume, since, trace_scope)
                    return 1
        if os.path.exists(done_path(workdir)):
            finish_watch(workdir, task, resume, rollout, last_message, 0, since, trace_scope)
            return 0
        time.sleep(POLL)
    finish_watch(workdir, task, resume, rollout, last_message, 1, since, trace_scope)
    return 1


def finish_watch(workdir: str, task: str, resume: str, rollout: str | None,
                 message: str, rc: int, since: float, trace_scope: tuple | None = None) -> None:
    report = os.path.join(orch_dir(workdir), "builder-report.md")
    if message:
        try:
            with open(report, "w", encoding="utf-8") as fh:
                fh.write(message.rstrip() + "\n")
        except OSError:
            pass
    else:
        _append(os.path.join(orch_dir(workdir), "builder.log"),
                "\n--- the run ended without a final message ---\n")
    sid = rollout_session_id(rollout) if rollout else ""
    prev = load_session(workdir)
    thread = read_text(os.path.join(orch_root(workdir), "orch-thread.txt")).strip()
    same_thread = str(prev.get("thread") or "") == thread
    # A fresh session (resume == "") is step 1 even when it replaces an older session of
    # the same Orchestrator thread (auto-fresh or builder-fresh).
    steps = (int(prev.get("steps") or 0) + 1) if (same_thread and resume) else 1
    # Only a resumed run may fall back to the previous session id; a fresh session
    # (resume == "") must never inherit one, or a new director thread would map to
    # the old thread's builder and skip its /new.
    kept = sid or (str(prev.get("session") or "") if resume else "")
    # Keep a builder session per director thread: switching back to an older director
    # session then resumes the builder that belongs to it instead of starting over.
    remember_session(workdir, thread, kept, steps=steps)
    write_json(session_path(workdir), {
        "thread": thread,
        "session": kept,
        "steps": steps,
        "updated": time.time(),
        "resumed": bool(resume),
    })
    _sav = load_savings(read_json(STATE_FILE))
    scope_rollout, scope_offset, scope_identity, scope_resume = (
        trace_scope if isinstance(trace_scope, tuple) and len(trace_scope) == 4
        else (rollout, 0, None, bool(resume)))
    trace_rollout = rollout
    if (scope_rollout and rollout and scope_identity
            and rollout_identity(rollout)[:3] != scope_identity[:3]):
        trace_rollout = None
    elif scope_rollout != rollout:
        trace_rollout = rollout
    if scope_identity is None:
        scope_offset = 0
    scope_since, scoped_offset = trace_scope_for_fresh(
        _sav, trace_rollout, bool(scope_resume), since, scope_offset)
    _raw_shots = [p for _t, p in run_shots(workdir, since)][-12:]
    _required = any(word in (message or "").lower() for word in
                    ("screenshot", "visual", "canvas", "render"))
    _final_shots = dedup_shots_for_director(
        _raw_shots, required_visual=_required) if _sav.get("selectiveShots") else _raw_shots
    _guard = read_json(os.path.join(orch_dir(workdir), "loop-guard.json"))
    _trace = trace_text(trace_rollout, resume, savings=_sav,
                        since=scope_since, offset=scoped_offset,
                        identity=scope_identity, loop_guard=_guard)
    _contradictions = _pass_claim_contradictions(message, task, _trace, _final_shots, _guard)
    if _contradictions:
        _trace = ("!!! HARNESS CHECK: the report claims PASS but the evidence contradicts it: %s. "
                  "Do NOT accept this PASS - the step is unverified until a passing check exists."
                  % "; ".join(_contradictions)) + "\n" + _trace
        if "VERDICT: THRASHED" not in _trace.upper():
            _trace += "\nverdict: THRASHED - the report's PASS is contradicted by the evidence"
    write_json(result_path(workdir), {
        "rc": rc,
        "report": message,
        "trace": _trace,
        "contradictions": _contradictions,
        "shots": _final_shots,
        "session": sid,
        "resumed": bool(resume),
        "context": rollout_context(rollout),
        "step": steps,
        "task": os.path.basename(task),
        "finished": time.time(),
    })
    write_done(workdir, rc)


# ------------------------------------------------------------ trace and shots
def _exit_code(output: str):
    m = re.search(r"Process exited with code (-?\d+)", str(output or "")[:400])
    return int(m.group(1)) if m else None


def _search_no_match(name: str, args: str, code) -> bool:
    """A search tool exiting 1 means "no match", not a failed command. Only the last
    ;-separated segment decides the exit code (Get-Content ...; rg ... exits 1 when rg
    found nothing)."""
    if code != 1 or str(name or "") != "exec_command":
        return False
    try:
        cmd = str((json.loads(args) or {}).get("cmd") or "")
    except (ValueError, TypeError, AttributeError):
        cmd = str(args or "")
    segments = [s.strip() for s in cmd.split(";") if s.strip()]
    if not segments:
        return False
    return bool(re.match(r"^(rg|grep|findstr|select-string)\b", segments[-1].lower()))


def _error_sample(output: str) -> str:
    """The useful part of a failed tool output, without the Chunk ID / Wall time wrapper."""
    body = []
    for line in str(output or "").splitlines():
        s = " ".join(line.split())
        if not s or s.startswith(("Chunk ID:", "Wall time:", "Process exited",
                                  "Original token count:", "Output:")):
            continue
        body.append(s)
    if not body:
        return ""
    marked = [s for s in body
              if re.search(r"error|fail|exception|traceback|not found|"
                           r"not recognized|cannot|undefined", s, re.I)]
    if marked:
        return marked[-1][:170]
    if len(body) == 1:
        return body[0][:170]
    return (body[0][:80] + " ... " + body[-1][:100])[:200]


_CHECK_CMD = re.compile(
    r"(?:^|[;&|]\s*|\n)\s*(?:&\s*)?[\"']?(?:"
    r"(?:python[\d.]*|py|uv\s+run)\b(?!\s+-c\b)[^;|&\n]*?(?:check|smoke|test)[\w.-]*\.py\b"
    r"|node\b[^;|&\n]*?\.(?:test|check|smoke)\.[cm]?[jt]s\b"
    r"|(?:bun|npm|pnpm|yarn)\s+(?:run\s+)?test\b"
    r"|(?:vitest|jest|pytest)\b"
    r"|[^\s;|&]*?tsc(?:\.cmd|\.exe)?[\"']?\s[^;|&\n]*--noEmit\b"
    r"|playwright\b"
    r"|vercel(?:\.cmd)?[\"']?\s+(?:deploy|promote)\b"
    r")",
    re.I)

_REPORT_PROBLEM = re.compile(
    r"net::err_|err_internet|err_connection|err_name_not_resolved|err_aborted|"
    r"blocked by|smoke test failed|smoke failed|tests failed|failed=[1-9]\b|"
    r"not verified|unverified|timed out|could not connect|unable to reach", re.I)


def _is_check_cmd(args: str) -> bool:
    """True when an exec_command argument looks like running a check/test/deploy."""
    try:
        obj = json.loads(args) if isinstance(args, str) else (args or {})
        cmd = str(obj.get("cmd") or "") if isinstance(obj, dict) else ""
    except (ValueError, TypeError, AttributeError):
        cmd = str(args or "")
    return bool(cmd and _CHECK_CMD.search(cmd))


def _task_wants_shots(task: str) -> bool:
    try:
        with open(task, "r", encoding="utf-8", errors="replace") as fh:
            low = fh.read().lower()
    except OSError:
        return False
    return bool(re.search(r"screenshot|\bshots?\b|\.png\b", low))


def _report_verdict(message: str) -> str:
    """'pass', 'fail' or '' from the first verdict line of the Worker's report."""
    for line in str(message or "").splitlines()[:10]:
        clean = re.sub(r"[*_`#>]+", "", line).strip()
        if not clean:
            continue
        up = clean.upper()
        if "NOT YET" in up or up.startswith("PASS/FAIL"):
            return "fail"
        if up.startswith("PASS"):
            return "pass"
        if up.startswith("FAIL") or up.startswith("BLOCKED"):
            return "fail"
    return ""


def _pass_claim_contradictions(report: str, task: str, trace: str, shots: list,
                               loop_guard: dict | None = None) -> list:
    """Reasons a Worker's PASS report contradicts its own trace or the task's evidence.

    task-72255 reported 'PASS - Frozen Rush deployed to production' while its own
    browser smoke test had exited 1 three times (net::ERR_INTERNET_DISCONNECTED) and
    the task's required screenshots were never written (job 095356, 2026-12-18).
    """
    if _report_verdict(report) != "pass":
        return []
    reasons = []
    tr = str(trace or "")
    if "last check/test command FAILED" in tr:
        reasons.append("its last check/test command failed and no later check passed")
    if "VERDICT: THRASHED" in tr.upper():
        reasons.append("the trace verdict is THRASHED")
    if isinstance(loop_guard, dict) and int(loop_guard.get("total") or 0):
        reasons.append("the loop guard had to steer %d time(s)" % int(loop_guard.get("total") or 0))
    if _task_wants_shots(task) and not shots:
        reasons.append("the task asked for screenshots and none was saved")
    hit = _REPORT_PROBLEM.search(str(report or ""))
    if hit:
        reasons.append("the report itself says %r" % hit.group(0))
    return reasons


def trace_text(rollout: str | None, resume: bool, savings: dict | None = None,
               since: float = 0, offset: int = 0, identity: tuple | None = None,
               loop_guard: dict | None = None) -> str:
    if not rollout:
        return "--- builder trace: no rollout file found ---"
    calls = []
    pending = {}
    errors = unsupported = no_match = check_errors = 0
    samples = []
    check_samples = []
    last_check_failed = False
    final = ""
    try:
        current_identity = rollout_identity(rollout)
        same_file = bool(identity and current_identity[:3] == identity[:3])
        unchanged = bool(same_file and current_identity[3:] == identity[3:])
        use_offset = bool(savings and savings.get("freshTrace") and resume
                          and identity and same_file)
        current_size = current_identity[3]
        if use_offset and offset > current_size:
            use_offset = False
        with open(rollout, "r", encoding="utf-8", errors="replace") as fh:
            if use_offset and offset > 0:
                if current_identity[3] < offset or not unchanged:
                    use_offset = False
                else:
                    try:
                        fh.seek(offset)
                        if fh.tell() != offset:
                            use_offset = False
                    except OSError:
                        return "--- builder trace: could not seek to the current step ---"
            for raw in fh:
                line = raw.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except ValueError:
                    continue
                if use_offset and since > 0:
                    if rollout_timestamp(rec) < since:
                        continue
                if rec.get("type") != "response_item":
                    continue
                payload = rec.get("payload") or {}
                kind = payload.get("type")
                if kind == "function_call":
                    cname = payload.get("name") or "?"
                    cargs = str(payload.get("arguments") or "")
                    calls.append((cname, cargs))
                    cid = payload.get("call_id")
                    if cid:
                        pending[cid] = (cname, cargs)
                elif kind == "function_call_output":
                    output = str(payload.get("output") or "")
                    cid = payload.get("call_id")
                    cname, cargs = pending.pop(cid, ("?", "")) if cid else ("?", "")
                    out = " ".join(output.split())[:220]
                    body = [l for l in output.splitlines()
                            if l.strip() and not l.strip().startswith(
                                ("Chunk ID", "Wall time", "Process exited",
                                 "Original token", "Output:"))]
                    code = _exit_code(output)
                    is_check = cname == "exec_command" and _is_check_cmd(cargs)
                    if "unsupported call" in out:
                        unsupported += 1
                    elif code not in (None, 0) or (code is None and body and STATUS.search(out)):
                        if _search_no_match(cname, cargs, code):
                            no_match += 1
                        else:
                            errors += 1
                            sample = _error_sample(output)
                            if is_check:
                                check_errors += 1
                                last_check_failed = True
                                if sample:
                                    if sample in check_samples:
                                        check_samples.remove(sample)
                                    check_samples.append(sample)
                                    del check_samples[:-2]
                            elif sample and sample not in samples and len(samples) < 3:
                                samples.append(sample)
                    elif is_check and code == 0:
                        last_check_failed = False
                elif kind == "message" and payload.get("role") == "assistant":
                    text = "".join((part.get("text") or "")
                                   for part in (payload.get("content") or [])
                                   if isinstance(part, dict))
                    if text:
                        final = text
    except OSError as exc:
        return "--- builder trace: could not read the rollout: %s ---" % exc
    sid = rollout_session_id(rollout)
    age = (time.time() - os.path.getmtime(rollout)) / 60.0 if os.path.exists(rollout) else 0
    counts = Counter(name for name, _a in calls)
    repeats = Counter(a for _n, a in calls)
    loop_fired = int(loop_guard.get("total") or 0) if isinstance(loop_guard, dict) else 0
    lines = ["--- builder trace: %s (%.0f min ago) ---" % (os.path.basename(rollout), age),
             "session %s | %s" % (sid or "?", ("resumed" if resume else "new session")),
             "tool calls %d | failed calls %d | failed checks %d | no-match searches %d | "
             "unsupported calls %d | final message %d chars"
             % (len(calls), errors, check_errors, no_match, unsupported, len(final)),
             "tools: " + (", ".join("%s %d" % (k, v) for k, v in counts.most_common(6)) or "none")]
    for args, count in repeats.most_common(2):
        if count > 1:
            lines.append("repeated %dx: %s" % (count, " ".join(args.split())[:120]))
    if loop_fired:
        state = "steered" if loop_guard.get("injected") else "console inject failed"
        if loop_guard.get("stopped"):
            state += ", Worker stopped"
        lines.append("loop guard: fired %d time(s); last %s x%s on %s (%s)" % (
            loop_fired, loop_guard.get("kind") or "?", loop_guard.get("count") or "?",
            loop_guard.get("tool") or "?", state))
    if check_errors:
        lines.append("check status: %s" % (
            "the last check/test command FAILED and no later check passed"
            if last_check_failed else "an earlier check/test failed but a later one passed"))
    for sample in (check_samples + samples)[:3]:
        lines.append("error: " + sample)
    if unsupported or errors >= 3 or loop_fired:
        lines.append("verdict: THRASHED - do not accept a PASS from this run without fresh evidence")
    elif errors:
        lines.append("verdict: %d failed call(s) - check what they were" % errors)
    else:
        lines.append("verdict: clean tool run")
    return "\n".join(lines)


def run_shots(workdir: str, since: float):
    found = []
    # The whole .orchestrator tree: a shot may sit in this job's folder or, when the
    # director wrote it by its own path, in the flat one.
    for dirpath, _dirs, files in os.walk(orch_root(workdir)):
        for name in files:
            if not name.lower().endswith(IMAGE_EXTS):
                continue
            path = os.path.join(dirpath, name)
            try:
                stamp = os.path.getmtime(path)
            except OSError:
                continue
            if stamp >= since - 5:
                found.append((stamp, path))
    found.sort()
    return found


def shots_text(workdir: str, task: str, since: float, savings: dict | None = None) -> str:
    visual = False
    try:
        with open(task, "r", encoding="utf-8", errors="replace") as fh:
            low = fh.read().lower()
        visual = any(w in low for w in ("screenshot", "shots", "shot ", "visual", "canvas",
                                        "render", "vision", "page"))
    except OSError:
        pass
    found = run_shots(workdir, since)
    if savings and savings.get("selectiveShots"):
        _paths = [p for _t, p in found]
        _deduped = dedup_shots_for_director(_paths, required_visual=visual)
        found = [(t, p) for t, p in found if p in set(_deduped)]
    if found:
        lines = ["--- new shots (open each with view_image before you accept) ---"]
        for stamp, path in found[-8:]:
            size = png_size(path) if path.lower().endswith(".png") else None
            dims = "%dx%d" % size if size else "?"
            lines.append("%s  %s  %.0f min ago" % (path, dims, (time.time() - stamp) / 60.0))
        return "\n".join(lines)
    if visual:
        return ("--- new shots: NONE ---\n"
                "WARNING: this task mentions a visual check but the run wrote no new screenshot "
                "under .orchestrator/. Do not accept a PASS on the picture.")
    return ""


# ------------------------------------------------------- headless fallback
def headless(task: str, workdir: str) -> int:
    """No visible tab: run the builder hidden, still stream into builder.log."""
    report = os.path.join(orch_dir(workdir), "builder-report.md")
    log = os.path.join(orch_dir(workdir), "builder.log")
    fresh_reason = os.environ.get("ORCH_FRESH") or ""
    resume = "" if fresh_reason else session_to_resume(workdir)
    since = time.time()
    profile, model = builder_target()
    clear_report(report)
    with open(task, "rb") as fh:
        prompt = fh.read()
    if resume:
        argv = ["cmd", "/c", codex_cmd(), "-p", profile, "exec", "resume", resume,
                "-m", model, "--skip-git-repo-check", "-o", report, "-"]
    else:
        argv = ["cmd", "/c", codex_cmd(), "-p", profile, "-m", model, "exec",
                "--skip-git-repo-check", "-C", workdir, "-o", report, "-"]
    proc = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, cwd=workdir, env=env_for_builder(),
                            creationflags=CREATE_NO_WINDOW)
    try:
        proc.stdin.write(prompt)
        proc.stdin.close()
    except OSError:
        pass
    if resume:
        try:
            with open(log, "a", encoding="utf-8") as fh:
                fh.write("\n\n--- next step in this session ---\n")
        except OSError:
            pass
    with open(log, "ab" if resume else "wb") as lf:
        for raw in iter(proc.stdout.readline, b""):
            lf.write(raw)
            lf.flush()
    rc = proc.wait()
    message = read_text(report, 64 * 1024)
    root = os.path.join(codex_home(), "sessions")
    rollout = find_rollout(root, since, workdir, resume)
    if not message and rollout:
        for line in open(rollout, encoding="utf-8", errors="replace"):
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            payload = rec.get("payload") or {}
            if isinstance(payload, dict) and payload.get("type") == "task_complete":
                message = str(payload.get("last_agent_message") or "")
                err = payload.get("error")
                emsg = str(err.get("message") or "") if isinstance(err, dict) else ""
                if not message and emsg:
                    message = ("BUILDER STEP FAILED before it could report:\n" + emsg[:800])
                    if image_rejection(emsg):
                        read = describe_shots_text(workdir, since)
                        if read:
                            message += "\n\n" + read
    finish_watch(workdir, task, resume, rollout, message, rc, since)
    return rc


# ------------------------------------------------------------- dispatcher
def run_request(workdir: str, req: dict) -> None:
    task = str(req.get("task") or "")
    resume = str(req.get("resume") or "")
    since = float(req.get("since") or time.time())
    job = str(req.get("job") or "")
    if job:
        set_title("qwen-hyper \u00b7 " + job)
    write_json(tab_active(workdir), {"pid": os.getpid(), "task": task, "job": job,
                                     "started": time.time()})
    try:
        prompt = read_text(task, 400 * 1024)
        if not prompt:
            write_json(result_path(workdir), {"rc": 2, "report": "empty task file",
                                              "trace": "", "shots": [], "finished": time.time()})
            write_done(workdir, 2)
            return
        watch = [sys.executable, os.path.abspath(__file__), "--watch", workdir, task,
                 resume, str(since)]
        try:
            subprocess.Popen(watch, cwd=workdir, env=env_for_builder(),
                             creationflags=CREATE_NO_WINDOW)
        except OSError as exc:
            print("[builder] could not start the watcher: %s" % exc)
        print("[builder] %s session%s"
              % ("resuming" if resume else "starting a new", (" " + resume) if resume else ""),
              flush=True)
        proc = subprocess.Popen(tui_argv(workdir, resume, prompt), cwd=workdir,
                                env=env_for_builder())
        deadline = time.time() + RUN_CAP
        step_start = time.time()
        stall_file = stall_path(workdir)
        try:
            os.remove(stall_file)          # a marker from an earlier step is not this one
        except OSError:
            pass
        log_file = os.path.join(orch_dir(workdir), "builder.log")
        try:
            rollout = find_rollout(codex_home(), since, workdir, resume)
        except Exception:
            rollout = None
        last_size, last_mtime = -1, 0.0
        last_change = step_start
        last_check = 0.0
        stalled = False
        while time.time() < deadline:
            if os.path.exists(done_path(workdir)):
                time.sleep(1.2)          # let the final frame land before closing
                break
            if proc.poll() is not None:
                break
            now = time.time()
            if now - last_check >= STALL_EVERY:
                last_check = now
                try:
                    size = os.path.getsize(log_file)
                except OSError:
                    size = 0
                mt = last_mtime
                if rollout:
                    try:
                        mt = os.path.getmtime(rollout)
                    except OSError:
                        pass
                if size != last_size or mt != last_mtime:
                    last_size, last_mtime = size, mt
                    last_change = now
                    if stalled:            # output came back: the marker has done its job
                        stalled = False
                        try:
                            os.remove(stall_file)
                        except OSError:
                            pass
                        print("[builder] stall marker cleared: output resumed", flush=True)
                elif self_heal_on() and not stalled and now - last_change >= STALL_SECS:
                    # Process-level recovery only: say it, write a marker the harness can read, log a
                    # receipt. Never kill the TUI: an earlier guard killed healthy runs (2026-12-14).
                    stalled = True
                    write_json(stall_file, {
                        "at": round(now, 3),
                        "elapsed": round(now - step_start, 1),
                        "lastBytes": int(size),
                        "lastChange": round(last_change, 3),
                        "job": job,
                    })
                    mins = max(1, int((now - last_change) // 60))
                    print("[builder] stalled: no output for %dm still running, not killed" % mins,
                          flush=True)
                    heal_receipt(workdir, job, "stall",
                                 "no builder.log or rollout growth for %.0fs" % STALL_SECS,
                                 "marker written; TUI left running")
            time.sleep(POLL)
        if proc.poll() is None:
            proc.terminate()
        if not os.path.exists(done_path(workdir)):
            write_done(workdir, 1)
    finally:
        try:
            os.remove(stall_path(workdir))
        except OSError:
            pass
        try:
            os.remove(tab_active(workdir))
        except OSError:
            pass


def dispatcher(workdir: str, job: str = "") -> int:
    """One tab, one queue: pop one step, run it to completion, then the next. Never two
    Codex TUIs in the workdir at once. `job` is kept in the signature for old callers; the
    tab itself is no longer pinned to a job."""
    workdir = os.path.abspath(workdir)
    os.makedirs(orch_dir(workdir), exist_ok=True)
    write_json(tab_ready(workdir), {"pid": os.getpid(), "workdir": workdir,
                                    "script": os.path.abspath(__file__),
                                    "started": time.time()})
    try:
        while True:
            queue = read_queue(queue_path(workdir))
            if isinstance(queue, list) and queue and not os.path.exists(tab_active(workdir)):
                req = queue.pop(0)
                write_json(queue_path(workdir), queue)
                item_job = str(req.get("job") or "")
                # The tab serves the whole folder, but this STEP's log, report and shots
                # belong to its own job folder: pin it for the length of the run only.
                if item_job:
                    os.environ["ORCH_JOB"] = item_job
                heal_receipt(workdir, item_job, "pop",
                             "%d item(s) left after this" % len(queue), "running")
                run_request(workdir, req)
                heal_receipt(workdir, item_job, "finish", "step ended",
                             "queue empty" if not queue else "next step follows")
            time.sleep(0.5)
    finally:
        try:
            os.remove(tab_ready(workdir))
        except OSError:
            pass


# ------------------------------------------------------------------ launcher
def launcher(task: str, workdir: str) -> int:
    workdir = os.path.abspath(workdir)
    task = task if os.path.isabs(task) else os.path.join(workdir, task)
    if not os.path.isfile(task):
        print("builder-run: no such task file: %s" % task)
        return 2
    # Pin this step to its job now: the harness may point current-job.txt at the next
    # job the moment this one is running, and this step's files must not follow it.
    job = current_job(workdir)
    if job:
        os.environ["ORCH_JOB"] = job
    os.makedirs(orch_dir(workdir), exist_ok=True)
    enabled = True
    try:
        with open(os.path.join(orch_root(workdir), "builder-terminal.json"), "r",
                  encoding="utf-8") as fh:
            enabled = bool(json.load(fh).get("enabled", True))
    except (OSError, ValueError, AttributeError):
        pass
    resume, fresh_reason = choose_resume(workdir)
    if fresh_reason:
        print("[builder] fresh Worker session: %s" % fresh_reason, flush=True)
    job = job or time.strftime("%H%M%S")
    since = time.time()
    try:
        os.remove(done_path(workdir))
    except OSError:
        pass
    try:
        os.remove(result_path(workdir))
    except OSError:
        pass
    clear_report(os.path.join(orch_dir(workdir), "builder-report.md"))

    if enabled and os.name == "nt" and ensure_tab(workdir):
        queue = read_queue(queue_path(workdir))
        if not isinstance(queue, list):
            queue = []
        queue.append({"seq": time.time_ns(), "task": task, "resume": resume,
                      "fresh": fresh_reason, "since": since, "job": job,
                      "added": time.time()})
        write_json(queue_path(workdir), queue)
        # The flat "last step" pointer the harness's retry button reads. One step at a
        # time, so the newest task is the one to repeat if a run stalls.
        write_json(os.path.join(orch_root(workdir), "builder-last-task.json"),
                   {"task": task, "resume": resume, "job": job, "at": time.time()})
        print("[builder queued] qwen-hyper \u00b7 %s is #%d in the builder tab's queue; "
              "the harness will send the report, trace and shots when it finishes. "
              "Do not run another builder step now." % (job, len(queue)), flush=True)
        return 0

    # No tab: run hidden, detached, and let the harness deliver the result.
    args = [sys.executable, os.path.abspath(__file__), "--headless", workdir, task]
    head_env = env_for_builder()
    if fresh_reason:
        head_env["ORCH_FRESH"] = fresh_reason
    try:
        subprocess.Popen(args, cwd=workdir, env=head_env,
                         creationflags=CREATE_NO_WINDOW,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError as exc:
        print("[builder] could not start the headless builder: %s" % exc)
        return 1
    print("[builder started] qwen-hyper \u00b7 %s is running headless; the harness will send "
          "the report when it finishes." % job, flush=True)
    return 0


def inject_console_text(pid: int, text: str) -> int:
    """Type TEXT + Enter into another console's input buffer (the visible builder TUI).
    The Codex TUI reads console key events, so this arrives exactly as if Leon typed it:
    while it is working, Enter sends the words as a steer for the active turn. Returns the
    number of input records written (0 on failure). Never touches any other window."""
    if os.name != "nt" or not text:
        return 0
    import ctypes
    from ctypes import wintypes
    k = ctypes.windll.kernel32
    k.FreeConsole()
    if not k.AttachConsole(int(pid)):
        return 0
    try:
        k.CreateFileW.restype = wintypes.HANDLE
        h = k.CreateFileW("CONIN$", 0x80000000 | 0x40000000, 3, None, 3, 0, None)
        if not h or h == wintypes.HANDLE(-1).value:
            return 0
        class KEY_EVENT_RECORD(ctypes.Structure):
            _fields_ = [("bKeyDown", wintypes.BOOL), ("wRepeatCount", wintypes.WORD),
                        ("wVirtualKeyCode", wintypes.WORD), ("wVirtualScanCode", wintypes.WORD),
                        ("UnicodeChar", wintypes.WCHAR), ("dwControlKeyState", wintypes.DWORD)]
        class EVENT_UNION(ctypes.Union):
            _fields_ = [("KeyEvent", KEY_EVENT_RECORD)]
        class INPUT_RECORD(ctypes.Structure):
            _fields_ = [("EventType", wintypes.WORD), ("Event", EVENT_UNION)]

        def rec(ch: str, down: bool, vk: int = 0):
            r = INPUT_RECORD()
            r.EventType = 1
            r.Event.KeyEvent.bKeyDown = down
            r.Event.KeyEvent.wRepeatCount = 1
            r.Event.KeyEvent.wVirtualKeyCode = vk
            r.Event.KeyEvent.wVirtualScanCode = 0
            r.Event.KeyEvent.UnicodeChar = ch
            r.Event.KeyEvent.dwControlKeyState = 0
            return r

        recs = []
        for ch in text:
            recs.append(rec(ch, True))
            recs.append(rec(ch, False))
        recs.append(rec("\r", True, 0x0D))
        recs.append(rec("\r", False, 0x0D))
        arr = (INPUT_RECORD * len(recs))(*recs)
        written = wintypes.DWORD(0)
        ok = k.WriteConsoleInputW(wintypes.HANDLE(h), arr, len(recs), ctypes.byref(written))
        k.CloseHandle(wintypes.HANDLE(h))
        return int(written.value) if ok else 0
    finally:
        k.FreeConsole()


def main() -> int:
    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument("--tab", default=None)
    ap.add_argument("--job", default=None)
    ap.add_argument("--watch", action="store_true")
    ap.add_argument("--headless", action="store_true")
    ap.add_argument("--steer", nargs=2, default=None, metavar=("PID", "FILE"))
    ap.add_argument("rest", nargs="*")
    args, _unknown = ap.parse_known_args()
    rest = args.rest
    if args.steer:
        try:
            pid = int(args.steer[0])
        except (TypeError, ValueError):
            return 2
        raw = read_text(args.steer[1], 16000)
        text = " ".join(raw.split())
        text = "".join(ch for ch in text if 32 <= ord(ch) <= 0xD7FF or 0xE000 <= ord(ch) <= 0xFFFF)
        if not text:
            return 2
        written = inject_console_text(pid, text)
        print(json.dumps({"ok": written > 0, "chars": written}))
        return 0 if written > 0 else 1
    if args.tab:
        return dispatcher(args.tab, args.job or "")
    if args.watch:
        # --watch WORKDIR TASK RESUME SINCE
        if len(rest) < 4:
            return 2
        return watch_loop(rest[0], rest[1], rest[2], float(rest[3]))
    if args.headless:
        if len(rest) < 2:
            return 2
        return headless(rest[1], rest[0])
    if not rest:
        print("builder_run: TASK [WORKDIR]")
        return 2
    task = rest[0]
    workdir = rest[1] if len(rest) > 1 else os.getcwd()
    return launcher(task, workdir)


if __name__ == "__main__":
    sys.exit(main())
