#!/usr/bin/env python3
"""Orca Harness - a two-column web harness for the Codex director + local builder.

Left column : GPT-6.3-Astra orchestrator (codex -p hyper-gpt exec --json)
Right column: the qwen4 builder's live transcript (.orchestrator/builder.log)
Side pane   : an auto-opening preview that reloads whenever the previewed file
              (or a URL the agent asks for) changes.

No dependencies beyond the Python standard library. The server binds 127.0.0.1.
"""
from __future__ import annotations

import argparse
import atexit
import base64
import codecs
import concurrent.futures
import glob
import json
import mimetypes
import os
import queue
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import tomllib
import zipfile
import urllib.error
import urllib.request
import uuid
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlparse, parse_qs, quote
from savings import (
    load_savings, merge_savings, validate_savings_request, save_savings,
    director_savings_instructions, compact_report_text, dedup_shots_for_director,
    build_repo_map, savings_defaults, savings_high, SAVINGS_KEYS,
)
from workflows import (
    list_workflows, get_workflow, public_workflow, active_workflow,
    director_workflow_instructions, WORKFLOW_STATE_KEY,
)

ROOT = os.path.dirname(os.path.abspath(__file__))
STATIC = os.path.join(ROOT, "static")
RUNS = os.path.join(ROOT, "runs")
ATTACH = os.path.join(ROOT, "attachments")
STATE_FILE = os.path.join(ROOT, "state.json")

# Version + in-app update check (Settings > Updates). Bump APP_VERSION and tag the same
# version on GitHub when cutting a release; the page compares the two.
APP_VERSION = "0.2.5"
GITHUB_RELEASE_REPO = "leonfresh/orca-harness"
UPDATE_API_URL = "https://api.github.com/repos/%s/releases/latest" % GITHUB_RELEASE_REPO
UPDATE_CACHE_SECS = 600
_update_cache = {"at": 0.0, "data": None}
HTTP_SERVER = None
_RESTART_REQUESTED = False


def parse_version(text: str) -> tuple:
    """Numeric version parts: 'v0.2.4' -> (0, 2, 4)."""
    parts = re.findall(r"\d+", str(text or ""))
    return tuple(int(p) for p in parts[:4]) if parts else ()


def is_portable_build(root: str | None = None) -> bool:
    """The extracted Windows package (has its own python.exe and launcher) can replace
    its own app files and restart. A git checkout only links to the release page."""
    root = root or ROOT
    return (os.path.isfile(os.path.join(root, "Orca Harness.cmd"))
            and os.path.isfile(os.path.join(root, "python.exe")))


def _pick_release_asset(assets) -> dict:
    for asset in assets or []:
        if not isinstance(asset, dict):
            continue
        name = str(asset.get("name") or "")
        url = str(asset.get("browser_download_url") or "")
        low = name.lower()
        if low.endswith(".zip") and ("orca" in low or "win64" in low or "windows" in low):
            if url.startswith("https://github.com/%s/releases/download/" % GITHUB_RELEASE_REPO):
                return {"name": name, "url": url, "size": int(asset.get("size") or 0)}
    return {}


def fetch_latest_release(timeout: float = 5.0) -> dict:
    req = urllib.request.Request(
        UPDATE_API_URL,
        headers={"User-Agent": "orca-harness/" + APP_VERSION,
                 "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read(2_000_000).decode("utf-8", "replace"))
    if not isinstance(data, dict):
        raise ValueError("unexpected release response")
    tag = str(data.get("tag_name") or "").strip()
    return {
        "tag": tag,
        "url": str(data.get("html_url") or ""),
        "published_at": data.get("published_at") or "",
        "assets": data.get("assets") or [],
    }


def check_for_update(force: bool = False, fetcher=None, current: str | None = None) -> dict:
    """Latest GitHub release vs this build. Cached for 10 minutes unless forced."""
    current = current or APP_VERSION
    now = time.time()
    cached = _update_cache.get("data")
    if (not force and cached and now - float(_update_cache.get("at") or 0) < UPDATE_CACHE_SECS):
        result = dict(cached)
    else:
        try:
            rel = (fetcher or fetch_latest_release)()
            latest = str(rel.get("tag") or "")
            result = {
                "current": current,
                "latest": latest,
                "update_available": False,
                "url": str(rel.get("url") or ""),
                "published_at": str(rel.get("published_at") or ""),
                "asset": _pick_release_asset(rel.get("assets")),
                "portable": is_portable_build(),
                "error": "",
            }
        except Exception as exc:
            result = {"current": current, "latest": "", "update_available": False,
                      "url": "https://github.com/%s/releases/latest" % GITHUB_RELEASE_REPO,
                      "published_at": "", "asset": {}, "portable": is_portable_build(),
                      "error": str(exc)[:200]}
        _update_cache["at"] = now
        _update_cache["data"] = result
    result = dict(result)
    latest = str(result.get("latest") or "")
    result["current"] = current
    result["update_available"] = bool(parse_version(latest)
                                      and parse_version(latest) > parse_version(current))
    return result


def _update_skip(rel: str) -> bool:
    """Files in the release zip that an update must not copy over the running install:
    the embedded Python runtime (locked while python.exe runs) and the desktop.ini."""
    norm = rel.replace("\\", "/").strip("/")
    if not norm or norm.startswith("/") or ".." in norm.split("/"):
        return True
    name = norm.rsplit("/", 1)[-1].lower()
    if name == "desktop.ini":
        return True
    if "/" in norm:
        return not (norm.startswith("static/") or norm.startswith("docs/"))
    if norm.lower().endswith((".dll", ".pyd", ".cat", ".zip", "._pth")):
        return True
    if name.startswith(("python", "libcrypto", "libssl", "libffi")):
        return True
    return False


def download_update_zip(asset: dict, dest: str, timeout: float = 60.0) -> str:
    url = str(asset.get("url") or "")
    if not url.startswith("https://github.com/%s/releases/download/" % GITHUB_RELEASE_REPO):
        raise ValueError("update asset url is not from this repository's releases")
    req = urllib.request.Request(url, headers={"User-Agent": "orca-harness/" + APP_VERSION})
    with urllib.request.urlopen(req, timeout=timeout) as resp, open(dest, "wb") as fh:
        total = 0
        while True:
            chunk = resp.read(256 * 1024)
            if not chunk:
                break
            total += len(chunk)
            if total > 200 * 1024 * 1024:
                raise ValueError("update download is too large")
            fh.write(chunk)
    return dest


def install_update_zip(zip_path: str, root: str | None = None) -> dict:
    """Copy the release's app files over the portable install, keeping the runtime."""
    root = os.path.abspath(root or ROOT)
    copied = skipped = 0
    with tempfile.TemporaryDirectory(prefix="orca-update-") as tmp:
        with zipfile.ZipFile(zip_path) as zf:
            names = set(zf.namelist())
            if "server.py" not in names or "builder_run.py" not in names:
                raise ValueError("not an Orca Harness release package")
            for info in zf.infolist():
                rel = info.filename.replace("\\", "/")
                if info.is_dir() or _update_skip(rel):
                    continue
                dest = os.path.abspath(os.path.join(tmp, rel))
                try:
                    if os.path.commonpath([os.path.abspath(tmp), dest]) != os.path.abspath(tmp):
                        continue
                except ValueError:
                    continue
                zf.extract(info, tmp)
                target = os.path.join(root, rel.replace("/", os.sep))
                parent = os.path.dirname(target)
                if parent:
                    os.makedirs(parent, exist_ok=True)
                src = os.path.join(tmp, rel.replace("/", os.sep))
                try:
                    shutil.copy2(src, target)
                    copied += 1
                except OSError:
                    skipped += 1
    if copied == 0:
        raise RuntimeError("the update package contained no app files")
    return {"copied": copied, "skipped": skipped}


def perform_update(root: str | None = None, fetcher=None) -> dict:
    """Check, download the latest release zip, install it, and ask for a restart."""
    root = os.path.abspath(root or ROOT)
    info = check_for_update(force=True, fetcher=fetcher)
    if info.get("error"):
        return {"ok": False, "error": "update check failed: " + info["error"], "update": info}
    if not info.get("update_available"):
        return {"ok": False, "error": "already on the latest version", "update": info}
    if not is_portable_build(root):
        return {"ok": False, "portable": False, "url": info.get("url") or "",
                "error": ("Automatic update is available in the portable Windows build; "
                          "download this release from GitHub."), "update": info}
    asset = info.get("asset") or {}
    if not asset.get("url"):
        return {"ok": False, "error": "the latest release has no Windows zip asset", "update": info}
    with tempfile.TemporaryDirectory(prefix="orca-dl-") as tmp:
        zpath = os.path.join(tmp, "update.zip")
        download_update_zip(asset, zpath)
        res = install_update_zip(zpath, root)
    return {"ok": True, "restarting": True, "installed": info.get("latest"),
            "current": info.get("current"), "copied": res["copied"],
            "skipped": res["skipped"], "url": info.get("url") or ""}


def spawn_restarted_server(argv: list[str] | None = None) -> None:
    """Start this server again with the same arguments after an in-app update."""
    cmd = [sys.executable, os.path.join(ROOT, "server.py")] + list(argv if argv is not None else sys.argv[1:])
    flags = 0x08000000 if os.name == "nt" else 0
    subprocess.Popen(cmd, cwd=ROOT, env=os.environ.copy(), creationflags=flags,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, close_fds=True)

DEFAULT_WORKSPACE = os.path.join(os.path.expanduser("~"), "NextJs")
DEFAULT_PORT = 4340
DEFAULT_PROFILE = "hyper-gpt"
DEFAULT_MODEL = "gpt-6.3-astra"
DEFAULT_CONTEXT_WINDOW = 272000  # Astra's real window; used only when the profile omits it
DEFAULT_METRICS_URL = "http://127.0.0.1:8097/metrics"
# Settings > Local builder model: a detector, not a fixed list. It probes the ports local
# model servers ship on, adds any port a model-server process is listening on, and can
# sweep the tailnet and the LAN. Each server that answers /v1/models is listed with the
# model ids it serves, and the one picked is saved and used by builder_run.py.
KNOWN_MODEL_PORTS = (11434, 1234, 8000, 8080, 8096, 8097, 8098, 5001, 5000)
NETWORK_MODEL_PORTS = (11434, 1234, 8000, 8080, 8097, 8098)
MODEL_PROCESS_HINT = re.compile(
    r"ollama|lm ?studio|llama|vllm|kobold|text-generation|oobabooga|tabby|"
    r"localai|gpt4all|jan(\.exe)?|koboldcpp|sglang|exllama", re.I)
KIND_BY_PORT = {11434: "ollama", 1234: "lmstudio", 8096: "llamacpp",
                8097: "vllm", 8098: "vllm", 8000: "vllm", 8080: "llamacpp"}
# What a model can do. A vision model is useless as a builder, and a builder is blind
# to screenshots, so the detector labels them and the settings offer each in its place.
VISION_MODEL_HINT = re.compile(
    r"(^|[-_/.])(vl|vision|llava|moondream|minicpm-v|pixtral|internvl|idefics|"
    r"smolvlm|qwen\d*-?vl|gemma3|llama\d*-?vision)([-_/.]|$)", re.I)
EMBED_MODEL_HINT = re.compile(r"embed|bge[-_]|e5[-_]|gte[-_]|nomic[-_]|text-embedding", re.I)


def model_role(model_id: str) -> str:
    name = str(model_id or "")
    if EMBED_MODEL_HINT.search(name):
        return "embedding"
    if VISION_MODEL_HINT.search(name):
        return "vision"
    return "chat"
# Kept for callers that passed the old fixed list.
DEFAULT_LOCAL_BASES = ("http://127.0.0.1:8097", "http://127.0.0.1:8098",
                       "http://127.0.0.1:8096")
MODELS_CACHE = "models_cache.json"
MAX_UPLOAD = 16 * 1024 * 1024
IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg", ".avif")
AUDIO_EXTS = (".mp3", ".wav", ".m4a", ".aac", ".ogg", ".oga", ".opus", ".flac")

# The harness's own builder launcher: it opens the visible Windows Terminal tab and runs
# the builder inside it, so the director calls this instead of qwen-exec.cmd.
BUILDER_RUNNER = os.path.join(ROOT, "builder-run.cmd")
QWEN_EXEC_RE = re.compile(r"[A-Za-z]:\\[^\s\"']*qwen-exec\.cmd", re.I)

DEFAULT_DIRECTOR_INSTRUCTIONS = """# Orchestrator mode

You are the orchestrator for this workspace. You do not implement features or edit source
files yourself. Plan the work, delegate implementation to the local builder, review the
result, verify it, and iterate until the acceptance checks pass.

## Delegating to the builder

Run the builder from the workspace root with:

    C:\\orca\\qwen-exec.cmd .orchestrator\\task-N.md

Before each builder run, write `.orchestrator/task-N.md` (a new N each time). Keep it under
about 120 lines and make it stand alone, because the builder does not share your thread.
Include: the goal in one sentence; the exact files to read and change, with paths and
function or line ranges; the specific change to make; and the command or check that proves
it worked.

The builder is a local model: keep each step small and exact. It reports back briefly;
details belong in `.orchestrator/log.md`. Never put secrets, keys or credentials in a task
file or in your replies.

## Rules

1. Never create or edit source files, tests, assets or config yourself. The only files you
   write are task briefs and a log under `.orchestrator/`.
2. Review the builder's report and any screenshots before accepting a step. If a check
   fails, write the smallest next task file that fixes it and run the builder again.
3. When the work is done, report the result to the user: what changed, where, which checks
   passed, and anything that remains unverified.
"""

SKIP_DIRS = {
    ".git", ".hg", ".svn", ".orchestrator", "node_modules", "dist", "build",
    ".next", ".nuxt", ".venv", "venv", "env", "__pycache__", ".cache",
    ".parcel-cache", ".turbo", ".swarm-worktrees", "runs", "_archive",
}
MAX_SCAN_FILES = 20000
MAX_SCAN_SECONDS = 1.5
PREVIEW_POLL = 1.0
WORKER_POLL = 0.6
_BUILDER_STEP_PREFIX = "Builder step finished ("


def format_worker_context(result: dict) -> str:
    """The 'Worker context: 44k / 155k · step 7' line for a builder result turn."""
    ctx = result.get("context") if isinstance(result.get("context"), dict) else {}
    try:
        used = int(ctx.get("used") or 0)
        window = int(ctx.get("window") or 0)
    except (TypeError, ValueError):
        return ""
    if used <= 0:
        return ""
    if window > 0:
        head = "Worker context: %dk / %dk" % (round(used / 1000), round(window / 1000))
    else:
        head = "Worker context: %dk" % round(used / 1000)
    step = result.get("step")
    if step:
        head += " \u00b7 step %s" % step
    return head
TAIL_INITIAL = 24 * 1024
TAIL_CHUNK = 24 * 1024

# Sensitive files are never served through /ws/, even by accident. Dotfiles are
# rejected separately; this catches the usual secret names without a dot.
SECRET_NAMES = {
    "auth.json", "credentials", "credentials.json", "id_rsa", "id_ed25519",
    "secrets.json", "secrets.yaml", "secrets.yml",
}
SECRET_SUFFIXES = (".pem", ".key", ".p12", ".pfx", ".env", ".kdbx")


def now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S%z")


def read_text_file(path: str, limit: int = 4096) -> str:
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            return fh.read(limit).strip()
    except OSError:
        return ""


def log(message: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {message}", flush=True)


# --------------------------------------------------------------------------- hub
class Hub:
    """Fan-out of JSON events to every SSE client, with a short replay history."""

    def __init__(self, history: int = 400) -> None:
        self._lock = threading.Lock()
        self._subs: list[queue.Queue] = []
        self._history: list[dict] = []
        self._history_max = history
        self._seq = 0

    def publish(self, event: dict) -> dict:
        with self._lock:
            self._seq += 1
            event = dict(event)
            event["seq"] = self._seq
            self._history.append(event)
            if len(self._history) > self._history_max:
                self._history = self._history[-self._history_max:]
            subs = list(self._subs)
        for sub in subs:
            try:
                sub.put_nowait(event)
            except queue.Full:
                try:
                    sub.get_nowait()
                except queue.Empty:
                    pass
                try:
                    sub.put_nowait(event)
                except queue.Full:
                    pass
        return event

    def subscribe(self, since: int = 0) -> tuple[queue.Queue, list[dict]]:
        # Deep enough that a slow browser does not lose deltas during a burst; the
        # publisher keeps the newest event when it would overflow (the final message
        # of a turn is always recorded, so a lost delta costs a flash, not the text).
        q: queue.Queue = queue.Queue(maxsize=5000)
        with self._lock:
            self._subs.append(q)
            replay = [e for e in self._history if e["seq"] > since]
        return q, replay

    def unsubscribe(self, q: queue.Queue) -> None:
        with self._lock:
            if q in self._subs:
                self._subs.remove(q)


HUB = Hub()


# ------------------------------------------------------------------ transport
class CodexAppServer:
    """A long-lived `codex app-server` speaking newline-delimited JSON-RPC.

    Using the app server instead of `codex exec` keeps Codex's real turn model:
    turn/steer queues input into the active turn (delivered at the next tool
    boundary) and turn/interrupt is the "send now" path.
    """

    def __init__(self, codex_home: str, on_notification) -> None:
        self.codex_home = codex_home
        self.on_notification = on_notification
        self.lock = threading.RLock()
        self.proc: subprocess.Popen | None = None
        self.pending: dict[int, queue.Queue] = {}
        self.next_id = 0
        self.ready = False
        self.stderr_tail: list[str] = []

    # -- process -----------------------------------------------------------
    def ensure(self) -> None:
        with self.lock:
            if self.proc and self.proc.poll() is None and self.ready:
                return
            self._start()

    def _start(self) -> None:
        if self.proc and self.proc.poll() is None:
            try:
                subprocess.run(["taskkill", "/PID", str(self.proc.pid), "/T", "/F"],
                               capture_output=True, timeout=15)
            except (OSError, subprocess.SubprocessError):
                pass
        env = os.environ.copy()
        env["CODEX_HOME"] = self.codex_home
        env["PYTHONIOENCODING"] = "utf-8"
        flags = subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0
        log(f"app-server: starting (CODEX_HOME={self.codex_home})")
        self.proc = subprocess.Popen(
            "codex app-server",
            cwd=ROOT,
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            shell=True,
            creationflags=flags,
        )
        self.ready = False
        self.stderr_tail = []
        threading.Thread(target=self._read_loop, args=(self.proc,), daemon=True).start()
        threading.Thread(target=self._stderr_loop, args=(self.proc,), daemon=True).start()
        self.request("initialize", {
            "clientInfo": {"name": "orca-harness", "title": "Orca Harness", "version": "0.1.0"},
            "capabilities": None,
        }, timeout=30)
        self.ready = True

    def _read_loop(self, proc: subprocess.Popen) -> None:
        assert proc.stdout is not None
        try:
            for line in proc.stdout:
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except ValueError:
                    log(f"app-server: non-json output: {line[:200]}")
                    continue
                if "id" in obj and "method" in obj:
                    # server -> client request; we do not implement approvals
                    log(f"app-server request ignored: {obj.get('method')}")
                    self._write({"jsonrpc": "2.0", "id": obj["id"],
                                 "error": {"code": -32601,
                                           "message": "Orca Harness does not handle server requests"}})
                    continue
                if "id" in obj:
                    q = self.pending.pop(obj["id"], None)
                    if q:
                        q.put(obj)
                    continue
                method = obj.get("method")
                if method:
                    try:
                        self.on_notification(method, obj.get("params") or {})
                    except Exception as exc:
                        log(f"notification handler error ({method}): {exc}")
        finally:
            self.ready = False
            for q in list(self.pending.values()):
                q.put({"error": {"code": -32000, "message": "app-server exited"}})
            self.pending.clear()
            err = "".join(self.stderr_tail[-8:]).strip()
            log("app-server: exited" + (f" - {err[:400]}" if err else ""))

    def _stderr_loop(self, proc: subprocess.Popen) -> None:
        assert proc.stderr is not None
        for line in proc.stderr:
            line = line.rstrip()
            if line:
                self.stderr_tail = (self.stderr_tail + [line])[-20:]
                if any(k in line for k in ("error", "ERROR", "panic")):
                    log(f"app-server stderr: {line[:400]}")

    def _write(self, obj: dict) -> None:
        with self.lock:
            if not self.proc or not self.proc.stdin:
                raise RuntimeError("app-server is not running")
            self.proc.stdin.write(json.dumps(obj) + "\n")
            self.proc.stdin.flush()

    def request(self, method: str, params: dict, timeout: float = 120) -> dict:
        with self.lock:
            self.next_id += 1
            rid = self.next_id
            q: queue.Queue = queue.Queue(maxsize=1)
            self.pending[rid] = q
            self._write({"jsonrpc": "2.0", "id": rid, "method": method, "params": params})
        try:
            obj = q.get(timeout=timeout)
        except queue.Empty:
            with self.lock:
                self.pending.pop(rid, None)
            raise TimeoutError(f"app-server did not answer {method} in {timeout:.0f}s")
        if "error" in obj:
            err = obj["error"] or {}
            raise RuntimeError(f"{method}: {err.get('message') or err}")
        return obj.get("result") or {}

    def stop(self) -> None:
        with self.lock:
            proc = self.proc
            self.proc = None
            self.ready = False
        if proc and proc.poll() is None:
            try:
                subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                               capture_output=True, timeout=20)
            except (OSError, subprocess.SubprocessError):
                pass



# ------------------------------------------------------------------------- utils
def state_load() -> dict:
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if isinstance(data, dict):
            return data
    except (OSError, ValueError):
        pass
    return {}


def state_save(data: dict) -> None:
    tmp = STATE_FILE + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2)
        os.replace(tmp, STATE_FILE)
    except OSError as exc:
        log(f"state save failed: {exc}")


# ------------------------------------------------------- local model discovery
_LISTEN_CACHE: dict = {"at": 0.0, "ports": {}}
_LISTEN_LOCK = threading.Lock()


def _ps(cmd: str, timeout: float = 8.0) -> str:
    """Run one PowerShell snippet and return its stdout ('' when it fails or is not Windows)."""
    if os.name != "nt":
        return ""
    flags = subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", cmd],
                             capture_output=True, timeout=timeout, creationflags=flags)
        return out.stdout.decode("utf-8", "replace")
    except (OSError, subprocess.SubprocessError):
        return ""


def listening_ports() -> dict:
    """Loopback/all-interface TCP ports and the process listening on each, cached 15 s.

    This is what makes detection honest: a server on a non-standard port (a second
    vLLM, KoboldCpp, whatever) still shows up because its process name is a hint,
    not because we guessed the port."""
    with _LISTEN_LOCK:
        if time.time() - _LISTEN_CACHE["at"] < 15 and _LISTEN_CACHE["ports"]:
            return dict(_LISTEN_CACHE["ports"])
    ps = ("$rows = Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue | "
          "Where-Object { $_.LocalAddress -in @('127.0.0.1','0.0.0.0','::1','::') }; "
          "foreach ($c in $rows) { $p = Get-Process -Id $c.OwningProcess -ErrorAction SilentlyContinue; "
          "if ($p) { '{0}`t{1}' -f $c.LocalPort, $p.ProcessName } }")
    ports: dict = {}
    for line in _ps(ps).splitlines():
        parts = line.strip().split("\t")
        if len(parts) == 2 and parts[0].isdigit():
            ports.setdefault(int(parts[0]), set()).add(parts[1].strip())
    ports = {port: sorted({n for n in names if n}) for port, names in ports.items()}
    with _LISTEN_LOCK:
        _LISTEN_CACHE["at"] = time.time()
        _LISTEN_CACHE["ports"] = ports
    return dict(ports)


def _kind_for(port: int, names: list[str]) -> str:
    for name in names:
        low = name.lower()
        if "ollama" in low:
            return "ollama"
        if "lm studio" in low or "lmstudio" in low or low == "lm studio.exe":
            return "lmstudio"
        if "vllm" in low:
            return "vllm"
        if "llama" in low or "kobold" in low:
            return "llamacpp"
        if "sglang" in low:
            return "sglang"
    return KIND_BY_PORT.get(port, "")


def local_candidates() -> list:
    """Every local endpoint worth probing: known ports + ports a model server owns."""
    cands: dict = {}

    def add(port: int, names=(), source="pc"):
        url = "http://127.0.0.1:%d" % port
        if url in cands:
            return
        cands[url] = {"url": url, "port": port, "source": source,
                      "kind": _kind_for(port, list(names)), "process": (list(names) or [""])[0]}

    for port in KNOWN_MODEL_PORTS:
        add(port)
    for port, names in listening_ports().items():
        if any(MODEL_PROCESS_HINT.search(n or "") for n in names) and port not in KNOWN_MODEL_PORTS:
            add(port, names)
        elif port in KNOWN_MODEL_PORTS:
            cands["http://127.0.0.1:%d" % port]["process"] = (names or [""])[0]
            cands["http://127.0.0.1:%d" % port]["kind"] = _kind_for(port, names) or cands[
                "http://127.0.0.1:%d" % port]["kind"]
    return list(cands.values())


def tailnet_hosts() -> list:
    """Tailscale peers' IPv4 addresses (the GPU box and friends)."""
    out = _ps("tailscale status --json 2>$null", timeout=6)
    try:
        data = json.loads(out) if out.strip() else {}
    except ValueError:
        return []
    hosts = []
    for peer in (data.get("Peer") or {}).values():
        for ip in (peer.get("TailscaleIPs") or []):
            if isinstance(ip, str) and ":" not in ip:
                hosts.append(ip)
                break
    return hosts


def lan_hosts() -> list:
    """The /24 around each local IPv4 interface, minus this machine and link-local."""
    out = _ps("Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue | "
              "Where-Object { $_.IPAddress -notlike '127.*' -and $_.IPAddress -notlike '169.254.*' } | "
              "Select-Object -ExpandProperty IPAddress", timeout=6)
    nets = []
    for ip in (x.strip() for x in out.splitlines()):
        if not re.match(r"^\d+\.\d+\.\d+\.\d+$", ip):
            continue
        base = ".".join(ip.split(".")[:3])
        if base not in nets:
            nets.append(base)
    hosts = []
    for base in nets[:2]:
        for n in range(1, 255):
            hosts.append("%s.%d" % (base, n))
    return hosts


def probe_endpoint(url: str, kind: str = "", source: str = "", timeout: float = 2.0) -> dict:
    """Ask one endpoint for its models. Ollama's /api/tags is the fallback for older builds."""
    base = str(url).strip().rstrip("/")
    if not re.match(r"^https?://", base, re.I):
        base = "http://" + base
    api = base + ("/models" if base.endswith("/v1") else "/v1/models")
    entry = {"url": base, "api": api, "ok": False, "kind": kind, "source": source,
             "models": [], "roles": {}, "error": "", "max_model_len": None}
    try:
        req = urllib.request.Request(api, headers={"Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read(1_000_000).decode("utf-8", "replace"))
        ids, window = [], None
        for m in (data.get("data") or []):
            if isinstance(m, dict) and m.get("id"):
                ids.append(str(m["id"]))
                window = m.get("max_model_len") or m.get("context_length") or window
        entry.update(ok=True, models=ids[:20], max_model_len=window,
                     roles={i: model_role(i) for i in ids[:20]})
        return entry
    except Exception as exc:
        entry["error"] = str(exc)[:160]
    # Ollama's native listing (some builds serve it but not /v1/models).
    if "11434" in base or "ollama" in (kind or ""):
        try:
            req = urllib.request.Request(base.split("/v1")[0] + "/api/tags",
                                         headers={"Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read(1_000_000).decode("utf-8", "replace"))
            ids = [str(m.get("name")) for m in (data.get("models") or []) if m.get("name")]
            if ids:
                entry.update(ok=True, kind=entry["kind"] or "ollama", models=ids[:20],
                             error="", roles={i: model_role(i) for i in ids[:20]})
        except Exception:
            pass
    return entry


def scan_servers(network: bool = False) -> dict:
    """Probe the PC, and (when asked) the tailnet and LAN, in parallel."""
    started = time.time()
    local = local_candidates()
    found: list = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=24) as pool:
        futs = [pool.submit(probe_endpoint, c["url"], c["kind"], c["source"], 2.0) for c in local]
        for fut in concurrent.futures.as_completed(futs):
            entry = fut.result()
            if entry["ok"]:
                found.append(entry)
    scanned = {"pc": len(local), "tailnet": 0, "lan": 0}
    if network:
        targets = [("tailnet", h) for h in tailnet_hosts()]
        scanned["tailnet"] = len(targets)
        lan = lan_hosts()
        scanned["lan"] = len(lan)
        targets += [("lan", h) for h in lan]
        jobs = [(h, port) for _, h in targets for port in NETWORK_MODEL_PORTS]
        # A short timeout and many workers: a dead host fails fast, a live one answers once.
        with concurrent.futures.ThreadPoolExecutor(max_workers=64) as pool:
            futs = {pool.submit(probe_endpoint, "http://%s:%d" % (host, port), "", source, 0.45): (host, port)
                    for host, port in jobs}
            try:
                for fut in concurrent.futures.as_completed(futs, timeout=25):
                    host, port = futs[fut]
                    try:
                        entry = fut.result()
                    except Exception:
                        continue
                    if entry["ok"] and not any(s["url"] == entry["url"] for s in found):
                        found.append(entry)
            except concurrent.futures.TimeoutError:
                pass   # a partial sweep is still useful; live servers answered already
    # The endpoint the builder already uses, even if it is not running right now.
    choice = builder_choice()
    if choice and not any(s["url"] == choice.get("url") for s in found):
        found.append({"url": choice.get("url"), "api": choice.get("url", "") + "/v1/models",
                      "ok": False, "kind": choice.get("kind", ""), "source": "saved",
                      "models": [choice.get("model")], "error": "saved, not answering now",
                      "max_model_len": choice.get("max_model_len")})
    order = {"pc": 0, "tailnet": 1, "lan": 2, "saved": 3}
    found.sort(key=lambda s: (order.get(s.get("source"), 9), s.get("url") or ""))
    return {"servers": found, "selected": choice or None, "selected_vision": vision_choice() or None, "scanned": scanned,
            "seconds": round(time.time() - started, 1)}


def builder_choice() -> dict:
    """The local model the builder was told to use (Settings > Local builder model)."""
    st = state_load()
    choice = st.get("builder") or {}
    if isinstance(choice, dict) and choice.get("url") and choice.get("model"):
        return choice
    return {}


def builder_choice_save(choice: dict | None) -> dict:
    st = state_load()
    if choice:
        st["builder"] = choice
    else:
        st.pop("builder", None)
    state_save(st)
    return builder_choice()


PROFILE_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,39}$")


def find_codex_cli() -> str | None:
    """The Codex launcher: PATH first, then the npm global shim."""
    exe = shutil.which("codex")
    if exe:
        return exe
    candidates = []
    appdata = os.environ.get("APPDATA")
    if appdata:
        candidates.append(os.path.join(appdata, "npm", "codex.cmd"))
    candidates.append(r"C:\nvm4w\nodejs\codex.cmd")
    for path in candidates:
        if os.path.isfile(path):
            return path
    return None


def _run_quiet(argv: list[str], timeout: float = 15.0) -> tuple[int, str]:
    flags = subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0
    try:
        proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=timeout, creationflags=flags)
        return proc.returncode, (proc.stdout or "") + (proc.stderr or "")
    except (OSError, subprocess.SubprocessError) as exc:
        return -1, str(exc)


def list_profiles(codex_home: str) -> list[dict]:
    """Profiles the director can use: <name>.config.toml and [profiles.*] in config.toml."""
    profiles: list[dict] = []
    seen: set[str] = set()

    def add(name: str, data: dict, path: str) -> None:
        if name in seen or not PROFILE_NAME_RE.match(name):
            return
        seen.add(name)
        profiles.append({
            "name": name,
            "file": path,
            "model": str(data.get("model") or ""),
            "provider": str(data.get("model_provider") or ""),
            "context_window": data.get("model_context_window"),
        })

    folder = codex_home
    if os.path.isdir(folder):
        for path in sorted(glob.glob(os.path.join(folder, "*.config.toml"))):
            name = os.path.basename(path)[:-len(".config.toml")]
            try:
                with open(path, "rb") as fh:
                    data = tomllib.load(fh)
            except (OSError, tomllib.TOMLDecodeError):
                data = {}
            add(name, data if isinstance(data, dict) else {}, path)
    cfg_path = os.path.join(folder, "config.toml")
    try:
        with open(cfg_path, "rb") as fh:
            cfg = tomllib.load(fh)
        for name, entry in (cfg.get("profiles") or {}).items():
            if isinstance(entry, dict):
                add(name, entry, cfg_path)
    except (OSError, tomllib.TOMLDecodeError):
        pass
    return profiles


def write_profile(codex_home: str, name: str, model: str, overwrite: bool = False) -> str:
    """Create a minimal director profile; the harness supplies the rest in memory."""
    if not PROFILE_NAME_RE.match(name):
        raise ValueError("profile name must be 1-40 letters, digits, dots, dashes or underscores")
    model = str(model or "").strip()
    if not model or any(ch in model for ch in "\r\n\"'\\"):
        raise ValueError("choose a model id without quotes or line breaks")
    path = os.path.join(codex_home, f"{name}.config.toml")
    if os.path.exists(path) and not overwrite:
        raise FileExistsError(f"profile '{name}' already exists at {path}")
    os.makedirs(codex_home, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("# Created by Orca Harness setup.\n")
        fh.write(f'model = "{model}"\n')
    return path


def default_builder_ready() -> bool:
    """A legacy hyperqwen/qwen4 profile still counts as a local Worker choice."""
    legacy = os.path.join(os.path.expanduser("~"), ".codex-orch", "hyperqwen.config.toml")
    raw = r"C:\Users\leonf\ai-os\dashboard\data\codex\raw-local\hyperqwen.config.toml"
    return os.path.isfile(legacy) or os.path.isfile(raw)


def vision_choice() -> dict:
    """The vision model that describes new shots for a director that cannot see them."""
    choice = state_load().get("vision") or {}
    if isinstance(choice, dict) and choice.get("url") and choice.get("model"):
        return choice
    return {}


def vision_choice_save(choice: dict | None) -> dict:
    st = state_load()
    if choice:
        st["vision"] = choice
    else:
        st.pop("vision", None)
    state_save(st)
    return vision_choice()

def savings_choice() -> dict:
    """Savings toggles for Orca Harness (Settings > Savings)."""
    st = state_load()
    return load_savings(st)


def savings_choice_save(data: dict | None) -> dict:
    """Validate, merge and persist savings toggles."""
    st = state_load()
    existing = load_savings(st)
    if data is None:
        merged = savings_defaults()
    else:
        validated, errors = validate_savings_request(data)
        if errors:
            raise ValueError("; ".join(errors))
        merged = merge_savings(existing, validated)
    st["savings"] = merged
    state_save(st)
    return load_savings(st)


def workflows_payload() -> dict:
    """Workflows visible to this user and the active id (Settings > Workflow)."""
    st = state_load()
    items = list_workflows()
    wf = active_workflow(state=st)
    return {"workflows": [public_workflow(w) for w in items],
            "active": wf["id"] if wf else ""}


def workflow_choice_save(workflow_id: str) -> dict:
    """Validate and store the chosen workflow id ('' = Standard)."""
    wf_id = str(workflow_id or "").strip()
    if wf_id and not get_workflow(wf_id):
        raise ValueError("unknown workflow")
    st = state_load()
    if wf_id:
        st[WORKFLOW_STATE_KEY] = wf_id
    else:
        st.pop(WORKFLOW_STATE_KEY, None)
    state_save(st)
    return workflows_payload()



def is_secret_path(rel: str) -> bool:
    parts = [p for p in rel.replace("\\", "/").split("/") if p]
    for part in parts:
        if part.startswith("."):
            return True
        low = part.lower()
        if low in SECRET_NAMES or low.endswith(SECRET_SUFFIXES):
            return True
    return False


def resolve_in(base: str, rel: str) -> str | None:
    """Resolve rel inside base; None if it escapes or is a secret."""
    if not rel or is_secret_path(rel):
        return None
    base_real = os.path.realpath(base)
    target = os.path.realpath(os.path.join(base_real, rel))
    if target != base_real and not target.startswith(base_real + os.sep):
        return None
    return target


# Media the chat may show from outside the workspace (the AI OS keeps its
# captures in ~/ai-os, the workspace is ~/NextJs). Only these extensions, only
# inside these roots: an arbitrary local-file server would be a leak.
MEDIA_EXTS = {
    ".png", ".jpg", ".jpeg", ".webp", ".gif", ".avif", ".bmp", ".svg",
    ".mp4", ".webm", ".mp3", ".wav", ".ogg", ".oga", ".m4a", ".opus", ".flac",
}
# Model/archive files a director links for Leon to download (the Blender scene,
# the exported glTF, textures). Same roots, same local-only server.
DOWNLOAD_EXTS = {
    ".glb", ".gltf", ".bin", ".blend", ".blend1", ".obj", ".fbx", ".stl",
    ".zip", ".ktx2", ".hdr", ".exr",
}


def local_media_roots() -> list[str]:
    roots = []
    if APP is not None:
        roots.append(APP.workspace)
    roots.append(os.path.join(os.path.expanduser("~"), "ai-os"))
    # Leon's generated three.js/Blender projects live in ~/html; the director's
    # workspace is usually a scratch folder elsewhere, so it links into this.
    roots.append(os.path.join(os.path.expanduser("~"), "html"))
    out = []
    for root in roots:
        root = os.path.realpath(root)
        if os.path.isdir(root) and root not in out:
            out.append(root)
    return out


def resolve_local_media(raw: str) -> str | None:
    """An absolute local media path, only inside an allowed root and type."""
    p = unquote(raw or "").strip().replace("\\", "/")
    p = re.sub(r"^file:///?", "", p, flags=re.I)
    p = re.sub(r"^/+", "", p)
    if not re.match(r"^[A-Za-z]:/", p):
        return None
    ext = os.path.splitext(p)[1].lower()
    if ext not in MEDIA_EXTS and ext not in DOWNLOAD_EXTS:
        return None
    if os.path.basename(p).lower() in SECRET_NAMES:
        return None
    target = os.path.realpath(p)
    for root in local_media_roots():
        if target.startswith(root + os.sep) and os.path.isfile(target):
            return target
    return None


def find_attachment(name: str) -> str | None:
    """Locate an uploaded image by name.

    Attachments outlive the workspace they were uploaded in, so history and
    previews keep working after switching folders.
    """
    if not re.match(r"^[A-Za-z0-9._ -]+$", name or "") or name.startswith("."):
        return None
    candidates = [os.path.join(ATTACH, name)]
    if APP is not None:
        candidates.append(os.path.join(APP.attachments_dir(), name))
    for path in candidates:
        if os.path.isfile(path):
            return path
    try:
        for job_id in sorted(os.listdir(RUNS), reverse=True):
            meta_path = os.path.join(RUNS, job_id, "run.json")
            try:
                with open(meta_path, "r", encoding="utf-8") as fh:
                    meta = json.load(fh)
            except (OSError, ValueError):
                continue
            for att in meta.get("attachments") or []:
                if att.get("name") == name and meta.get("workspace"):
                    path = os.path.join(meta["workspace"], ".orchestrator",
                                        "attachments", name)
                    if os.path.isfile(path):
                        return path
    except OSError:
        pass
    return None


def rel_url(rel: str) -> str:
    return "/ws/" + "/".join(quote_part(p) for p in rel.replace("\\", "/").split("/") if p)


def quote_part(part: str) -> str:
    from urllib.parse import quote
    return quote(part, safe="")


MOJIBAKE_MARKERS = ("Ã¢", "â€", "Ã‚")
# A mojibake sequence starts with one of these and is 2-4 chars long.
MOJIBAKE_HEADS = frozenset("ÃÂâ")
# cp1252 puts these glyphs where Latin-1 has C1 controls; a byte decoded as
# Latin-1 keeps the control, so both spellings must map back to the same byte.
CP1252_EXTRA = {
    0x20AC: 0x80, 0x201A: 0x82, 0x0192: 0x83, 0x201E: 0x84, 0x2026: 0x85,
    0x2020: 0x86, 0x2021: 0x87, 0x02C6: 0x88, 0x2030: 0x89, 0x0160: 0x8A,
    0x2039: 0x8B, 0x0152: 0x8C, 0x017D: 0x8E, 0x2018: 0x91, 0x2019: 0x92,
    0x201C: 0x93, 0x201D: 0x94, 0x2022: 0x95, 0x2013: 0x96, 0x2014: 0x97,
    0x02DC: 0x98, 0x2122: 0x99, 0x0161: 0x9A, 0x203A: 0x9B, 0x0153: 0x9C,
    0x017E: 0x9E, 0x0178: 0x9F,
}


def _moji_byte(ch: str) -> int | None:
    c = ord(ch)
    if c < 0x100:
        return c
    return CP1252_EXTRA.get(c)


def repair_mojibake(text: str) -> str:
    """Undo UTF-8-read-as-cp1252 mojibake in builder output.

    The qwen builder echoes source files that are themselves double-encoded
    ("ÃƒÂ¢Ã¢â€š¬ââ‚¬Â" for "ââ‚¬â€"), and some shells re-encode glyphs. Each sequence is repaired
    on its own, longest first: grouping a whole line into one run failed as soon
    as the line also held a real ââ‚¬â„¢, ââ‚¬â€ or ââ‚¬Å“ (those are not valid UTF-8 on their
    own), which left whole lines mojibake (Leon 2026-12-13). A second layer
    ("ÃÆ’Â¢Ã¢ââ‚¬Å¡¬") is repaired by running the pass again.
    """
    if not text:
        return text
    for _ in range(3):
        if not any(marker in text for marker in MOJIBAKE_MARKERS):
            break
        fixed = _repair_mojibake_once(text)
        if fixed == text:
            break
        text = fixed
    return text


def _repair_mojibake_once(text: str) -> str:
    out: list[str] = []
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if ch in MOJIBAKE_HEADS:
            for ln in (4, 3, 2):
                seg = text[i:i + ln]
                try:
                    raw = bytes(_moji_byte(c) for c in seg)
                    fixed = raw.decode("utf-8")
                except (TypeError, UnicodeDecodeError):
                    continue
                if fixed and fixed != seg:
                    out.append(fixed)
                    i += ln
                    break
            else:
                out.append(ch)
                i += 1
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def scan_files(root: str, exts: tuple[str, ...], limit: int = MAX_SCAN_FILES,
               budget: float = MAX_SCAN_SECONDS) -> list[tuple[float, str]]:
    """Most-recent-first list of (mtime, relpath) for files with one of exts."""
    found: list[tuple[float, str]] = []
    started = time.time()
    root_real = os.path.realpath(root)
    harness_real = os.path.realpath(ROOT)
    skip = set(SKIP_DIRS)
    if root_real == harness_real:
        skip.update({"static"})
    for dirpath, dirnames, filenames in os.walk(root_real):
        # Never scan the harness's own folder: with the workspace set to its parent
        # (~/NextJs), static/index.html is the newest .html, so the auto preview
        # would show Orch Lab inside Orch Lab, recursing forever.
        dirnames[:] = [
            d for d in dirnames
            if d not in skip and not d.startswith(".")
            and os.path.realpath(os.path.join(dirpath, d)) != harness_real
        ]
        depth = dirpath[len(root_real):].count(os.sep)
        if depth >= 5:
            dirnames[:] = []
        for name in filenames:
            if not name.lower().endswith(exts):
                continue
            rel = os.path.relpath(os.path.join(dirpath, name), root_real)
            try:
                mtime = os.stat(os.path.join(dirpath, name)).st_mtime
            except OSError:
                continue
            found.append((mtime, rel))
            if len(found) >= limit or (time.time() - started) > budget:
                return sorted(found, key=lambda x: x[0], reverse=True)
    return sorted(found, key=lambda x: x[0], reverse=True)


def scan_html(root: str) -> list[tuple[float, str]]:
    return scan_files(root, (".html", ".htm"))


# --------------------------------------------------------------------------- job
def parse_codex_line(line: str) -> dict:
    """Translate one `codex exec --json` line into UI items.

    Shared by the live stream and the history reader so both render identically.
    """
    out = {"thread_id": None, "turn_started": False, "turn_completed": False,
           "usage": None, "top_error": None, "items": []}
    try:
        payload = json.loads(line)
    except ValueError:
        out["items"].append({"kind": "raw", "text": line})
        return out
    kind = payload.get("type")
    if kind == "thread.started":
        out["thread_id"] = payload.get("thread_id")
    elif kind == "turn.started":
        out["turn_started"] = True
        out["items"].append({"kind": "turn", "text": "started"})
    elif kind == "turn.completed":
        out["turn_completed"] = True
        out["usage"] = payload.get("usage") or {}
    elif kind == "turn.failed":
        err = payload.get("error") or {}
        out["items"].append({"kind": "error",
                             "text": err.get("message") or "turn failed"})
    elif kind == "error":
        out["top_error"] = str(payload.get("message") or "unknown error")
    elif kind in ("item.started", "item.completed"):
        item = payload.get("item") or {}
        itype = item.get("type")
        done = kind == "item.completed"
        raw = item if done else {**item, "status": "in_progress"}
        common = {"id": item.get("id"), "item_type": itype, "raw": raw}
        if itype == "agent_message":
            if done:
                out["items"].append({"kind": "message", "id": item.get("id"),
                                     "text": item.get("text", "")})
        elif itype == "reasoning":
            if done:
                out["items"].append({"kind": "reasoning", "id": item.get("id"),
                                     "text": item.get("text", "")})
        elif itype == "command_execution":
            out["items"].append({**common, "kind": "command",
                                 "command": item.get("command", ""),
                                 "output": item.get("aggregated_output", "") if done else "",
                                 "exit_code": item.get("exit_code") if done else None,
                                 "status": item.get("status") if done else "in_progress"})
        elif itype == "error":
            message = item.get("message", "")
            if done and not message.startswith("Model metadata for"):
                out["items"].append({"kind": "error", "text": message})
        elif itype:
            out["items"].append({**common, "kind": "tool"})
    else:
        out["items"].append({"kind": "raw", "text": line})
    return out


def thread_item_to_ui(item: dict) -> dict:
    """Map a native ThreadItem to the harness's render items."""
    itype = item.get("type")
    if itype == "agentMessage":
        return {"kind": "message", "id": item.get("id"), "text": item.get("text") or ""}
    if itype == "reasoning":
        parts = list(item.get("summary") or []) + list(item.get("content") or [])
        return {"kind": "reasoning", "id": item.get("id"),
                "text": "\n".join(str(p) for p in parts)}
    if itype == "commandExecution":
        return {"kind": "command", "id": item.get("id"),
                "command": item.get("command") or "",
                "output": item.get("aggregatedOutput") or "",
                "exit_code": item.get("exitCode"),
                "status": item.get("status"),
                "duration_ms": item.get("durationMs")}
    if itype == "userMessage":
        text = ""
        for part in item.get("content") or []:
            if isinstance(part, dict):
                text += str(part.get("text") or "")
        # The director receives the builder's result as a user turn. Rendering it as
        # a plain user message made it look like Leon typed the builder's report
        # (Leon 2026-12-13). Tag it so the UI can show a builder card instead.
        if text.startswith(_BUILDER_STEP_PREFIX):
            return {"kind": "builder", "text": text}
        return {"kind": "user", "text": text}
    return {"kind": "tool", "id": item.get("id"), "item_type": itype, "raw": item}


def list_payload(result: dict) -> list:
    """App-server list responses arrive as {data: [...]} or {data: {items: [...]}}."""
    data = result.get("data") if isinstance(result, dict) else None
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        items = data.get("items")
        if isinstance(items, list):
            return items
    items = result.get("items") if isinstance(result, dict) else None
    return items if isinstance(items, list) else []


class Job:
    def __init__(self, brief: str, attachments: list[dict] | None = None,
                 kind: str = "job", thread_id: str | None = None,
                 builder_terminal: bool = True, gate_exempt: bool = False,
                 gate_shots: list[str] | None = None) -> None:
        self.id = time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]
        self.brief = brief
        self.attachments = attachments or []
        self.kind = kind                # job | resume
        self.status = "starting"        # starting|running|stopping|done|stopped|error|gated
        self.started = time.time()
        self.ended: float | None = None
        self.thread_id: str | None = thread_id
        self.turn_id: str | None = None
        self.active_turn_id: str | None = None
        self.usage = {"input_tokens": 0, "cached_input_tokens": 0,
                      "cache_write_input_tokens": 0, "output_tokens": 0,
                      "reasoning_output_tokens": 0, "total_tokens": 0}
        self.error: str | None = None
        self.tps: float | None = None
        self.turn_started_at: float | None = None
        self.context_window: int | None = None
        self.steers: list[dict] = []
        self.stop_requested = False
        self.send_now: str | None = None
        self.builder_terminal = builder_terminal
        self.gate_exempt = gate_exempt
        self.gate_shots = gate_shots
        self.gate: dict | None = None
        self.started_builder = False
        self.compacting: threading.Event | None = None
        # One folder per job (2026-12-14): its builder.log, report and tab markers live
        # here, so a queued job can never truncate a running one. Set by the App, which
        # knows the workspace; empty until then.
        self.orch_dir = ""
        self.label = " ".join((brief or "").split())[:44]
        # A short number for the worker tab (1, 2, 3...). It never changes for a job, so
        # closing an old tab leaves a gap instead of renumbering everything (Leon 2026-12-14).
        self.seq = 0

    def public(self) -> dict:
        return {
            "id": self.id,
            "brief": self.brief,
            "label": self.label,
            "seq": self.seq,
            "kind": self.kind,
            "attachments": self.attachments,
            "status": self.status,
            "started": self.started,
            "ended": self.ended,
            "thread_id": self.thread_id,
            "turn_id": self.turn_id,
            "active_turn_id": self.active_turn_id,
            "steers": self.steers,
            "usage": self.usage,
            "error": self.error,
            "tps": self.tps,
            "context_window": self.context_window,
            "gate": self.gate,
            "orch_dir": self.orch_dir,
        }


class App:
    def __init__(self, workspace: str, profile: str, model: str, port: int,
                 codex_home: str | None = None, context_window: int = DEFAULT_CONTEXT_WINDOW,
                 metrics_url: str = DEFAULT_METRICS_URL,
                 profile_file: str | None = None,
                 model_provider: str | None = None) -> None:
        self.lock = threading.RLock()
        self.workspace = os.path.abspath(workspace)
        self.profile = profile
        self.model = model
        self.port = port
        self.codex_home = codex_home or os.path.join(os.path.expanduser("~"), ".codex")
        self.profile_file = profile_file or os.path.join(
            self.codex_home, f"{profile}.config.toml")
        self.profile_data = self._load_profile()
        self.context_window = int(self.profile_data.get("model_context_window")
                                  or context_window)
        self.metrics_url = metrics_url
        self.metrics = {"ok": False, "tps": None, "prompt_tps": None,
                        "running": None, "source": metrics_url, "at": 0.0}
        self.limits: dict | None = None
        self.job: Job | None = None
        self.last_job: Job | None = None
        # A queue instead of "a job is already running" (Leon 2026-12-14): the GPU runs
        # ONE builder at a time, so later jobs wait here and start by themselves, each in
        # its own folder and its own terminal tab. ORCH_MAX_JOBS stays 1 unless set.
        self.pending: list[Job] = []
        self.known: dict[str, Job] = {}
        self.recent: list[dict] = []
        self.job_seq = 0
        self.max_jobs = max(1, int(os.environ.get("ORCH_MAX_JOBS", "1") or 1))
        self.preview: dict | None = None
        self.preview_override_mtime = 0.0
        self.preview_override: dict | None = None
        self.worker_pos = 0
        self.worker_mtime = 0.0
        self.worker_sig = None
        self.worker_dec = codecs.getincrementaldecoder("utf-8")("replace")
        self.worker_pending = ""
        # /new sets this: builder.log is one file for every run, so hiding the
        # column needs a flag, not just forgetting the job (see new_session()).
        self.worker_hidden = False
        self.report_sig = None
        self.brief_sig: dict[str, float] = {}
        self.media_seen: dict[str, float] = {}
        self.media_ready = False
        self.job_done = threading.Event()
        self.job_done.set()
        self.stopping = threading.Event()
        self.builder_terminal = True
        # Every tool call re-sends the whole director thread, so thread length x call count
        # is the bill (the 2026-12-13 ship run paid 12.8M input that way, 98% of it re-reads).
        # Compact between turns once the thread passes compact_at; 0 disables it.
        self.compact_at = int(os.environ.get("ORCH_COMPACT_AT", "45000") or 0)
        self.thread_tokens = 0
        self.compacted_from = 0
        # Consecutive failed builder steps on the current director thread (2026-12-16):
        # the director kept re-sending one-correction briefs after task 72172 FAILed four
        # times on the same firechess test. A streak turns into a harness notice that
        # tells it to let the Worker fix-recheck in a loop instead of repeating itself.
        self.builder_fail_streak = 0
        self.builder_fail_thread = ""
        self._threads: list[threading.Thread] = []
        saved_model = state_load().get("model")
        self.profile_model = saved_model or self.profile_data.get("model") or model
        self.model_provider = model_provider or self.profile_data.get("model_provider")
        self.effort = self.profile_data.get("model_reasoning_effort")
        self.verbosity = self.profile_data.get("model_verbosity")
        self.approval = self.profile_data.get("approval_policy") or "never"
        self.sandbox = self.profile_data.get("sandbox_mode") or "danger-full-access"
        self.dev_instructions = self.profile_data.get("developer_instructions")
        self.server = CodexAppServer(self.codex_home, self.on_notification)
        atexit.register(self.shutdown)

    def _load_profile(self) -> dict:
        try:
            with open(self.profile_file, "rb") as fh:
                data = tomllib.load(fh)
            return data if isinstance(data, dict) else {}
        except (OSError, tomllib.TOMLDecodeError) as exc:
            if os.path.exists(self.profile_file):
                log(f"profile read failed: {exc}")
            return {}

    def apply_profile(self, profile: str, model: str | None = None) -> None:
        self.profile = profile
        self.profile_file = os.path.join(self.codex_home, f"{profile}.config.toml")
        self.profile_data = self._load_profile()
        self.context_window = int(self.profile_data.get("model_context_window")
                                  or DEFAULT_CONTEXT_WINDOW)
        self.profile_model = (model or self.profile_data.get("model") or "").strip()
        self.model_provider = self.profile_data.get("model_provider")
        self.effort = self.profile_data.get("model_reasoning_effort")
        self.verbosity = self.profile_data.get("model_verbosity")
        self.approval = self.profile_data.get("approval_policy") or "never"
        self.sandbox = self.profile_data.get("sandbox_mode") or "danger-full-access"
        self.dev_instructions = self.profile_data.get("developer_instructions")
        with self.lock:
            self._panel_thread_id = None

    def setup_health(self) -> dict:
        codex = find_codex_cli()
        found = bool(codex)
        version = ""
        logged_in = False
        detail = ""
        if found:
            _rc, out = _run_quiet([codex, "--version"])
            version = next((line.strip() for line in out.splitlines() if line.strip()), "")
            _rc, out = _run_quiet([codex, "login", "status"])
            detail = next((line.strip() for line in out.splitlines() if line.strip()), "")
            low = out.lower()
            logged_in = ("logged in" in low and "not logged in" not in low
                         and "no account" not in low and "not authenticated" not in low)
        profiles = list_profiles(self.codex_home)
        current_exists = os.path.isfile(self.profile_file) or any(
            p["name"] == self.profile for p in profiles)
        builder = builder_choice()
        builder_default = default_builder_ready()
        st = state_load()
        setup = st.get("setup") if isinstance(st.get("setup"), dict) else {}
        done = bool(setup.get("done"))
        ready = bool(found and logged_in and current_exists and self.profile_model
                     and (builder or builder_default))
        return {
            "setup_done": done,
            "ready": ready,
            "needs_setup": not done and not ready,
            "codex": {"found": found, "path": codex or "", "version": version,
                      "logged_in": logged_in, "detail": detail},
            "profiles": profiles,
            "profile": self.profile,
            "profile_file": self.profile_file,
            "model": self.profile_model,
            "workspace": self.workspace,
            "builder": builder or None,
            "builder_ready": bool(builder or builder_default),
            "codex_home": self.codex_home,
        }

    def save_setup(self, data: dict) -> dict:
        profile = str(data.get("profile") or self.profile).strip()
        model = str(data.get("model") or "").strip()
        create = data.get("create_profile")
        if isinstance(create, dict):
            name = str(create.get("name") or profile).strip()
            new_model = str(create.get("model") or model).strip()
            write_profile(self.codex_home, name, new_model, bool(create.get("overwrite")))
            profile, model = name, new_model
        if not PROFILE_NAME_RE.match(profile):
            raise ValueError("invalid profile name")
        known = {p["name"]: p for p in list_profiles(self.codex_home)}
        profile_path = os.path.join(self.codex_home, f"{profile}.config.toml")
        if profile not in known and not os.path.isfile(profile_path):
            raise ValueError(f"profile '{profile}' was not found in {self.codex_home}")
        if not model and profile in known:
            model = known[profile].get("model") or ""
        if not model:
            raise ValueError("choose a model for the director")
        if not os.path.isfile(profile_path):
            write_profile(self.codex_home, profile, model, overwrite=False)
        self.apply_profile(profile, model)
        st = state_load()
        st["profile"] = profile
        st["model"] = model
        setup = st.get("setup") if isinstance(st.get("setup"), dict) else {}
        setup.update({"profile": profile, "model": model})
        if data.get("done"):
            setup["done"] = True
            setup["at"] = now_iso()
            setup.setdefault("first_run", now_iso())
        st["setup"] = setup
        state_save(st)
        return {"ok": True, "profile": profile, "model": model,
                "done": bool(setup.get("done"))}

    def setup_test(self) -> dict:
        director = {"ok": False, "detail": ""}
        try:
            models = self.native_models()
            items = models.get("data") or []
            director = {"ok": bool(items),
                        "detail": f"{len(items)} model(s) listed ({models.get('source')})"}
            if not items:
                director["detail"] = "app-server answered but listed no models"
        except Exception as exc:
            director = {"ok": False, "detail": str(exc)[:240]}
        builder = builder_choice()
        if not builder:
            worker = {"ok": default_builder_ready(),
                      "detail": ("using the default qwen4 on 127.0.0.1:8097"
                                 if default_builder_ready()
                                 else "no local Worker model selected")}
        else:
            try:
                info = probe_endpoint(builder["url"], builder.get("kind") or "", "saved", 3.0)
                if info.get("ok"):
                    worker = {"ok": True,
                              "detail": f"{builder['model']} on {builder['url']}"}
                else:
                    worker = {"ok": False, "detail": info.get("error") or "not reachable"}
            except Exception as exc:
                worker = {"ok": False, "detail": str(exc)[:240]}
        return {"director": director, "worker": worker}

    def shutdown(self) -> None:
        try:
            self.server.stop()
        except Exception:
            pass

    # -- lifecycle ---------------------------------------------------------
    def recover_stale_runs(self) -> None:
        """No job survives a server restart: mark runs still 'running' on disk as stopped,
        so the history and the status bar agree with reality after a restart."""
        try:
            names = os.listdir(RUNS)
        except OSError:
            return
        for name in names:
            path = os.path.join(RUNS, name, "run.json")
            try:
                with open(path, "r", encoding="utf-8") as fh:
                    meta = json.load(fh)
            except (OSError, ValueError):
                continue
            if not isinstance(meta, dict) or meta.get("status") not in ("starting", "running"):
                continue
            meta["status"] = "stopped"
            meta["ended"] = meta.get("ended") or time.time()
            meta["error"] = meta.get("error") or "harness restarted mid-job"
            try:
                with open(path, "w", encoding="utf-8") as fh:
                    json.dump(meta, fh, indent=2)
                log(f"recovered stale run {name} -> stopped")
            except OSError as exc:
                log(f"could not recover {name}: {exc}")

    def start(self) -> None:
        os.makedirs(RUNS, exist_ok=True)
        os.makedirs(ATTACH, exist_ok=True)
        self.recover_stale_runs()
        self.recent = self._read_recent_runs()
        # Numbering continues across a restart. Runs made before tabs had numbers get
        # one here, oldest first, skipping any number a newer run already owns.
        used = {r["seq"] for r in self.recent if r.get("seq")}
        nxt = 0
        for row in sorted(self.recent, key=lambda r: r.get("started") or 0):
            if not row.get("seq"):
                nxt += 1
                while nxt in used:
                    nxt += 1
                row["seq"] = nxt
                used.add(nxt)
        self.job_seq = max(used or {0})
        for target, name in (
            (self.preview_loop, "preview"),
            (self.worker_loop, "worker"),
            (self.brief_loop, "briefs"),
            (self.media_loop, "media"),
            (self.metrics_loop, "metrics"),
            (self.limits_loop, "limits"),
            (self.builder_loop, "builder"),
        ):
            th = threading.Thread(target=target, name=f"orch-{name}", daemon=True)
            th.start()
            self._threads.append(th)
        log(f"workspace: {self.workspace}")
        log(f"director : profile={self.profile} model={self.profile_model or 'default'} "
            f"effort={self.effort or 'default'} window={self.context_window}")
        log(f"app-server: lazy start on the first job (CODEX_HOME={self.codex_home})")

    def set_workspace(self, path: str) -> str:
        path = os.path.abspath(os.path.expanduser(path.strip().strip('"')))
        if not os.path.isdir(path):
            raise ValueError(f"not a directory: {path}")
        with self.lock:
            if self.job and self.job.status in ("starting", "running", "stopping"):
                raise ValueError("a job is running; stop it before switching folders")
            self.workspace = path
            self.preview = None
            self.preview_override = None
            self.preview_override_mtime = 0.0
            self.worker_pos = 0
            self.worker_sig = None
            self.report_sig = None
            self.brief_sig = {}
            self.media_seen = {}
            self.media_ready = False
        st = state_load()
        st["workspace"] = path
        state_save(st)
        HUB.publish({"type": "workspace", "workspace": path})
        return path

    # -- attachments -------------------------------------------------------
    def attachments_dir(self) -> str:
        return os.path.join(self.workspace, ".orchestrator", "attachments")

    def _clean_attachments(self, items) -> list[dict]:
        base = os.path.realpath(self.attachments_dir())
        result: list[dict] = []
        seen: set[str] = set()
        for raw in list(items or [])[:8]:
            path = raw.get("path") if isinstance(raw, dict) else str(raw)
            if not path:
                continue
            target = os.path.realpath(path) if os.path.isabs(path) else resolve_in(base, str(path))
            if not target or not os.path.isfile(target):
                continue
            if target != base and not target.startswith(base + os.sep):
                continue
            if target in seen:
                continue
            seen.add(target)
            name = os.path.basename(target)
            result.append({
                "name": name,
                "path": target,
                "url": "/attach/" + quote_part(name),
                "size": os.path.getsize(target),
            })
        return result

    # -- orchestrator ------------------------------------------------------
    def sees_images(self) -> bool:
        """Whether the current director model accepts image input.

        Astra answers a turn carrying an image with "At most 0 image(s) may be
        provided in one prompt", and a turn that called view_image carries one, so a
        visual step used to die. The capability is learned from that exact rejection
        and remembered per model in state.json."""
        blind = state_load().get("blind_models") or {}
        return not (isinstance(blind, dict) and blind.get(self.profile_model))

    def _mark_blind(self, reason: str) -> bool:
        st = state_load()
        blind = st.get("blind_models")
        if not isinstance(blind, dict):
            blind = {}
        already = bool(blind.get(self.profile_model))
        blind[self.profile_model] = {"at": now_iso(), "reason": str(reason)[:200]}
        st["blind_models"] = blind
        state_save(st)
        if not already:
            HUB.publish({"type": "error", "text":
                         f"{self.profile_model} cannot accept images; switching to a "
                         "text-only eyes routine (no view_image)."})
            log(f"director model {self.profile_model} marked blind: {str(reason)[:160]}")
        return not already

    @staticmethod
    def _is_image_rejection(message: str) -> bool:
        low = str(message or "").lower()
        return ("at most 0 image" in low
                or ("image(s) may be provided" in low)
                or ("does not support image" in low)
                or ("image input" in low and "not supported" in low))

    def _director_instructions(self) -> str | None:
        """The profile's developer instructions, with the builder command pointed at this
        harness's own launcher. The profile stays untouched on disk; the swap is in memory
        and logged, so the director runs the builder in the visible terminal from here on.
        The profile file is read fresh each time so instruction edits apply without a
        restart of the harness."""
        fresh = self._load_profile()
        if fresh:
            self.dev_instructions = fresh.get("developer_instructions")
        text = self.dev_instructions or DEFAULT_DIRECTOR_INSTRUCTIONS
        if not os.path.isfile(BUILDER_RUNNER):
            return text
        text = QWEN_EXEC_RE.sub(BUILDER_RUNNER.replace("\\", "\\\\"), text)
        # The launcher is asynchronous: it returns at once so a long builder run can never
        # be killed by Codex's ~10-minute command cap (the 744 stall, 2026-12-13).
        text += (
            "\n\n## How a builder step returns\n\n"
            "Run the builder with the command above. It answers immediately with "
            "`[builder started]`, and then YOUR TURN IS OVER: return no tool call and "
            "wait. There is no stream to watch any more. A stored poll helper, "
            "`write_stdin` on the builder session, a sleep, or another exec after a step "
            "has started is a BUG: each one is billed as one more full read of this "
            "thread, and 38 empty polls were 21% of a real run's calls. The harness sends "
            "you a NEW turn containing the builder's report, its trace and this run's "
            "screenshots. Treat that turn as the builder's answer: ")
        if self.sees_images():
            text += (
                "open the shots with view_image (at most 3 per step, never one you already "
                "opened in this job), then either accept and report to Leon, or write the "
                "smallest next task file and run the builder again.")
        else:
            text += (
                "do NOT call view_image - this model rejects image input and the call would "
                "fail the whole turn. The turn carries a vision model's written read of the "
                "shots: judge the visual step from that read and the report, name what is "
                "wrong from it, then either accept and report to Leon, or write the smallest "
                "next task file and run the builder again. If no vision read is present, say "
                "plainly that you cannot see the picture and ask Leon to judge it.")
        text += (" If a call says `[builder busy]`, a step is already "
                 "running: end your turn and wait for its report instead.\n")
        text += (
            "\n## Worker session and context\n\n"
            "Each builder result starts with `Worker context: used / window \u00b7 step N` from "
            "the Worker's last turn. The Worker is NOT auto-compacted during a step; the "
            "harness starts a fresh Worker session by itself when that context passes its "
            "limit, and after /new. You can also force a fresh session for your next "
            "`builder-run` by writing an empty file `.orchestrator/builder-fresh` first "
            "(do that when the Worker repeats mistakes or the task changes direction). A "
            "fresh Worker only knows your next task brief, so make every brief stand alone: "
            "goal, exact files and changes, and the check that proves it.\n")
        _map_sav = load_savings(state_load())
        if _map_sav.get("repoMap"):
            _repo_map = build_repo_map(self.workspace, state_file=STATE_FILE)
            if _repo_map:
                text += ("\n## Reusable workspace file map\n\n" + _repo_map +
                         "\nUse this bounded, cached workspace-relative map for orientation. "
                         "It excludes hidden, dependency, generated and symlinked paths. "
                         "Refresh it only when the file metadata changes or a listed path is "
                         "stale; do not treat it as authorization to inspect other projects.\n")
        # The builder is a local text model. Telling it to look at a screenshot makes
        # Codex send an image to a model with none, the step dies with
        # "At most 0 image(s) may be provided", and the director reads silence.
        if self.sees_images():
            text += (
                "\n## The builder cannot see\n\n"
                "The builder model is text-only. NEVER put view_image (or any image call) in "
                "a builder task: it fails the whole step. Ask the builder to write the "
                "screenshots and report their paths; YOU open them with view_image and judge "
                "the picture. A builder task that mentions an existing screenshot is fine; "
                "one that asks the builder to look at it is not.\n")
        else:
            text += (
                "\n## Neither you nor the builder can see images\n\n"
                "The builder model is text-only, and so is yours: never put view_image in a "
                "builder task and never call it yourself. Ask the builder to write the "
                "screenshots; the harness has a vision model describe them in the result "
                "turn. Judge from that description and say plainly when it is missing.\n")
        # Measured on the 19:00 step (2026-12-13): 35 failed calls, and nearly all were
        # shell quoting - 12 `python -c` tracebacks, 6 syntax errors, 4 unterminated
        # PowerShell strings, 1 mojibake command - plus a dozen rg no-match exits.
        text += (
            "\n## Shell quirks on this PC\n\n"
            "The shell is PowerShell 5.1 and it mangles long inline commands. Do NOT run "
            "multi-line `python -c \"...\"` or inline regexes with nested quotes and "
            "backticks: write the script to a file with write_file, then run "
            "`python .orchestrator/<name>.py`. Keep every shell string ASCII - no em "
            "dashes, middots, arrows or curly quotes in a command; inside the python file "
            "use \\u escapes. And `rg`/`Select-String` exit 1 when they find nothing: that "
            "is a no-match, not a failure, so do not chase it.\n")
        text += (
            "\n## Computer use (the open_computer_use MCP tools)\n\n"
            "For a task inside a native desktop app or a Windows dialog (not a website you "
            "can check another way), you can drive the app through the open_computer_use "
            "MCP server: list_apps, list_windows, get_app_state, click, "
            "perform_secondary_action, scroll, drag, type_text, press_key, set_value. "
            "Always call get_app_state for the app first, then act using an element_index "
            "from that same state (prefer element_index over x/y), and call get_app_state "
            "again after the action to verify. Keep the tree small with text_limit and "
            "include_screenshot only when you need the picture. Never touch password "
            "managers, banking, login or payment windows, never type passwords or secrets, "
            "never click through UAC prompts, and ask Leon for a yes before anything that "
            "sends, posts, buys, deletes or submits. Do not hand a computer-use task to the "
            "builder unless it is clearly about one app, and if you do, the brief MUST tell "
            "the text-only builder to pass include_screenshot:false to get_app_state.\n")
        text += (
            "\n## Worker tools (must be accurate in every task file)\n\n"
            "The Worker can use `exec_command` (PowerShell; read with `Get-Content -LiteralPath` or "
            "`rg -n`, and run checks), `write_stdin`, `write_file` for exact file content, "
            "`generate_image`, and the `open_computer_use` MCP tools. It does NOT have "
            "`read_exact`, `read_file`, `exec`, or `apply_patch`: never put those names in a "
            "task file. Use `write_file` for whole files and small edits. Do not ask the Worker "
            "to page through a large file in repeated chunks: name the function or line range, "
            "and use `rg -n` to locate symbols first.\n")
        # Append savings-based instructions if any flags are on
        _st = state_load()
        _sav = load_savings(_st)
        _sav_text = director_savings_instructions(_sav)
        if _sav_text:
            text += _sav_text
        # The selected workflow (Settings > Workflow) is a playbook for the current kind
        # of work. Personal workflows only load when this is their owner's machine.
        _wf_text = director_workflow_instructions(state=_st)
        if _wf_text:
            text += _wf_text

        return text

    def _thread_params(self) -> dict:
        params: dict = {
            "cwd": self.workspace,
            "approvalPolicy": self.approval,
            "sandbox": self.sandbox,
        }
        if self.profile_model:
            params["model"] = self.profile_model
        if self.model_provider:
            params["modelProvider"] = self.model_provider
        instructions = self._director_instructions()
        if instructions:
            params["developerInstructions"] = instructions
        cfg: dict = {}
        if self.verbosity:
            cfg["model_verbosity"] = self.verbosity
        if self.profile_data.get("model_context_window"):
            cfg["model_context_window"] = self.profile_data["model_context_window"]
        if cfg:
            params["config"] = cfg
        return params

    def _input(self, job: Job) -> list[dict]:
        brief = job.brief
        # Belt and braces: compaction can strip the developer block, so the rule
        # also rides on every user turn where it cannot be lost.
        brief += ("\n\n(harness rule: you are the orchestrator. Do not create or edit "
                  "source files directly - never use apply_patch/write_file on project "
                  "files. Write a task file under .orchestrator/ and run the builder "
                  "instead.)")
        if self.sees_images():
            # Belt and braces for a thread whose developer instructions predate this
            # rule: the text-only builder must never be told to look at a picture.
            brief += ("\n\n(harness note: the builder model is text-only - never put "
                      "view_image or any image call in a builder task; ask it to write "
                      "screenshots and open them yourself.)")
        inputs = [{"type": "text", "text": brief}]
        for att in job.attachments:
            kind = "localAudio" if att["name"].lower().endswith(AUDIO_EXTS) else "localImage"
            if kind == "localImage" and not self.sees_images():
                inputs[0]["text"] += ("\n\n(an image was attached but this model cannot "
                                      "receive images: %s)" % att.get("name"))
                continue
            inputs.append({"type": kind, "path": att["path"]})
        return inputs

    # -- the builder's visible terminal ------------------------------------
    def _orch_path(self, *parts: str) -> str:
        return os.path.join(self.workspace, ".orchestrator", *parts)

    def _write_orch_files(self, job: Job) -> None:
        """Tell the builder launcher which job/thread it is serving and whether the visible
        terminal is on. builder_run.py reads these; it runs inside the tab, not here.
        current-job.txt is the POINTER and stays in the flat .orchestrator; everything the
        run writes lands in this job's own folder, .orchestrator/jobs/<id>/."""
        try:
            os.makedirs(self._orch_path(), exist_ok=True)
            os.makedirs(job.orch_dir or self._orch_path(), exist_ok=True)
            with open(self._orch_path("current-job.txt"), "w", encoding="utf-8") as fh:
                fh.write(job.id)
            with open(self._orch_path("orch-thread.txt"), "w", encoding="utf-8") as fh:
                fh.write(job.thread_id or "")
            with open(self._orch_path("builder-terminal.json"), "w", encoding="utf-8") as fh:
                json.dump({"enabled": bool(job.builder_terminal), "job": job.id}, fh)
        except OSError as exc:
            log(f"orch files write failed: {exc}")

    def _job_paths(self, job: Job | None) -> tuple[str, str]:
        """(builder.log, builder-report.md) for a job: its own folder. The flat pair is only
        for runs made before jobs had folders - a NEW job with no log yet must show "waiting",
        not the last run's transcript (Leon, 2026-12-14: the builder column was stale)."""
        base = (job.orch_dir if job and job.orch_dir else self._orch_path())
        log = os.path.join(base, "builder.log")
        report = os.path.join(base, "builder-report.md")
        if job is not None and job.orch_dir:
            return log, report
        if not os.path.exists(log) and not os.path.exists(report):
            flat_log = self._orch_path("builder.log")
            flat_report = self._orch_path("builder-report.md")
            if os.path.exists(flat_log) or os.path.exists(flat_report):
                return flat_log, flat_report
        return log, report

    def _job_file(self, job: Job | None, name: str) -> str:
        """A marker the builder writes for one step (builder-result.json, builder-active.json):
        this job's own folder when it has one, else the flat legacy path."""
        if job is not None and job.orch_dir:
            return os.path.join(job.orch_dir, name)
        return self._orch_path(name)

    def _builder_active(self) -> dict | None:
        """The running builder step (builder-active.json), or None when no Worker is working."""
        try:
            with open(self._orch_path("builder-active.json"), "r", encoding="utf-8") as fh:
                active = json.load(fh)
        except (OSError, ValueError):
            return None
        if not isinstance(active, dict):
            return None
        started = float(active.get("started") or 0)
        if started and time.time() - started > 60 * 60:
            return None
        return active

    def _builder_step_owner(self, active: dict) -> tuple[str, str]:
        """(director thread id, director job id) that started the running builder step.
        The tab dispatcher writes job into builder-active.json; a tab opened before that
        field existed is resolved through the launcher's task->job pointer."""
        job_id = str(active.get("job") or "")
        if not job_id:
            try:
                with open(self._orch_path("builder-last-task.json"), "r", encoding="utf-8") as fh:
                    last = json.load(fh)
                same_task = os.path.normcase(os.path.abspath(str(last.get("task") or ""))) == \
                    os.path.normcase(os.path.abspath(str(active.get("task") or "")))
                if same_task:
                    job_id = str(last.get("job") or "")
            except (OSError, ValueError):
                pass
        return (self._thread_of(job_id), job_id) if job_id else ("", "")

    def _send_builder_steer(self, pid: int, job_id: str, say: str, steer_id: str) -> bool:
        """Type the steer into the visible builder TUI's console (builder_run.py --steer),
        mirror it into that step's builder.log so the Worker column shows it, and tell the
        page. Split from _steer_builder so the targeting logic can be tested offline."""
        script = os.path.join(ROOT, "builder_run.py")
        if pid <= 0 or not os.path.isfile(script):
            return False
        folder = os.path.join(self._orch_path("jobs"), job_id) if job_id else self._orch_path()
        try:
            os.makedirs(folder, exist_ok=True)
        except OSError:
            pass
        tmp = os.path.join(folder, "steer-%s.txt" % steer_id)
        try:
            with open(tmp, "w", encoding="utf-8") as fh:
                fh.write(say)
        except OSError:
            return False
        env = os.environ.copy()
        if job_id:
            env["ORCH_JOB"] = job_id
        ok = False
        try:
            proc = subprocess.run(
                [sys.executable, script, "--steer", str(pid), tmp],
                cwd=self.workspace, env=env, capture_output=True, text=True, timeout=20)
            ok = proc.returncode == 0
        except Exception as exc:
            log(f"builder steer failed: {exc}")
        finally:
            try:
                os.remove(tmp)
            except OSError:
                pass
        if not ok:
            log("builder steer was not injected: the Worker console did not accept input")
            return False
        try:
            with open(os.path.join(folder, "builder.log"), "a", encoding="utf-8") as fh:
                fh.write("\nsteer\n%s\n" % say)
        except OSError:
            pass
        HUB.publish({"type": "builder_steer", "job_id": job_id or None,
                     "steer": {"id": steer_id, "text": say, "state": "sent"}})
        log(f"builder steered (job {job_id or '?'}): {say[:80]}")
        return True

    def _steer_builder(self, text: str, thread_id: str | None) -> bool:
        """Forward a steer to the local builder when the step it is running belongs to
        the same director session. A chat steer reaches the director as turn/steer; the
        Worker must hear the same addendum instead of finishing the old task blind."""
        text = " ".join(str(text or "").split())
        if os.name != "nt" or not text or not thread_id:
            return False
        active = self._builder_active()
        if not active:
            return False
        step_thread, step_job = self._builder_step_owner(active)
        if not step_thread or step_thread != thread_id:
            return False
        try:
            pid = int(active.get("pid") or 0)
        except (TypeError, ValueError):
            pid = 0
        say = "[steer from Leon] " + text
        if len(say) > 2000:
            say = say[:1997] + "..."
        return self._send_builder_steer(pid, step_job, say, uuid.uuid4().hex[:8])

    def watch_builder(self, job_id: str | None = None) -> dict:
        """Open a live Windows Terminal tab on one job's builder.log, on demand."""
        if os.name != "nt":
            return {"ok": False, "error": "Windows only"}
        job = self.known.get(job_id or "") if job_id else (self.job or self.last_job)
        log_path, _report = self._job_paths(job)
        suffix = (" \u00b7 " + job.id) if job else ""
        quoted = log_path.replace("'", "''")
        ps = ("$p = '%s'; if (-not (Test-Path -LiteralPath $p)) { "
              "Write-Host 'waiting for the builder log...'; "
              "while (-not (Test-Path -LiteralPath $p)) { Start-Sleep -Seconds 1 } }; "
              "Get-Content -LiteralPath $p -Wait -Tail 200" % quoted)
        title = "orca \u00b7 follow" + suffix
        try:
            subprocess.Popen(["wt.exe", "-w", "0", "new-tab", "--title", title,
                              "--suppressApplicationTitle", "powershell", "-NoLogo",
                              "-NoProfile", "-NoExit", "-Command", ps],
                             cwd=self.workspace)
            return {"ok": True, "title": title}
        except OSError as exc:
            return {"ok": False, "error": str(exc)}

    def retry_builder(self) -> dict:
        """Re-queue the last builder step after a stall. Reads the flat pointer the
        launcher writes and runs the SAME launcher again, so the step is queued behind
        whatever is running and a dead tab is reopened by the launcher itself.
        Process-level only: no code is edited, nothing else is touched."""
        try:
            with open(self._orch_path("builder-last-task.json"), "r", encoding="utf-8") as fh:
                last = json.load(fh)
        except (OSError, ValueError):
            return {"ok": False, "error": "no builder step recorded yet"}
        task = str(last.get("task") or "")
        if not task or not os.path.isfile(task):
            return {"ok": False, "error": "the last task file is gone"}
        if not os.path.isfile(BUILDER_RUNNER):
            return {"ok": False, "error": "builder-run.cmd not found"}
        try:
            subprocess.Popen(["cmd", "/c", BUILDER_RUNNER, task], cwd=self.workspace,
                             creationflags=0x08000000 if os.name == "nt" else 0,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError as exc:
            return {"ok": False, "error": str(exc)}
        return {"ok": True, "task": os.path.basename(task)}

    # -- the director's eyes, as a gate ------------------------------------
    def _run_shots(self, started: float) -> list[str]:
        root = self._orch_path()
        if not os.path.isdir(root):
            return []
        found = []
        for dirpath, _dirs, files in os.walk(root):
            if any(seg in ("node_modules", ".git", "__pycache__")
                   for seg in dirpath.split(os.sep)):
                continue
            for name in files:
                if not name.lower().endswith((".png", ".jpg", ".jpeg", ".webp")):
                    continue
                path = os.path.join(dirpath, name)
                try:
                    stamp = os.stat(path).st_mtime
                except OSError:
                    continue
                if stamp >= started - 3:
                    found.append((stamp, path))
        found.sort()
        return [path for _stamp, path in found[-12:]]

    def _thread_rollout(self, thread_id: str | None) -> str | None:
        if not thread_id:
            return None
        root = os.path.join(self.codex_home, "sessions")
        if not os.path.isdir(root):
            return None
        matches = glob.glob(os.path.join(root, "**", f"rollout-*{thread_id}.jsonl"),
                            recursive=True)
        if not matches:
            return None
        try:
            return max(matches, key=os.path.getmtime)
        except OSError:
            return None

    def _viewed_shots(self, thread_id: str | None, started: float,
                      shots: list[str]) -> list[str]:
        """The shots of THIS run the director actually opened with view_image."""
        rollout = self._thread_rollout(thread_id)
        if not rollout:
            return []
        by_path = {os.path.normcase(os.path.abspath(p)): p for p in shots}
        by_name = {os.path.basename(p).lower(): p for p in shots}
        seen: set[str] = set()
        abs_re = re.compile(r"([A-Za-z]:[\\/][^\"'\r\n]+?\.(?:png|jpe?g|webp))", re.I)
        name_re = re.compile(r"[\"']([^\"'\r\n]+?\.(?:png|jpe?g|webp))[\"']", re.I)
        try:
            fh = open(rollout, "r", encoding="utf-8", errors="replace")
        except OSError:
            return []
        with fh:
            for line in fh:
                if "view_image" not in line:
                    continue
                try:
                    rec = json.loads(line)
                except ValueError:
                    continue
                if rec.get("type") != "response_item":
                    continue
                payload = rec.get("payload") or {}
                if payload.get("type") not in ("function_call", "custom_tool_call"):
                    continue
                blob = str(payload.get("name") or "") + " " + \
                    str(payload.get("arguments") or payload.get("input") or "")
                if "view_image" not in blob:
                    continue
                stamp = rec.get("timestamp")
                if stamp:
                    try:
                        when = datetime.fromisoformat(
                            str(stamp).replace("Z", "+00:00")).timestamp()
                        if when < started - 3:
                            continue
                    except ValueError:
                        pass
                for match in abs_re.finditer(blob):
                    hit = by_path.get(os.path.normcase(os.path.abspath(match.group(1))))
                    if hit:
                        seen.add(hit)
                for match in name_re.finditer(blob):
                    hit = by_name.get(os.path.basename(match.group(1)).lower())
                    if hit:
                        seen.add(hit)
        return sorted(seen)

    def _vision_described(self, shots: list[str]) -> list[str]:
        """Shots a configured vision model already described for a director that cannot see.

        builder_run.py writes .orchestrator/shots-vision.json after describing this run's
        PNGs, so a text-only director still gets located defects instead of a blind PASS."""
        path = self._orch_path("shots-vision.json")
        try:
            with open(path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            return []
        described = data.get("shots") if isinstance(data, dict) else None
        if not isinstance(described, dict):
            return []
        wanted = {os.path.normcase(os.path.abspath(p)) for p in shots}
        return [p for p in described if os.path.normcase(os.path.abspath(p)) in wanted]

    def _eyes_gate(self, job: Job) -> dict | None:
        shots = list(job.gate_shots) if job.gate_shots else self._run_shots(job.started)
        if not shots:
            return None
        viewed = self._viewed_shots(job.thread_id, job.started, shots)
        described = self._vision_described(shots)
        passed = len(viewed) + len(described) >= 2
        return {
            "shots": shots,
            "viewed": viewed,
            "described": described,
            "passed": passed,
            "via": "director" if len(viewed) >= 2 else ("vision" if passed else "none"),
            "bounced": (not passed) and (not job.gate_exempt),
            "checked": now_iso(),
        }

    def _bounce_gate(self, job: Job, gate: dict) -> None:
        paths = "\n".join("- " + p for p in gate["shots"][:6])
        text = (
            "Your last turn ended while this run had produced screenshots, but your thread shows "
            "at most %d view_image call(s) on them; the gate needs at least 2 on THIS run's PNGs. "
            "You may not report this step as done/PASS yet. Open these with view_image now, name "
            "what is visibly wrong and where, then fix it with the builder or report PASS only "
            "once the defects are gone:\n%s" % (len(gate["viewed"]), paths))
        try:
            self.start_job(text, kind="resume", thread_id=job.thread_id,
                           builder_terminal=job.builder_terminal, gate_exempt=True,
                           gate_shots=gate["shots"])
        except Exception as exc:
            log(f"gate bounce failed: {exc}")

    # -- the builder's async result ----------------------------------------
    def _kick_result_poll(self) -> None:
        """One delivery attempt, never two at once. Called by the builder thread and, as a
        safety net, by the state poll the page drives - a finished step must reach the
        director even if that one thread has died."""
        if getattr(self, "_result_busy", False):
            return
        self._result_busy = True
        try:
            self._poll_builder_result()
        except Exception as exc:
            log(f"builder result poll error: {exc}")
        finally:
            self._result_busy = False

    def builder_loop(self) -> None:
        while True:
            self._kick_result_poll()
            time.sleep(1.0)

    def _thread_of(self, job_id: str) -> str:
        """The director thread a job belongs to, from memory or from the run record."""
        job = self.known.get(job_id)
        if job is not None and job.thread_id:
            return job.thread_id
        for row in self.recent:
            if str(row.get("id") or "") == job_id:
                return str(row.get("thread_id") or "")
        try:
            with open(os.path.join(RUNS, job_id, "run.json"), "r", encoding="utf-8") as fh:
                return str((json.load(fh) or {}).get("thread_id") or "")
        except (OSError, ValueError):
            return ""

    def _pending_result(self):
        """(thread, path, result, finished) for a finished builder step nobody has delivered,
        or None. The step can belong to a job the harness has already moved past - Leon can
        send a new brief while the builder is still working - so the current job is tried
        first and then the recent ones, each with its own delivered marker. Without this a
        finished step that SAYS PASS was never handed back to the director (2026-12-14)."""
        order: list = []
        current = self.job or self.last_job
        if current is not None:
            order.append((current.id,
                          [os.path.join(current.orch_dir, "builder-result.json")]
                          if current.orch_dir else [self._orch_path("builder-result.json")]))
        # self.recent is the snapshot read at server start and is never refreshed, so a job
        # started since then lives only in self.known; a step that finishes after the
        # director moved to a newer brief sits in one of those (Leon, 2026-12-15: task
        # 72126 PASS was never handed back).
        rows = list(self.recent)
        seen_ids = {str(r.get("id") or "") for r in rows}
        for known_job in list(self.known.values()):
            if known_job.id and known_job.id not in seen_ids:
                seen_ids.add(known_job.id)
                rows.append({"id": known_job.id, "started": known_job.started})
        for row in sorted(rows, key=lambda r: r.get("started") or 0, reverse=True)[:12]:
            jid = str(row.get("id") or "")
            if jid and (current is None or jid != current.id):
                order.append((jid, [os.path.join(self._orch_path("jobs", jid), "builder-result.json"),
                                    self._orch_path("builder-result.json")]))
        for jid, paths in order:
            for path in paths:
                try:
                    if time.time() - os.path.getmtime(path) > 1800:
                        continue            # a stale result is history, not a turn to deliver
                    with open(path, "r", encoding="utf-8") as fh:
                        result = json.load(fh)
                except (OSError, ValueError):
                    continue
                if not isinstance(result, dict):
                    continue
                finished = float(result.get("finished") or 0)
                if not finished:
                    continue
                marker = os.path.join(os.path.dirname(path), "builder-result.delivered")
                try:
                    with open(marker, "r", encoding="utf-8") as fh:
                        if float(fh.read().strip() or 0) >= finished:
                            continue
                except (OSError, ValueError):
                    pass
                return (self._thread_of(jid), path, result, finished)
        return None

    def _poll_builder_result(self) -> None:
        """The builder launcher returns at once; when the step finishes its watcher writes
        builder-result.json. Deliver that as the director's next turn."""
        found = self._pending_result()
        if not found:
            return
        thread, path, result, finished = found
        marker = os.path.join(os.path.dirname(path), "builder-result.delivered")
        # The dispatcher removes builder-active.json a moment after the result lands;
        # wait for that so the director cannot start a second step in the gap.
        if os.path.exists(self._orch_path("builder-active.json")):
            return
        # Never wait on the lock here: a turn that holds it can wedge this poll forever,
        # and a finished builder step then sits undelivered (Leon, 2026-12-14: the FireChess
        # PASS never came back). If it is busy, try again on the next tick.
        if not self.lock.acquire(timeout=1.0):
            return
        try:
            live = bool(self.job and self.job.status in ("starting", "running", "stopping"))
            thread = thread or read_text_file(self._orch_path("orch-thread.txt"))
        finally:
            self.lock.release()
        if live or not thread:
            return
        shots = [str(p) for p in (result.get("shots") or [])]
        failed = self._builder_report_failed(result)
        with self.lock:
            same_thread = bool(thread) and thread == self.builder_fail_thread
            streak = ((self.builder_fail_streak + 1) if same_thread else 1) if failed else 0
        try:
            self.start_job(self._result_turn(result, shots, fail_streak=streak),
                           kind="resume", thread_id=thread,
                           builder_terminal=self.builder_terminal,
                           gate_shots=shots or None)
        except Exception as exc:
            log(f"builder result turn not started yet: {exc}")
            return
        with self.lock:
            self.builder_fail_thread = thread or ""
            self.builder_fail_streak = streak
        try:
            with open(marker, "w", encoding="utf-8") as fh:
                fh.write(str(finished))
        except OSError:
            pass
        HUB.publish({"type": "builder_result", "result": result})
        log("builder result delivered: exit %s, %d shot(s)"
            % (result.get("rc"), len(shots)))

    def _describe_shots(self, shots: list[str]) -> dict:
        """Name each shot's visible defects with the configured vision model.

        A local builder is usually text-only, and a director on a local model cannot
        open pictures either, so without this the eyes gate is either skipped or
        impossible to pass. The descriptions are written to shots-vision.json and the
        gate counts them as a look."""
        vision = vision_choice()
        if not vision or not shots:
            return {}
        base = str(vision.get("url") or "").rstrip("/")
        api = base + ("/chat/completions" if base.endswith("/v1") else "/v1/chat/completions")
        out: dict = {}
        for path in shots[:4]:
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
                     "You are checking a screenshot of a web page or 3D scene. Name the visible "
                     "defects and where they are: layout, overlaps, missing content, broken "
                     "colours, clipped text. Be specific and short. If it looks correct, say so."},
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
                if text:
                    out[path] = " ".join(text.split())
            except Exception as exc:
                out[path] = "(vision check failed: %s)" % str(exc)[:120]
        if out:
            try:
                with open(self._orch_path("shots-vision.json"), "w", encoding="utf-8") as fh:
                    json.dump({"shots": out, "model": vision.get("model"),
                               "url": vision.get("url"), "at": time.time()}, fh, indent=2)
            except OSError:
                pass
        return out

    @staticmethod
    def _builder_report_failed(result: dict) -> bool:
        """True when the builder step did not pass: nonzero exit, a FAIL/BLOCKED verdict
        on the report's first line, or a THRASHED trace."""
        try:
            if int(result.get("rc") or 0) != 0:
                return True
        except (TypeError, ValueError):
            return True
        report = str(result.get("report") or "").strip()
        trace = str(result.get("trace") or "").upper()
        if "VERDICT: THRASHED" in trace:
            return True
        first = ""
        for line in report.splitlines():
            if line.strip():
                first = line.strip().lstrip("*# ").upper()
                break
        if not first:
            return False
        # A plain PASS line is not a failure even when it quotes counts like "0 fail";
        # PASS/FAIL verdicts, FAIL/BLOCKED lines and "PASS: not yet" are failures.
        if first.startswith("PASS") and not first.startswith("PASS/FAIL"):
            return "NOT YET" in first
        if re.search(r"\b(FAIL|BLOCKED)\b", first) or "NOT YET" in first:
            return True
        if first.startswith("PASS/FAIL"):
            return True
        return "DONE" not in first

    def _result_turn(self, result: dict, shots: list[str], fail_streak: int = 0) -> str:
        report = str(result.get("report") or "").strip() or "(no report was written)"
        trace = str(result.get("trace") or "").strip() or "(no trace)"
        sid = str(result.get("session") or "") or "?"
        resumed = "resumed" if result.get("resumed") else "new session"
        # Apply savings: compact reports, dedup shots (once, here)
        _sav = load_savings(state_load())
        if _sav.get("compactReports"):
            report = compact_report_text(report)
        if _sav.get("selectiveShots"):
            _required = any(word in report.lower() for word in
                            ("screenshot", "visual", "canvas", "render"))
            _evidence = [path for path in shots if any(
                marker in report.lower() for marker in
                (os.path.basename(path).lower(), "screenshot", "visual", "evidence"))]
            shots = dedup_shots_for_director(
                shots, required_visual=_required, evidence_paths=_evidence)
        shot_lines = "\n".join("- " + p for p in shots) if shots else \
            "(this step wrote no screenshots)"
        described = self._describe_shots(shots)
        eyes = ""
        ask = ("open the shots with view_image before you accept it, name what is visibly wrong "
               "and where, then either accept and report to Leon or write the smallest next task "
               "file and run the builder again.")
        if described:
            eyes = ("\n\nVision model's read of this step's shots (use it if you cannot open "
                    "images yourself; the eyes gate counts it as a look):\n"
                    + "\n".join("- %s:\n  %s" % (os.path.basename(p), t) for p, t in described.items()))
            ask = ("compare the shots and the vision model's read before you accept; name what is "
                   "visibly wrong and where, then either accept and report to Leon or write the "
                   "smallest next task file and run the builder again. If you can open images "
                   "yourself, still open the shots.")
        ctx_line = format_worker_context(result)
        ctx_block = ("\n\n" + ctx_line) if ctx_line else ""
        notice = ""
        if fail_streak >= 2:
            notice = (
                "\n\n(Harness notice: this check has now failed %d builder steps in a row on "
                "this thread. Do NOT send another brief that caps the Worker at one "
                "correction or repeats the previous brief; that is the loop to avoid. Write "
                "ONE self-contained task that gives the exact failing command and output, "
                "tells the Worker to read the exact file and assertion, fix the cause and "
                "re-run the check in a loop of up to 3 fix-and-recheck cycles inside that "
                "same task until it passes (rewrite the file whole with write_file if an "
                "earlier edit damaged it). If it still fails after that, stop and report the "
                "blocker to Leon with the actual output instead of starting another step. "
                "Worker tools are only exec_command, write_stdin and write_file - never ask "
                "for read_exact, read_file, exec or apply_patch.)" % fail_streak)
        elif fail_streak == 1:
            notice = (
                "\n\n(Harness note: the step failed. In the next task give the Worker the "
                "exact failing command and output and let it fix and re-check until the "
                "check passes, up to 3 cycles in the same task. Worker tools are only "
                "exec_command, write_stdin and write_file - never ask for read_exact, "
                "read_file, exec or apply_patch.)")
        return (
            "Builder step finished (exit %s \u00b7 session %s \u00b7 %s \u00b7 task %s).%s\n\n"
            "Report:\n%s\n\nTrace:\n%s\n\nShots:\n%s%s\n\n"
            "This is the builder's answer to the step you started. If the step is visual, %s"
            % (result.get("rc"), sid, resumed, result.get("task") or "?", ctx_block,
               report, trace, shot_lines, eyes, ask) + notice)
    def start_job(self, brief: str, attachments=None, kind: str = "job",
                  thread_id: str | None = None, builder_terminal: bool = True,
                  gate_exempt: bool = False, gate_shots: list[str] | None = None) -> Job:
        brief = brief.strip()
        if not brief:
            raise ValueError("the brief is empty")
        with self.lock:
            busy = self._live_job() is not None
            job = Job(brief, self._clean_attachments(attachments), kind=kind,
                      thread_id=thread_id, builder_terminal=builder_terminal,
                      gate_exempt=gate_exempt, gate_shots=gate_shots)
            job.orch_dir = os.path.join(self._orch_path(), "jobs", job.id)
            self.job_seq += 1
            job.seq = self.job_seq
            self.known[job.id] = job
            if busy:
                # One builder at a time (the 3090 serialises anyway): this job waits its
                # turn and starts by itself when the running one finishes.
                job.status = "queued"
                self.pending.append(job)
                position = len(self.pending)
                queued = True
            else:
                self.job = job
                self.job_done.clear()
                self.worker_hidden = False   # a new run owns the builder column again
                position = 0
                queued = False
        HUB.publish({"type": "job", "job": job.public(),
                     "event": "queued" if queued else "start"})
        if queued:
            log(f"job {job.id} queued (#{position})")
            return job
        HUB.publish({"type": "report", "text": ""})
        threading.Thread(target=self._launch_job, args=(job,), daemon=True).start()
        return job

    def _live_job(self) -> Job | None:
        job = self.job
        return job if job and job.status in ("starting", "running", "stopping") else None

    def _next_queued(self) -> None:
        """The running job finished: start the one that has waited longest."""
        with self.lock:
            if self.pending:
                job = self.pending.pop(0)
                job.status = "starting"
                job.started = time.time()
                self.job = job
                self.job_done.clear()
                self.worker_hidden = False
            else:
                job = None
        if job is None:
            return
        HUB.publish({"type": "job", "job": job.public(), "event": "start",
                     "queued": len(self.pending)})
        HUB.publish({"type": "report", "text": ""})
        threading.Thread(target=self._launch_job, args=(job,), daemon=True).start()

    def _launch_job(self, job: Job) -> None:
        try:
            self.server.ensure()
            if job.kind == "resume" and job.thread_id:
                resume_params = {
                    "threadId": job.thread_id,
                    "cwd": self.workspace,
                }
                # Codex compaction drops custom developer instructions from the
                # replacement history, and a resumed thread keeps whatever it had.
                # Re-send them every resume so the director role survives compaction.
                instructions = self._director_instructions()
                if instructions:
                    resume_params["developerInstructions"] = instructions
                self.server.request("thread/resume", resume_params, timeout=120)
                self._compact_if_large(job)
            else:
                result = self.server.request("thread/start", self._thread_params(), timeout=120)
                thread = result.get("thread") or {}
                job.thread_id = thread.get("id") or job.thread_id
                # A new thread starts empty; the last thread's size must not trigger a
                # compaction of it on the first resume.
                self.thread_tokens = 0
                self.compacted_from = 0
            HUB.publish({"type": "job", "job": job.public(), "event": "thread"})
            self._write_orch_files(job)
            if job.status not in ("starting", "running"):
                return
            turn_params = {
                "threadId": job.thread_id,
                "input": self._input(job),
            }
            if self.profile_model:
                turn_params["model"] = self.profile_model
            if self.effort:
                turn_params["effort"] = self.effort
            # A compaction turn the harness just asked for can still be winding down on
            # the app-server when its turn/completed notification arrives here; a
            # turn/start in that gap is rejected with ActiveTurnNotSteerable { Compact }.
            # Wait it out rather than fail Leon's message (2026-12-15).
            deadline = time.time() + 20
            while True:
                try:
                    result = self.server.request("turn/start", turn_params, timeout=60)
                    break
                except RuntimeError as exc:
                    if "ActiveTurnNotSteerable" not in str(exc) or time.time() > deadline:
                        raise
                    time.sleep(0.4)
            turn = result.get("turn") or {}
            job.turn_id = job.turn_id or turn.get("id")
            with self.lock:
                if job.status in ("starting", "running"):
                    job.active_turn_id = job.turn_id
                    if job.status == "starting":
                        job.status = "running"
            self._save_run(job)
            HUB.publish({"type": "job", "job": job.public(), "event": "running"})
        except Exception as exc:
            self._finish(job, "error", str(exc))

    def _compact_if_large(self, job: Job) -> None:
        """Codex re-sends the whole thread on every tool call, so a long director thread is
        paid for once per call. Between turns, once the thread passes compact_at, ask Codex
        to compact it: it rewrites the model-visible history as a summary plus the recent
        items (thread/compact/start) and keeps the same thread id, so the goal, the open
        decisions and the last reports survive while the stale tool output does not. The
        full transcript stays in the rollout file either way."""
        size = self.thread_tokens
        if not self.compact_at or size < self.compact_at or size < self.compacted_from + 4000:
            return
        job.compacting = threading.Event()
        self.compacted_from = size
        self._publish_item(job, {"kind": "warning",
                                 "text": "thread at %s tokens: compacting it before this turn"
                                         % format(size, ",")})
        try:
            self.server.request("thread/compact/start", {"threadId": job.thread_id}, timeout=60)
        except Exception as exc:
            job.compacting = None
            log(f"compact failed, continuing with the full thread: {exc}")
            return
        done = job.compacting.wait(240)
        job.compacting = None
        if done:
            self.thread_tokens = 0
            log(f"compacted thread at {size:,} tokens")
        else:
            log(f"compaction of {size:,} tokens did not complete within 240s; going on")

    def _followup(self, thread_id: str | None, text: str) -> Job:
        if thread_id:
            return self.start_job(text, kind="resume", thread_id=thread_id)
        return self.start_job(text, kind="job")

    def steer(self, text: str, thread_id: str | None = None, mode: str = "auto",
              attachments=None) -> Job:
        """Queue into the active turn (Codex default), or interrupt and resend."""
        text = text.strip()
        if not text:
            raise ValueError("the steer text is empty")
        attachments = self._clean_attachments(attachments)
        with self.lock:
            job = self.job
            live = bool(job and job.status in ("starting", "running") and job.thread_id)
            tid = thread_id or (job.thread_id if job else None) or \
                (self.last_job.thread_id if self.last_job else None)
        if live and job.active_turn_id:
            if mode == "now":
                job.send_now = text
                HUB.publish({"type": "steer", "job_id": job.id, "steer": {
                    "id": uuid.uuid4().hex[:8], "text": text, "state": "interrupting"}})
                try:
                    self.server.request("turn/interrupt", {
                        "threadId": job.thread_id,
                        "turnId": job.active_turn_id,
                    }, timeout=30)
                except Exception as exc:
                    job.send_now = None
                    log(f"interrupt failed: {exc}")
                    raise
                self._steer_builder(text, job.thread_id)
                return job
            try:
                result = self.server.request("turn/steer", {
                    "threadId": job.thread_id,
                    "expectedTurnId": job.active_turn_id,
                    "input": [{"type": "text", "text": text}],
                }, timeout=60)
                rec = {"id": uuid.uuid4().hex[:8], "text": text, "state": "queued",
                       "turn_id": result.get("turnId") or job.active_turn_id}
                job.steers.append(rec)
                HUB.publish({"type": "steer", "job_id": job.id, "steer": rec})
                self._steer_builder(text, job.thread_id)
                return job
            except Exception as exc:
                log(f"turn/steer failed, falling back to a follow-up turn: {exc}")
                followup = self.start_job(text, attachments, kind="resume", thread_id=job.thread_id)
                self._steer_builder(text, job.thread_id)
                return followup
        followup = self.start_job(text, attachments, kind="resume", thread_id=tid) if tid else \
            self.start_job(text, attachments)
        if tid:
            self._steer_builder(text, tid)
        return followup

    def kill_builder(self) -> list[int]:
        """Kill the qwen-exec chain for the local builder. turn/interrupt only ends the
        director's turn; the cmd.exe -> codex -p hyperqwen children keep running."""
        if os.name != "nt":
            return []
        script = (
            "$p = Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -and "
            "($_.CommandLine -like '*qwen-exec*' -or $_.CommandLine -like '*hyperqwen*') "
            "-and $_.Name -notin @('powershell.exe','pwsh.exe') "
            "-and $_.ProcessId -ne " + str(os.getpid()) + " } | Select-Object -ExpandProperty ProcessId; "
            "$p | ForEach-Object { taskkill /PID $_ /T /F | Out-Null }; $p"
        )
        try:
            out = subprocess.run(["powershell", "-NoProfile", "-Command", script],
                                 capture_output=True, text=True, timeout=40)
            pids = [int(x) for x in (out.stdout or "").split() if x.strip().isdigit()]
        except Exception as exc:
            log(f"builder kill failed: {exc}")
            return []
        if pids:
            log(f"killed builder pids: {pids}")
        return pids

    def stop_job(self) -> bool:
        with self.lock:
            job = self.job
            live = bool(job and job.status in ("starting", "running"))
            if live:
                job.stop_requested = True
                job.status = "stopping"
        killed = self.kill_builder()
        with self.lock:
            dropped = [j.id for j in self.pending]
            self.pending.clear()
        if dropped:
            log(f"queue cleared: {dropped}")
            HUB.publish({"type": "queue", "cleared": dropped})
        if not live:
            return bool(killed) or bool(dropped)
        HUB.publish({"type": "job", "job": job.public(), "event": "stopping"})
        if job.thread_id and job.active_turn_id:
            try:
                self.server.request("turn/interrupt", {
                    "threadId": job.thread_id,
                    "turnId": job.active_turn_id,
                }, timeout=30)
            except Exception as exc:
                log(f"interrupt failed: {exc}")
                self._finish(job, "stopped", None, note="stopped")
        else:
            self._finish(job, "stopped", None, note="stopped")
        return True

    def new_session(self) -> dict:
        """Start fresh (/new): forget the last job and clear the builder column.

        The pane is fed by .orchestrator/builder.log, one file for every run, so
        forgetting the job alone still shows the old transcript (state falls back
        to no `started` and reads the file anyway). worker_hidden keeps the worker
        loop and /api/state blank until the next start_job() disarms it.
        """
        with self.lock:
            if self.job and self.job.status in ("starting", "running", "stopping"):
                raise RuntimeError("a turn is still running - stop it (or /stop) before /new")
            self.pending.clear()      # /new is a fresh sheet: nothing waits behind it
            self.last_job = None
            self.worker_hidden = True
            self.worker_sig = None
            self.worker_pos = 0
            self.worker_pending = ""
            self.report_sig = None
            self.builder_fail_streak = 0
            self.builder_fail_thread = ""
        HUB.publish({"type": "worker", "reset": True, "text": ""})
        HUB.publish({"type": "report", "text": ""})
        return {"ok": True}

    # -- notifications -----------------------------------------------------
    def on_notification(self, method: str, params: dict) -> None:
        tid = params.get("threadId")
        with self.lock:
            job = self.job
            if job and tid and job.thread_id and job.thread_id != tid:
                job = None
            if job is None and tid and self.last_job and self.last_job.thread_id == tid:
                job = self.last_job
        if job is None:
            return
        if method == "turn/started":
            if job.compacting is not None:
                # The app-server's own compaction turn, not the director's turn: it must
                # not become job.turn_id / active_turn_id or mark the job running yet.
                return
            turn = params.get("turn") or {}
            job.turn_id = turn.get("id") or job.turn_id
            job.active_turn_id = job.turn_id
            job.turn_started_at = time.time()
            job.started = job.started or time.time()
            with self.lock:
                if job.status == "starting":
                    job.status = "running"
            HUB.publish({"type": "job", "job": job.public(), "event": "running"})
        elif method == "item/started":
            self._on_item(job, params.get("item") or {}, done=False)
        elif method == "item/completed":
            item = params.get("item") or {}
            if item.get("type") == "agentMessage":
                content_tokens = params.get("contentTokenCount")
                started = item.get("startedAtMs")
                completed = item.get("completedAtMs")
                if content_tokens and started and completed and completed > started:
                    job.tps = round(content_tokens / ((completed - started) / 1000), 1)
            self._on_item(job, item, done=True)
        elif method == "item/agentMessage/delta":
            self._publish_item(job, {"kind": "message_delta",
                                     "id": params.get("itemId"),
                                     "text": params.get("delta") or ""}, record=False)
        elif method == "item/commandExecution/outputDelta":
            self._publish_item(job, {"kind": "command_delta",
                                     "id": params.get("itemId"),
                                     "text": params.get("delta") or ""}, record=False)
        elif method == "item/reasoning/textDelta" or method == "item/reasoning/summaryTextDelta":
            self._publish_item(job, {"kind": "reasoning_delta",
                                     "id": params.get("itemId"),
                                     "text": params.get("delta") or ""}, record=False)
        elif method == "thread/tokenUsage/updated":
            self._on_usage(job, params.get("tokenUsage") or {})
        elif method == "turn/completed":
            self._on_turn_completed(job, params.get("turn") or {})
        elif method == "error":
            msg = params.get("message") or json.dumps(params)[:2000]
            if "Model metadata for" not in str(msg):
                self._publish_item(job, {"kind": "error", "text": str(msg)})
        elif method == "warning":
            msg = params.get("message") or ""
            if msg and "Model metadata for" not in str(msg):
                self._publish_item(job, {"kind": "warning", "text": str(msg)}, record=False)

    def _on_usage(self, job: Job, token_usage: dict) -> None:
        last = token_usage.get("last") or token_usage.get("total") or {}
        job.usage = {
            "input_tokens": int(last.get("inputTokens") or 0),
            "cached_input_tokens": int(last.get("cachedInputTokens") or 0),
            "cache_write_input_tokens": int(last.get("cacheWriteInputTokens") or 0),
            "output_tokens": int(last.get("outputTokens") or 0),
            "reasoning_output_tokens": int(last.get("reasoningOutputTokens") or 0),
            "total_tokens": int(last.get("totalTokens") or 0),
        }
        win = token_usage.get("modelContextWindow")
        if win:
            job.context_window = int(win)
            self.context_window = int(win)
        if job.usage["input_tokens"] and job.compacting is None:
            # The last call's input is the thread size, so it is the number that sets the bill.
            self.thread_tokens = job.usage["input_tokens"]
        HUB.publish({"type": "job", "job": job.public(), "event": "usage"})

    def _on_turn_completed(self, job: Job, turn: dict) -> None:
        if job.compacting is not None:
            # A compaction turn, not the director finishing: never finish the job on it.
            job.active_turn_id = None
            job.compacting.set()
            return
        job.active_turn_id = None
        job.ended = time.time()
        duration_ms = turn.get("durationMs")
        if duration_ms and job.tps is None:
            seconds = max(0.05, duration_ms / 1000)
            out = (job.usage.get("output_tokens") or 0) + \
                  (job.usage.get("reasoning_output_tokens") or 0)
            if out and seconds < 900:
                job.tps = round(out / seconds, 1)
        status = turn.get("status")
        error = turn.get("error") or {}
        message = error.get("message") if isinstance(error, dict) else None
        send_now = job.send_now
        job.send_now = None
        if job.stop_requested:
            self._finish(job, "stopped", None, note="stopped")
        elif status == "failed":
            self._finish(job, "error", message or "turn failed")
        elif status == "interrupted":
            self._finish(job, "stopped", None, note="interrupted")
        else:
            # A turn that only STARTS a builder step cannot have seen its shots yet; the
            # gate runs on the result turn, which carries the step's shots.
            gate = None if (job.started_builder and not job.gate_shots) else self._eyes_gate(job)
            if gate:
                job.gate = gate
                HUB.publish({"type": "gate", "job_id": job.id, "gate": gate})
                log("gate %s: opened %d of %d shots%s"
                    % (job.id, len(gate["viewed"]), len(gate["shots"]),
                       " - bounced" if gate["bounced"] else ""))
                if gate["bounced"]:
                    self._finish(job, "gated", None, note="eyes gate: no view_image on this run's shots")
                    self._bounce_gate(job, gate)
                    return
            self._finish(job, "done", None)
        if send_now:
            try:
                self._followup(job.thread_id, send_now)
            except Exception as exc:
                log(f"send-now follow-up failed: {exc}")

    def _on_item(self, job: Job, item: dict, done: bool) -> None:
        itype = item.get("type")
        iid = item.get("id")
        if itype == "contextCompaction":
            # Codex compacted the thread between turns. It is not the director's answer.
            # Do NOT release _compact_if_large here: item/completed lands ~30 ms before
            # turn/completed, and a turn/start sent in that gap is rejected with
            # ActiveTurnNotSteerable { turn_kind: Compact } (Leon, 2026-12-15).
            return
        if itype == "userMessage":
            if not done:
                text = ""
                for part in item.get("content") or []:
                    if isinstance(part, dict):
                        text += str(part.get("text") or "")
                for rec in job.steers:
                    if rec["state"] == "queued" and text and rec["text"][:60] in text:
                        rec["state"] = "delivered"
                        HUB.publish({"type": "steer", "job_id": job.id, "steer": rec})
                        break
            return
        if itype == "agentMessage":
            if done:
                self._publish_item(job, {"kind": "message", "id": iid,
                                         "text": item.get("text") or ""})
            else:
                self._publish_item(job, {"kind": "message_start", "id": iid},
                                   record=False)
            return
        if itype == "reasoning":
            if done:
                parts = list(item.get("summary") or []) + list(item.get("content") or [])
                self._publish_item(job, {"kind": "reasoning", "id": iid,
                                         "text": "\n".join(str(p) for p in parts)})
            else:
                self._publish_item(job, {"kind": "reasoning_start", "id": iid},
                                   record=False)
            return
        if itype == "commandExecution":
            if "builder-run.cmd" in str(item.get("command") or "").lower():
                job.started_builder = True
            self._publish_item(job, {
                "kind": "command", "id": iid,
                "command": item.get("command") or "",
                "output": (item.get("aggregatedOutput") or "") if done else "",
                "exit_code": item.get("exitCode") if done else None,
                "status": item.get("status") if done else "in_progress",
                "duration_ms": item.get("durationMs"),
            })
            return
        if itype in ("imageGeneration", "imageView"):
            path = item.get("savedPath") if itype == "imageGeneration" else item.get("path")
            if path:
                ref = self._media_ref(path)
                if ref:
                    item = dict(item)
                    item["_rel"], item["_url"] = ref
                self._publish_media_path(path)
        self._publish_item(job, {"kind": "tool", "id": iid,
                                 "item_type": itype, "raw": item})

    def _publish_item(self, job: Job, item: dict, record: bool = True) -> None:
        HUB.publish({"type": "orch", "job_id": job.id, "item": item})
        if record:
            self._record(job, item)

    def _media_ref(self, path: str) -> tuple[str, str] | None:
        try:
            rel = os.path.relpath(os.path.abspath(path), os.path.realpath(self.workspace))
            if rel.startswith(".."):
                return None
            if not os.path.isfile(os.path.join(self.workspace, rel)):
                return None
        except (OSError, ValueError):
            return None
        # Serve through /local/, not /ws/: the /ws/ resolver refuses every path segment
        # starting with a dot, so every shot under .orchestrator/ was a broken image
        # (Leon, 2026-12-13: "sometimes showing broken images"). /local/ serves media
        # inside the workspace with an extension allowlist and no dot rule.
        url = "/local/" + quote(os.path.abspath(path).replace("\\", "/"), safe=":/")
        return rel.replace("\\", "/"), url

    def _publish_media_path(self, path: str) -> None:
        ref = self._media_ref(path)
        if not ref:
            return
        rel, url = ref
        try:
            mtime = os.stat(os.path.join(self.workspace, rel)).st_mtime
        except OSError:
            mtime = time.time()
        HUB.publish({"type": "media", "media": {"rel": rel, "url": url, "mtime": mtime}})

    def _record(self, job: Job, item: dict) -> None:
        if not item or item.get("kind") in ("message_delta", "command_delta",
                                            "reasoning_delta"):
            return
        try:
            folder = os.path.join(RUNS, job.id)
            os.makedirs(folder, exist_ok=True)
            with open(os.path.join(folder, "events.jsonl"), "a", encoding="utf-8") as fh:
                fh.write(json.dumps(item) + "\n")
        except OSError:
            pass

    def _save_run(self, job: Job) -> None:
        try:
            run_dir = os.path.join(RUNS, job.id)
            os.makedirs(run_dir, exist_ok=True)
            data = job.public()
            data["workspace"] = self.workspace
            data["profile"] = self.profile
            data["model"] = self.profile_model
            with open(os.path.join(run_dir, "run.json"), "w", encoding="utf-8") as fh:
                json.dump(data, fh, indent=2)
            brief_path = os.path.join(run_dir, "brief.md")
            if not os.path.exists(brief_path):
                with open(brief_path, "w", encoding="utf-8") as fh:
                    fh.write(job.brief + "\n")
        except OSError as exc:
            log(f"run save failed: {exc}")

    def _finish(self, job: Job, status: str, error: str | None,
                note: str | None = None) -> None:
        with self.lock:
            if job.status in ("done", "error", "stopped") and job.ended:
                return
            job.status = status
            job.ended = job.ended or time.time()
            job.error = error
            job.active_turn_id = None
            self.last_job = job
            self.job_done.set()
        self._save_run(job)
        HUB.publish({"type": "job", "job": job.public(), "event": "end", "note": note})
        log(f"job {job.id} {status}" + (f": {error}" if error else ""))
        threading.Thread(target=self._next_queued, daemon=True).start()

    # -- worker transcript -------------------------------------------------
    def worker_loop(self) -> None:
        while True:
            try:
                self._poll_worker()
            except Exception as exc:  # never let the watcher die
                log(f"worker poll error: {exc}")
            time.sleep(WORKER_POLL)

    def _poll_worker(self) -> None:
        ws = self.workspace
        job_now = self.job or self.last_job
        log_path, report_path = self._job_paths(job_now)

        # /new: the column stays blank until the next run starts (start_job clears it).
        if self.worker_hidden:
            if self.worker_sig is not None:
                self.worker_sig = None
                self.worker_pos = 0
                self.worker_pending = ""
                HUB.publish({"type": "worker", "reset": True, "text": ""})
            return

        # builder.log is one file for every run. A log last written before the
        # current run began belongs to another turn (and possibly another
        # project): show nothing until this run's builder writes (Leon 2026-12-13).
        # A resume is the SAME session (a steer or a follow-up), so its builder
        # transcript is kept: steering the director must not wipe the builder column.
        job = job_now
        started = float(getattr(job, "started", 0) or 0) if job else 0.0
        continuing = bool(job and job.kind == "resume")
        log_ok = os.path.exists(log_path)
        if log_ok and started and not continuing:
            try:
                log_ok = os.stat(log_path).st_mtime >= started - 2
            except OSError:
                log_ok = False
        if not log_ok:
            if self.worker_sig is not None:
                self.worker_sig = None
                self.worker_pos = 0
                self.worker_pending = ""
                HUB.publish({"type": "worker", "reset": True, "text": ""})
        else:
            st = os.stat(log_path)
            if self.worker_sig is None:
                self.worker_sig = True
                self.worker_mtime = st.st_mtime
                self.worker_dec = codecs.getincrementaldecoder("utf-8")("replace")
                self.worker_pending = ""
                with open(log_path, "rb") as fh:
                    size = os.fstat(fh.fileno()).st_size
                    fh.seek(max(0, size - TAIL_INITIAL))
                    data = fh.read()
                    self.worker_pos = size
                text = self.worker_dec.decode(data, final=True).lstrip("\ufffd")
                HUB.publish({"type": "worker", "reset": True,
                             "text": repair_mojibake(text)})
            elif st.st_size < self.worker_pos or st.st_mtime < self.worker_mtime - 1.0:
                self.worker_pos = 0
                self.worker_mtime = st.st_mtime
                self.worker_dec = codecs.getincrementaldecoder("utf-8")("replace")
                self.worker_pending = ""
                if continuing:
                    # The log rotated for a new step of the same session: show the file
                    # as it is now instead of blanking the column.
                    with open(log_path, "rb") as fh:
                        size = os.fstat(fh.fileno()).st_size
                        fh.seek(max(0, size - TAIL_INITIAL))
                        data = fh.read()
                        self.worker_pos = size
                    HUB.publish({"type": "worker", "reset": True,
                                 "text": repair_mojibake(self.worker_dec.decode(data, final=True))})
                else:
                    HUB.publish({"type": "worker", "reset": True, "text": ""})
            elif st.st_size > self.worker_pos:
                with open(log_path, "rb") as fh:
                    fh.seek(self.worker_pos)
                    data = fh.read(TAIL_CHUNK)
                    self.worker_pos = fh.tell()
                self.worker_mtime = st.st_mtime
                # Decode incrementally (a chunk may split a multi-byte character)
                # and only publish complete lines, so the client never renders half
                # a character or half a log entry.
                self.worker_pending += self.worker_dec.decode(data, final=False)
                complete = ""
                if "\n" in self.worker_pending:
                    complete, _, self.worker_pending = self.worker_pending.rpartition("\n")
                    complete += "\n"
                if complete:
                    HUB.publish({"type": "worker", "reset": False,
                                 "text": repair_mojibake(complete)})

        # Same freshness rule as the log, and the same exception for a resume: the last
        # step's report belongs to this session and stays until a new one lands.
        report_ok = os.path.exists(report_path)
        if report_ok and started and not continuing:
            try:
                report_ok = os.stat(report_path).st_mtime >= started - 2
            except OSError:
                report_ok = False
        active_started = float((self._builder_active() or {}).get("started") or 0)
        if report_ok and active_started:
            # A report written before the step now running belongs to the previous step:
            # hide the popup while the Worker is working again (Leon, 2026-12-15).
            try:
                report_ok = os.stat(report_path).st_mtime >= active_started - 1
            except OSError:
                report_ok = False
        if not report_ok:
            if self.report_sig is not None:
                self.report_sig = None
                HUB.publish({"type": "report", "text": ""})
        else:
            st = os.stat(report_path)
            sig = (st.st_mtime_ns, st.st_size)
            if sig != self.report_sig:
                self.report_sig = sig
                with open(report_path, "r", encoding="utf-8", errors="replace") as fh:
                    text = fh.read(16 * 1024)
                HUB.publish({"type": "report", "text": text, "mtime": st.st_mtime})

    # -- task briefs -------------------------------------------------------
    def brief_loop(self) -> None:
        while True:
            try:
                self._poll_briefs()
            except Exception as exc:
                log(f"brief poll error: {exc}")
            time.sleep(PREVIEW_POLL)

    def _poll_briefs(self) -> None:
        folder = os.path.join(self.workspace, ".orchestrator")
        if not os.path.isdir(folder):
            return
        names = sorted(
            (n for n in os.listdir(folder)
             if re.match(r"^task-.*\.md$", n, re.IGNORECASE)),
            key=lambda n: os.stat(os.path.join(folder, n)).st_mtime,
        )
        for name in names:
            path = os.path.join(folder, name)
            try:
                st = os.stat(path)
            except OSError:
                continue
            sig = st.st_mtime_ns
            if self.brief_sig.get(name) == sig:
                continue
            self.brief_sig[name] = sig
            try:
                with open(path, "r", encoding="utf-8", errors="replace") as fh:
                    text = fh.read(12 * 1024)
            except OSError:
                continue
            HUB.publish({"type": "brief", "name": name, "text": text,
                         "mtime": st.st_mtime})

    # -- preview -----------------------------------------------------------
    def preview_loop(self) -> None:
        while True:
            try:
                self._poll_preview()
            except Exception as exc:
                log(f"preview poll error: {exc}")
            time.sleep(PREVIEW_POLL)

    def _read_override(self) -> dict | None:
        path = os.path.join(self.workspace, ".orchestrator", "preview.json")
        try:
            st = os.stat(path)
        except OSError:
            if self.preview_override is not None:
                self.preview_override = None
                self.preview_override_mtime = 0.0
            return None
        if st.st_mtime_ns == self.preview_override_mtime:
            return self.preview_override
        self.preview_override_mtime = st.st_mtime_ns
        self.preview_override = None
        try:
            with open(path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            if isinstance(data, dict):
                if data.get("url"):
                    self.preview_override = {"kind": "url",
                                             "url": str(data["url"]).strip()}
                elif data.get("file"):
                    target = resolve_in(self.workspace, str(data["file"]).strip())
                    if target and os.path.isfile(target):
                        rel = os.path.relpath(target, self.workspace)
                        self.preview_override = {"kind": "file", "rel": rel}
        except (OSError, ValueError) as exc:
            log(f"bad preview.json: {exc}")
        return self.preview_override

    def _job_started(self) -> float:
        job = self.job or self.last_job
        return float(getattr(job, "started", 0) or 0) if job else 0.0

    def _job_shot(self, started: float) -> dict | None:
        """The newest screenshot the builder wrote for this job: its own folder first,
        then the shared .orchestrator/shots (where older and hand-added shots live)."""
        job = self.job or self.last_job
        dirs = [self._orch_path("shots")]
        if job is not None and job.orch_dir:
            dirs.insert(0, os.path.join(job.orch_dir, "shots"))
            dirs.insert(0, job.orch_dir)
        now = time.time()
        best: tuple[float, str] | None = None
        for shots_dir in dirs:
            try:
                names = os.listdir(shots_dir)
            except OSError:
                continue
            for name in names:
                if not name.lower().endswith(IMAGE_EXTS):
                    continue
                path = os.path.join(shots_dir, name)
                try:
                    mtime = os.stat(path).st_mtime
                except OSError:
                    continue
                if started and mtime < started - 2:
                    continue
                if not started and now - mtime > 1800:
                    continue
                if best is None or mtime > best[0]:
                    best = (mtime, name)
            if best is not None:
                break      # the job's own folder wins outright
        if best is None:
            return None
        path = os.path.join(shots_dir, best[1])
        rel = os.path.relpath(path, self.workspace)
        # /ws/ refuses any path segment starting with a dot and every shot lives under
        # .orchestrator, so a shot preview must go through /local/ (same rule as _media_ref).
        url = "/local/" + quote(os.path.abspath(path).replace("\\", "/"), safe=":/")
        return {"kind": "file", "rel": rel, "url": url, "label": rel,
                "mtime": best[0], "source": "shots"}

    def _poll_preview(self) -> None:
        ws = self.workspace
        override = self._read_override()
        candidate: dict | None = None
        if override:
            if override["kind"] == "url":
                candidate = {
                    "kind": "url",
                    "url": override["url"],
                    "label": override["url"],
                    "mtime": self.preview_override_mtime / 1e9,
                    "source": "agent",
                }
            else:
                path = os.path.join(ws, override["rel"])
                try:
                    mtime = os.stat(path).st_mtime
                except OSError:
                    mtime = 0.0
                candidate = {
                    "kind": "file",
                    "rel": override["rel"],
                    "url": rel_url(override["rel"]),
                    "label": override["rel"],
                    "mtime": mtime,
                    "source": "agent",
                }
        else:
            started = self._job_started()
            if not started:
                # No job has run since this process started: never invent a preview from
                # the newest .html in the workspace - that is how an old lava lamp or an
                # unrelated ship kept appearing (Leon 2026-12-14). The pane waits.
                return
            files = scan_html(ws)
            if started:
                # Only a page this job actually wrote counts while it runs: the newest
                # .html in a big workspace is usually an unrelated old project (Leon,
                # 2026-12-13: "showing old projects ... like lava lamps").
                fresh = [f for f in files if f[0] >= started - 2]
                if fresh:
                    mtime, rel = fresh[0]
                    candidate = {
                        "kind": "file",
                        "rel": rel,
                        "url": rel_url(rel),
                        "label": rel,
                        "mtime": mtime,
                        "source": "auto",
                    }
            if candidate is None:
                # A 3D/asset job writes no page. What the run is judged on is its shots.
                candidate = self._job_shot(started)
            # No "newest page in the workspace" fallback on purpose: it previewed
            # unrelated projects while a job ran (Leon 2026-12-14).

        if candidate is None:
            return
        previous = self.preview
        created = previous is None or previous.get("url") != candidate.get("url")
        if previous is not None and not created:
            if abs(float(previous.get("mtime") or 0) - float(candidate.get("mtime") or 0)) < 0.001:
                return
        self.preview = candidate
        HUB.publish({"type": "preview", "preview": candidate, "created": created})

    # -- media + metrics ---------------------------------------------------
    def media_loop(self) -> None:
        while True:
            try:
                self._poll_media()
            except Exception as exc:
                log(f"media poll error: {exc}")
            time.sleep(2.0)

    def _poll_media(self) -> None:
        files = scan_files(self.workspace, IMAGE_EXTS, limit=5000, budget=1.2)
        current = {rel: mtime for mtime, rel in files}
        if not self.media_ready:
            self.media_seen = current
            self.media_ready = True
            return
        now = time.time()
        fresh = [
            {"rel": rel, "url": rel_url(rel), "mtime": mtime}
            for rel, mtime in current.items()
            if mtime > self.media_seen.get(rel, 0) + 0.001 and now - mtime < 900
        ]
        self.media_seen = current
        fresh.sort(key=lambda m: m["mtime"], reverse=True)
        for item in fresh[:6]:
            HUB.publish({"type": "media", "media": item})

    # -- ChatGPT plan usage ------------------------------------------------
    def limits_loop(self) -> None:
        while True:
            try:
                self._poll_limits()
            except Exception as exc:  # never let the poller die
                log(f"limits poll error: {exc}")
            time.sleep(60)

    def _poll_limits(self) -> None:
        """5-hour and weekly ChatGPT plan usage, straight from the app server."""
        try:
            self.server.ensure()
            data = self.native("account/rateLimits/read", {})
        except Exception as exc:
            log(f"rate limits unavailable: {exc}")
            return
        rl = (data or {}).get("rateLimits") or {}
        prim = rl.get("primary") or {}
        sec = rl.get("secondary") or {}
        snap = {
            "plan": rl.get("planType"),
            "primaryUsed": prim.get("usedPercent"),
            "primaryMins": prim.get("windowDurationMins"),
            "primaryResets": prim.get("resetsAt"),
            "secondaryUsed": sec.get("usedPercent"),
            "secondaryMins": sec.get("windowDurationMins"),
            "secondaryResets": sec.get("resetsAt"),
            "reached": rl.get("rateLimitReachedType"),
        }
        if snap != self.limits:
            self.limits = snap
            HUB.publish({"type": "limits", "limits": snap})

    def metrics_loop(self) -> None:
        last_gen = None
        last_prompt = None
        last_at = 0.0
        samples = []          # (time, generation_tokens_total) over the last few seconds
        while True:
            ok = False
            err = None
            gen = prompt = running = None
            try:
                req = urllib.request.Request(self.metrics_url,
                                             headers={"User-Agent": "orca-harness"})
                with urllib.request.urlopen(req, timeout=2.5) as resp:
                    body = resp.read().decode("utf-8", "replace")
                ok = True
            except Exception as exc:  # endpoint down is normal (PC off)
                body = ""
                err = str(exc)
            if ok:
                gen = 0.0
                prompt = 0.0
                for ln in body.splitlines():
                    if ln.startswith("#"):
                        continue
                    m = re.match(r"^vllm:generation_tokens_total(?:\{[^}]*\})?\s+([\d.eE+]+)", ln)
                    if m:
                        gen += float(m.group(1))
                        continue
                    m = re.match(r"^vllm:prompt_tokens_total(?:\{[^}]*\})?\s+([\d.eE+]+)", ln)
                    if m:
                        prompt += float(m.group(1))
                        continue
                    m = re.match(r"^vllm:num_requests_running(?:\{[^}]*\})?\s+([\d.eE+]+)", ln)
                    if m:
                        running = float(m.group(1))
            now = time.time()
            tps = None
            idle = None
            if ok:
                if last_gen is not None:
                    samples.append((now, gen))
                    while len(samples) > 2 and now - samples[0][0] > 6.0:
                        samples.pop(0)
                    t0, g0 = samples[0]
                    dt = now - t0
                    if dt >= 1.0:
                        tps = max(0.0, (gen - g0) / dt)
                    elif running and running > 0 and last_at and now > last_at:
                        tps = max(0.0, (gen - last_gen) / (now - last_at))
                # Idle = nothing generated in the window. vLLM's num_requests_running reads 0
                # even mid-generation on this build, so the token window is the honest signal.
                # "working" = a job is running but no tokens are moving: the builder is inside a
                # shell command (prefill counters only land when the request completes).
                busy = bool(self.job and self.job.status in ("starting", "running"))
                working = busy and (tps is None or tps <= 0.5)
                idle = not busy and (tps is None or tps <= 0.5)
                last_gen, last_prompt, last_at = gen, prompt, now
            self.metrics = {
                "ok": ok,
                "tps": round(tps, 1) if ok and tps is not None else None,
                "idle": bool(idle),
                "working": bool(working),
                "prompt_tps": None,
                "running": running,
                "source": self.metrics_url,
                "at": now,
                "error": err if not ok else None,
            }
            HUB.publish({"type": "metrics", "metrics": self.metrics})
            time.sleep(1.0)

    # -- history -----------------------------------------------------------
    def list_jobs(self, limit: int = 60) -> list[dict]:
        out: list[dict] = []
        try:
            names = sorted(os.listdir(RUNS), reverse=True)
        except OSError:
            return out
        for name in names[:limit]:
            folder = os.path.join(RUNS, name)
            if not os.path.isdir(folder):
                continue
            meta = None
            try:
                with open(os.path.join(folder, "run.json"), "r", encoding="utf-8") as fh:
                    meta = json.load(fh)
            except (OSError, ValueError):
                pass
            if not isinstance(meta, dict):
                meta = {"id": name}
                try:
                    with open(os.path.join(folder, "brief.md"), "r", encoding="utf-8") as fh:
                        meta["brief"] = fh.read(2000)
                except OSError:
                    meta["brief"] = ""
                try:
                    meta["started"] = os.path.getmtime(folder)
                except OSError:
                    pass
            meta["id"] = name
            out.append(meta)
        return out

    def job_detail(self, job_id: str) -> dict | None:
        if not re.match(r"^[A-Za-z0-9._-]+$", job_id or ""):
            return None
        folder = os.path.join(RUNS, job_id)
        if not os.path.isdir(folder):
            return None
        meta = {"id": job_id}
        try:
            with open(os.path.join(folder, "run.json"), "r", encoding="utf-8") as fh:
                loaded = json.load(fh)
            if isinstance(loaded, dict):
                meta.update(loaded)
        except (OSError, ValueError):
            pass
        try:
            with open(os.path.join(folder, "brief.md"), "r", encoding="utf-8") as fh:
                meta["brief"] = fh.read().strip()
        except OSError:
            pass
        events: list[dict] = []
        try:
            with open(os.path.join(folder, "events.jsonl"), "r", encoding="utf-8",
                      errors="replace") as fh:
                for line in fh:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        obj = json.loads(line)
                    except ValueError:
                        continue
                    if isinstance(obj, dict) and obj.get("kind"):
                        events.append(obj)
                    else:
                        events.extend(parse_codex_line(line)["items"])
        except OSError:
            pass
        return {"job": meta, "events": events}

    # -- native Codex surface ----------------------------------------------
    def _panel_thread(self) -> str:
        with self.lock:
            tid = getattr(self, "_panel_thread_id", None)
            if tid:
                return tid
        self.server.ensure()
        result = self.server.request("thread/start", self._thread_params(), timeout=120)
        tid = (result.get("thread") or {}).get("id")
        with self.lock:
            self._panel_thread_id = tid
        return tid

    def native(self, method: str, params: dict, timeout: float = 90) -> dict:
        self.server.ensure()
        return self.server.request(method, params, timeout=timeout)

    def native_account(self) -> dict:
        account = self.native("account/read", {"refreshToken": False})
        limits = None
        try:
            limits = self.native("account/rateLimits/read", {})
        except Exception as exc:
            log(f"rate limits unavailable: {exc}")
        return {"account": account, "rateLimits": limits}

    def cached_models(self) -> list[dict]:
        """The Codex model cache on disk, so Settings still lists agents when
        the app server cannot answer (or has not started yet)."""
        items: list[dict] = []
        path = os.path.join(self.codex_home, MODELS_CACHE)
        try:
            with open(path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            for m in data.get("models") or []:
                slug = m.get("slug") or m.get("id")
                if not slug or (m.get("visibility") or "list") == "hide":
                    continue
                items.append({
                    "id": str(slug),
                    "displayName": m.get("display_name") or m.get("displayName") or str(slug),
                    "description": m.get("description") or "",
                    "provider": m.get("provider") or "openai",
                })
        except (OSError, ValueError):
            pass
        return items

    def native_models(self) -> dict:
        try:
            data = self.native("model/list", {"limit": 60, "includeHidden": False})
            source = "app-server"
        except Exception as exc:
            log(f"model list unavailable, using the cache: {exc}")
            data = {"data": self.cached_models()}
            source = "cache"
        items = []
        for model in list_payload(data):
            items.append({
                "id": model.get("id"),
                "displayName": model.get("displayName") or model.get("id"),
                "description": model.get("description") or "",
                "defaultReasoningEffort": model.get("defaultReasoningEffort"),
                "provider": model.get("modelProvider") or model.get("provider"),
            })
        if self.profile_model and not any(m["id"] == self.profile_model for m in items):
            items.insert(0, {"id": self.profile_model,
                             "displayName": self.profile_model,
                             "description": "the model this director is using now",
                             "provider": "current"})
        return {"data": items, "source": source, "nextCursor": data.get("nextCursor")}

    def local_models(self, urls: list[str], network: bool = False) -> dict:
        """Detect local model servers and what they serve.

        Pure URLs (the old behaviour) are probed as typed; no URLs means a real scan:
        known ports, ports a model-server process owns, and - when asked - the tailnet
        and LAN. The builder's saved choice is included even if it is offline."""
        typed = [str(u).strip() for u in (urls or []) if str(u).strip()]
        if typed:
            with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
                servers = list(pool.map(lambda u: probe_endpoint(u, "", "typed", 2.5), typed[:8]))
            return {"servers": [s for s in servers], "selected": builder_choice() or None,
                    "scanned": {"pc": len(typed), "tailnet": 0, "lan": 0}, "seconds": 0}
        return scan_servers(network=network)

    def native_skills(self) -> dict:
        data = self.native("skills/list", {"cwds": [self.workspace], "forceReload": True})
        out = []
        seen = set()
        for entry in list_payload(data):
            for skill in entry.get("skills") or []:
                key = skill.get("path") or skill.get("name")
                if key in seen:
                    continue
                seen.add(key)
                out.append({
                    "name": skill.get("name"),
                    "description": skill.get("description") or "",
                    "path": skill.get("path"),
                    "enabled": bool(skill.get("enabled")),
                    "scope": skill.get("scope"),
                    "shortDescription": skill.get("shortDescription"),
                })
        out.sort(key=lambda s: (not s["enabled"], (s["name"] or "").lower()))
        return {"skills": out}

    def native_skill_toggle(self, name: str | None, path: str | None,
                            enabled: bool) -> dict:
        params: dict = {"enabled": bool(enabled), "name": name, "path": path or None}
        return self.native("skills/config/write", params)

    def native_skill_save(self, name: str, description: str, body: str) -> dict:
        name = (name or "").strip()
        if not name:
            raise ValueError("a skill needs a name")
        slug = re.sub(r"[^a-z0-9-]+", "-", name.lower()).strip("-")
        if not slug:
            raise ValueError("the name has no usable characters")
        folder = os.path.join(self.codex_home, "skills", slug)
        target = os.path.join(folder, "SKILL.md")
        if os.path.exists(target):
            raise ValueError(f"that skill already exists: {target}")
        os.makedirs(folder, exist_ok=False)
        desc = " ".join(description.strip().split())
        text = ("---\n"
                f"name: {slug}\n"
                f"description: {desc}\n"
                "---\n\n"
                f"{body.strip()}\n")
        with open(target, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        try:
            self.native("skills/list", {"cwds": [self.workspace], "forceReload": True})
        except Exception as exc:
            log(f"skills reload after save failed: {exc}")
        return {"path": target, "name": slug}

    def native_mcp(self) -> dict:
        tid = self._panel_thread()
        data = self.native("mcpServerStatus/list", {
            "threadId": tid, "detail": "full", "limit": 100,
        }, timeout=120)
        servers = []
        for server in list_payload(data):
            tools = []
            for tool_name, tool in (server.get("tools") or {}).items():
                tools.append({
                    "name": tool.get("name") or tool_name,
                    "description": tool.get("description") or "",
                    "inputSchema": tool.get("inputSchema") or tool.get("input_schema"),
                })
            tools.sort(key=lambda t: t["name"])
            servers.append({
                "name": server.get("name"),
                "runtimeStatus": server.get("runtimeStatus"),
                "authStatus": server.get("authStatus"),
                "tools": tools,
                "toolsError": server.get("toolsError"),
            })
        servers.sort(key=lambda s: s["name"] or "")
        return {"threadId": tid, "servers": servers}

    def native_mcp_call(self, server: str, tool: str, arguments) -> dict:
        tid = self._panel_thread()
        return self.native("mcpServer/tool/call", {
            "threadId": tid, "server": server, "tool": tool,
            "arguments": arguments if arguments is not None else {},
        }, timeout=300)

    def native_threads(self) -> dict:
        data = self.native("thread/list", {"limit": 40}, timeout=60)
        threads = []
        for thread in list_payload(data):
            status = thread.get("status")
            threads.append({
                "id": thread.get("id"),
                "name": thread.get("name"),
                "preview": thread.get("preview") or "",
                "cwd": thread.get("cwd"),
                "model": thread.get("model"),
                "updatedAt": thread.get("updatedAt"),
                "createdAt": thread.get("createdAt"),
                "status": status.get("type") if isinstance(status, dict) else status,
                "archived": bool(thread.get("archived")),
            })
        return {"threads": threads}

    def native_thread_read(self, thread_id: str) -> dict:
        if not re.match(r"^[A-Za-z0-9._-]+$", thread_id or ""):
            raise ValueError("bad thread id")
        data = self.native("thread/read", {"threadId": thread_id,
                                           "includeTurns": True}, timeout=120)
        thread = data.get("thread") or {}
        events = []
        for turn in thread.get("turns") or []:
            for item in turn.get("items") or []:
                events.append(thread_item_to_ui(item))
        return {"thread": {
            "id": thread.get("id"), "name": thread.get("name"),
            "preview": thread.get("preview") or "", "cwd": thread.get("cwd"),
            "model": thread.get("model"), "updatedAt": thread.get("updatedAt"),
        }, "events": events}

    def native_compact(self, thread_id: str | None) -> dict:
        with self.lock:
            tid = thread_id or (self.job.thread_id if self.job else None) or \
                (self.last_job.thread_id if self.last_job else None)
        if not tid:
            raise ValueError("no thread to compact yet")
        return self.native("thread/compact/start", {"threadId": tid}, timeout=120)

    # -- state -------------------------------------------------------------
    def _read_recent_runs(self, limit: int = 6) -> list[dict]:
        """The last few finished jobs, from disk, so the worker tabs survive a restart.
        Read once at start and kept up to date on _finish; /api/state is polled often."""
        out = []
        try:
            names = sorted((n for n in os.listdir(RUNS)
                            if re.fullmatch(r"[0-9]{8}-[0-9]{6}-[0-9a-f]{6}", n)),
                           reverse=True)
        except OSError:
            return out
        for name in names:
            try:
                with open(os.path.join(RUNS, name, "run.json"), "r", encoding="utf-8") as fh:
                    data = json.load(fh)
            except (OSError, ValueError):
                continue
            if not isinstance(data, dict) or data.get("status") not in ("done", "error", "stopped"):
                continue
            out.append({"id": data.get("id") or name,
                        "label": data.get("label") or " ".join((data.get("brief") or "").split())[:44],
                        "seq": int(data.get("seq") or 0),
                        "thread_id": data.get("thread_id"),
                        "status": data.get("status"), "queued": 0,
                        "started": data.get("started") or 0})
            if len(out) >= limit:
                break
        return out

    def job_view(self, job_id: str) -> dict | None:
        """One job's column, read-only: its record plus the builder log tail and report,
        taken from its own folder. Used by the worker tabs to show an older job."""
        if not job_id or not re.fullmatch(r"[0-9]{8}-[0-9]{6}-[0-9a-f]{6}", job_id):
            return None
        job = self.known.get(job_id)
        info = job.public() if job is not None else None
        if info is None:
            try:
                with open(os.path.join(RUNS, job_id, "run.json"), "r", encoding="utf-8") as fh:
                    info = json.load(fh)
            except (OSError, ValueError):
                return None
        log_path = os.path.join(info.get("orch_dir") or self._orch_path(), "builder.log")
        if not os.path.exists(log_path):
            log_path = self._orch_path("builder.log")
        text = ""
        try:
            with open(log_path, "rb") as fh:
                size = os.fstat(fh.fileno()).st_size
                fh.seek(max(0, size - TAIL_INITIAL))
                text = repair_mojibake(fh.read().decode("utf-8", "replace"))
        except OSError:
            pass
        report_path = os.path.join(info.get("orch_dir") or self._orch_path(),
                                   "builder-report.md")
        report = None
        try:
            with open(report_path, "r", encoding="utf-8", errors="replace") as fh:
                report = fh.read(16 * 1024)
        except OSError:
            pass
        return {"job": info, "worker": {"text": text}, "report": report,
                "live": bool(job is not None and self.job is job)}

    def job_list(self) -> list[dict]:
        """What the worker tabs show: the running job, the queue, then this session's
        finished jobs newest first (a tab each, so an older column stays reachable).
        Every row carries thread_id - the client keeps the tabs to one director session."""
        live = self.job if self._live_job() else None
        out = []
        if live:
            out.append({"id": live.id, "label": live.label, "seq": live.seq,
                        "thread_id": live.thread_id, "status": live.status,
                        "queued": 0, "started": live.started})
        for i, job in enumerate(self.pending, start=1):
            out.append({"id": job.id, "label": job.label, "seq": job.seq,
                        "thread_id": job.thread_id, "status": "queued",
                        "queued": i, "started": job.started})
        done = [j for j in self.known.values()
                if j.status in ("done", "error", "stopped") and j is not live]
        done.sort(key=lambda j: j.ended or j.started, reverse=True)
        seen = set()
        for job in done[:8]:
            seen.add(job.id)
            if out and out[0]["id"] == job.id:
                continue
            out.append({"id": job.id, "label": job.label, "seq": job.seq,
                        "thread_id": job.thread_id, "status": job.status,
                        "queued": 0, "started": job.started})
        for row in self.recent:            # jobs from before this process started
            if row["id"] in seen:
                continue
            out.append(row)
        return out

    def state(self) -> dict:
        ws = self.workspace
        # The page polls this every second, so it is also a second driver for delivery: if
        # the builder thread ever stalls, a finished step still reaches the director.
        if time.time() - getattr(self, "_last_result_kick", 0) > 3:
            self._last_result_kick = time.time()
            self._kick_result_poll()
        job = self.job or self.last_job
        started = float(getattr(job, "started", 0) or 0) if job else 0.0
        continuing = bool(job and job.kind == "resume")
        worker_path, report_path = self._job_paths(job)
        # The builder's step belongs to the job that launched it, which is not always the
        # job on screen (a new brief or a steer can start a job while a step is still
        # running). Follow the ACTIVE step, or the column sits empty while the tab works.
        follow_step = False
        active_started = 0.0
        try:
            with open(self._orch_path("builder-active.json"), "r", encoding="utf-8") as fh:
                active_info = json.load(fh) or {}
            step_job = str(active_info.get("job") or "")
            active_started = float(active_info.get("started") or 0)
        except (OSError, ValueError, TypeError, AttributeError):
            step_job = ""
        if step_job:
            step_dir = os.path.join(self._orch_path("jobs"), step_job)
            step_log = os.path.join(step_dir, "builder.log")
            if os.path.exists(step_log):
                worker_path, follow_step = step_log, True
            step_report = os.path.join(step_dir, "builder-report.md")
            if os.path.exists(step_report):
                report_path = step_report
        if not follow_step:
            # No step is running: keep the LAST step's transcript visible (it is what Leon
            # just watched) instead of blanking the column the moment it finishes. The flat
            # pointer is only trusted while it is recent; hours-old text is not "live".
            try:
                last_path = self._orch_path("builder-last-task.json")
                with open(last_path, "r", encoding="utf-8") as fh:
                    last_job = str((json.load(fh) or {}).get("job") or "")
                if time.time() - os.path.getmtime(last_path) < 7200:
                    step_dir = os.path.join(self._orch_path("jobs"), last_job)
                    step_log = os.path.join(step_dir, "builder.log")
                    if last_job and os.path.exists(step_log):
                        worker_path, follow_step = step_log, True
                    step_report = os.path.join(step_dir, "builder-report.md")
                    if last_job and os.path.exists(step_report):
                        report_path = step_report
            except (OSError, ValueError):
                pass
        worker_text = ""
        if not self.worker_hidden and os.path.exists(worker_path):
            try:
                # An older log is the previous turn's (possibly another project's) -
                # except on a resume, where it is this session's own transcript. With no job
                # at all there is nothing to show: an hours-old flat log is not "live".
                if continuing or follow_step or (started and os.stat(worker_path).st_mtime >= started - 2):
                    with open(worker_path, "rb") as fh:
                        size = os.fstat(fh.fileno()).st_size
                        fh.seek(max(0, size - TAIL_INITIAL))
                        worker_text = repair_mojibake(fh.read().decode("utf-8", "replace"))
            except OSError:
                pass
        report = None
        if not self.worker_hidden and os.path.exists(report_path):
            try:
                fresh = continuing or not started or \
                    os.stat(report_path).st_mtime >= started - 2
                if fresh and active_started:
                    # The Worker is on a newer step now: the last step's report popup
                    # stays hidden until THIS step writes its own (Leon, 2026-12-15).
                    fresh = os.stat(report_path).st_mtime >= active_started - 1
                if fresh:
                    with open(report_path, "r", encoding="utf-8", errors="replace") as fh:
                        report = fh.read(16 * 1024)
            except OSError:
                pass
        job_window = (job.context_window if job and job.context_window
                      else self.context_window)
        return {
            "workspace": ws,
            "profile": self.profile,
            "model": self.profile_model,
            "workflow": public_workflow(active_workflow(state=state_load())),
            "context_window": job_window,
            "metrics": self.metrics,
            "limits": self.limits,
            "job": job.public() if job else None,
            "running": bool(self.job and self.job.status in ("starting", "running", "stopping")),
            "jobs": self.job_list(),
            "preview": self.preview,
            "worker": {"text": worker_text},
            "report": report,
            "html_files": [rel for _, rel in scan_html(ws)[:200]],
            "images": [rel for _, rel in scan_files(ws, IMAGE_EXTS, limit=500, budget=0.6)[:120]],
        }


import mimo_tts


MIMO_SETTINGS = mimo_tts.MiMoSettings()

APP: App | None = None


# ------------------------------------------------------------ GPU render farm
# The 3090 box (DESKTOP-K2J3L9M, 100.103.49.100) holds the RTX 5080 (ComfyUI on
# :8188) and the RTX 3090 (bench ComfyUI on :8190). One click makes sure both
# servers run on the box and both SSH tunnels exist here, so a job never has to
# wrestle with ssh/tailscale first. SSH is user@100.103.49.100 with the key
# ~/.ssh/mira_gpu_ed25519 (ssh alias `gpu-3090`); never `leonfresh@`.
FARM_HOST = "100.103.49.100"
FARM_USER = "user"
FARM_KEY = os.path.join(os.path.expanduser("~"), ".ssh", "mira_gpu_ed25519")
FARM_PORTS = ((8188, "5080"), (8190, "3090"))
_FARM_LOCK = threading.Lock()
_FARM_TUNNELS: list = []
_FARM_STATE = {"starting": False}


def _win_creationflags() -> int:
    return subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0


def _ssh_cmd(remote: str) -> list:
    return ["ssh", "-i", FARM_KEY, "-o", "IdentitiesOnly=yes", "-o", "BatchMode=yes",
            "-o", "StrictHostKeyChecking=accept-new", "-o", "ConnectTimeout=8",
            "%s@%s" % (FARM_USER, FARM_HOST), remote]


def _farm_probe(port: int, timeout: float = 4.0) -> dict:
    """Ask the local tunnel (127.0.0.1:<port>) which GPU its ComfyUI reports."""
    url = "http://127.0.0.1:%d/system_stats" % port
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8", "replace"))
        names = [str(d.get("name") or "") for d in (data.get("devices") or [])]
        return {"up": True, "devices": names}
    except Exception as exc:
        return {"up": False, "devices": [], "error": str(exc)[:160]}


def farm_status() -> dict:
    gpus = []
    for port, label in FARM_PORTS:
        st = _farm_probe(port)
        st.update({"port": port, "label": label,
                   "match": any(label in n for n in st["devices"])})
        gpus.append(st)
    return {"ok": all(g["up"] and g["match"] for g in gpus), "gpus": gpus}


def farm_enabled() -> bool:
    """Settings > GPU farm: start both ComfyUIs (and their tunnels) on launch."""
    st = state_load()
    farm = st.get("farm") if isinstance(st.get("farm"), dict) else {}
    return bool(farm.get("enabled"))


def farm_payload() -> dict:
    out = farm_status()
    out["enabled"] = farm_enabled()
    out["starting"] = bool(_FARM_STATE.get("starting"))
    return out


def _port_open(port: int) -> bool:
    sock = socket.socket()
    sock.settimeout(0.8)
    try:
        sock.connect(("127.0.0.1", port))
        return True
    except OSError:
        return False
    finally:
        sock.close()


def _farm_ensure_tunnel(port: int) -> None:
    if _port_open(port):
        return
    proc = subprocess.Popen(
        ["ssh", "-N", "-L", "%d:127.0.0.1:%d" % (port, port), "-i", FARM_KEY,
         "-o", "IdentitiesOnly=yes", "-o", "BatchMode=yes", "-o", "ExitOnForwardFailure=yes",
         "-o", "ServerAliveInterval=30", "-o", "ServerAliveCountMax=3",
         "%s@%s" % (FARM_USER, FARM_HOST)],
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        creationflags=_win_creationflags(), close_fds=True)
    _FARM_TUNNELS.append(proc)


def _farm_ssh_powershell(script: str, timeout: float) -> tuple[bool, str]:
    """Run one PowerShell snippet on the 3090 box over SSH. Returns (ok, output)."""
    enc = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    try:
        out = subprocess.run(
            _ssh_cmd("powershell -NoProfile -EncodedCommand " + enc),
            capture_output=True, timeout=timeout, creationflags=_win_creationflags())
        text = (out.stdout or b"").decode("utf-8", "replace").strip()
        err = (out.stderr or b"").decode("utf-8", "replace").strip()
        return out.returncode == 0, (text or err)
    except subprocess.TimeoutExpired:
        return False, "timed out after %d s" % int(timeout)
    except OSError as exc:
        return False, str(exc)


_FARM_START_5080_PS = r"""
$ErrorActionPreference = 'Continue'
try {
  $r = Invoke-WebRequest -Uri 'http://127.0.0.1:8188/system_stats' -TimeoutSec 3 -UseBasicParsing
  if ($r.StatusCode -eq 200) { 'already-up'; exit 0 }
} catch {}
& powershell.exe -NoProfile -ExecutionPolicy Bypass -File 'C:\Users\user\Desktop\commands\_start-comfy-video.ps1'
exit $LASTEXITCODE
"""

_FARM_START_3090_PS = r"""
$ErrorActionPreference = 'Continue'
try {
  $r = Invoke-WebRequest -Uri 'http://127.0.0.1:8190/system_stats' -TimeoutSec 3 -UseBasicParsing
  if ($r.StatusCode -eq 200) { 'already-up'; exit 0 }
} catch {}
$c = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{
  CommandLine = 'cmd.exe /c C:\mira-scratch\bench\run-comfy-3090-bench.cmd'
  CurrentDirectory = 'C:\ComfyUI'
}
if ($c.ReturnValue -ne 0) { "create failed ($($c.ReturnValue))"; exit 1 }
$deadline = (Get-Date).AddSeconds(120)
while ((Get-Date) -lt $deadline) {
  Start-Sleep -Seconds 2
  try {
    $x = Invoke-WebRequest -Uri 'http://127.0.0.1:8190/system_stats' -TimeoutSec 3 -UseBasicParsing
    if ($x.StatusCode -eq 200) { 'started'; exit 0 }
  } catch {}
}
'not ready after 120 s'; exit 2
"""


def farm_start() -> dict:
    """Make sure both ComfyUIs run on the 3090 box and both tunnels exist locally."""
    with _FARM_LOCK:
        detail = []
        alive, msg = False, ""
        # The box's Wi-Fi/Tailscale has short blips; one retry beats a false "offline".
        for _attempt in range(3):
            alive, msg = _farm_ssh_powershell("hostname", 20)
            if alive:
                break
            time.sleep(2)
        if not alive:
            return {"ok": False, "error": "3090 box unreachable over SSH: %s" % msg,
                    "gpus": farm_status()["gpus"]}
        for port, _label in FARM_PORTS:
            _farm_ensure_tunnel(port)
        current = {g["port"]: g for g in farm_status()["gpus"]}
        if not (current[8188]["up"] and current[8188]["match"]):
            ok, msg = _farm_ssh_powershell(_FARM_START_5080_PS, 260)
            lines = msg.splitlines()
            detail.append("5080: %s" % (lines[-1] if lines else ("ok" if ok else "failed")))
        if not (current[8190]["up"] and current[8190]["match"]):
            ok, msg = _farm_ssh_powershell(_FARM_START_3090_PS, 150)
            lines = msg.splitlines()
            detail.append("3090: %s" % (lines[-1] if lines else ("ok" if ok else "failed")))
        # Give the tunnels a moment to forward, then read what really answers.
        final = {"ok": False, "gpus": []}
        for _ in range(15):
            final = farm_status()
            if final["ok"]:
                break
            time.sleep(2)
        final["detail"] = detail
        return final


def farm_start_async() -> None:
    """Run farm_start in the background (the settings toggle and startup use it)."""
    if _FARM_STATE.get("starting"):
        return
    _FARM_STATE["starting"] = True

    def _work() -> None:
        try:
            res = farm_start()
            log("farm: ok=%s %s" % (res.get("ok"),
                " ".join(res.get("detail") or []) or res.get("error") or ""))
        except Exception as exc:
            log("farm start failed: %s" % exc)
        finally:
            _FARM_STATE["starting"] = False

    threading.Thread(target=_work, daemon=True).start()


def farm_setting_save(enabled: bool) -> dict:
    """Settings > GPU farm: persist the toggle and load both GPUs when switched on."""
    st = state_load()
    farm = st.get("farm") if isinstance(st.get("farm"), dict) else {}
    farm["enabled"] = bool(enabled)
    st["farm"] = farm
    state_save(st)
    if enabled:
        farm_start_async()
    return farm_payload()


# ----------------------------------------------------------------------- server
class Handler(BaseHTTPRequestHandler):
    server_version = "OrchLab/1.0"
    # HTTP/1.1 keeps the SSE connection open the way EventSource expects; with the
    # default HTTP/1.0 the browser treated every idle moment as an ended response.
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt: str, *args) -> None:  # quieter console
        return

    # -- helpers -----------------------------------------------------------
    def _json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0 or length > 2_000_000:
            return {}
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8"))
            return data if isinstance(data, dict) else {}
        except (ValueError, UnicodeDecodeError):
            return {}

    def _local_guard(self) -> bool:
        host = (self.headers.get("Host") or "").strip().lower()
        hostname = host.rsplit(":", 1)[0] if host.count(":") == 1 else host
        origin = (self.headers.get("Origin") or "").strip()
        local_hosts = {"127.0.0.1", "localhost", "[::1]"}
        if hostname not in local_hosts:
            return False
        if origin:
            parsed = urlparse(origin)
            origin_host = (parsed.hostname or "").lower()
            if parsed.scheme not in ("http", "https") or origin_host not in local_hosts:
                return False
        fetch_site = (self.headers.get("Sec-Fetch-Site") or "").lower()
        if fetch_site and fetch_site not in ("same-origin", "none"):
            return False
        return True

    def _read_bounded_json(self, maximum: int) -> dict | None:
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return None
        if length <= 0 or length > maximum:
            return None
        if (self.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower() != "application/json":
            return None
        raw = self.rfile.read(length)
        if len(raw) != length:
            return None
        try:
            data = json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return None
        return data if isinstance(data, dict) else None

    def _audio_response(self, audio: bytes) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "audio/wav")
        self.send_header("Content-Length", str(len(audio)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(audio)

    def _upload(self) -> None:
        assert APP
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0 or length > MAX_UPLOAD:
            return self._json(400, {"error": "file too large or empty"})
        ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        is_audio = ctype.startswith("audio/") or ctype in ("application/ogg", "video/ogg")
        if not (ctype.startswith("image/") or is_audio):
            return self._json(400, {"error": "only images and audio can be attached"})
        original = unquote(self.headers.get("X-Filename") or "image")
        original = os.path.basename(original.replace("\\", "/")) or "image"
        stem, ext = os.path.splitext(original)
        if ext.lower() not in IMAGE_EXTS + AUDIO_EXTS:
            ext = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp",
                   "image/gif": ".gif", "image/svg+xml": ".svg",
                   "audio/mpeg": ".mp3", "audio/wav": ".wav", "audio/x-wav": ".wav",
                   "audio/mp4": ".m4a", "audio/ogg": ".ogg", "audio/flac": ".flac",
                   "audio/webm": ".webm"}.get(ctype, ".mp3" if is_audio else ".png")
        stem = re.sub(r"[^A-Za-z0-9_-]+", "-", stem)[:40] or "image"
        stored = f"{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:4]}-{stem}{ext.lower()}"
        folder = APP.attachments_dir()
        os.makedirs(folder, exist_ok=True)
        target = os.path.join(folder, stored)
        remaining = length
        try:
            with open(target, "wb") as fh:
                while remaining > 0:
                    chunk = self.rfile.read(min(65536, remaining))
                    if not chunk:
                        break
                    fh.write(chunk)
                    remaining -= len(chunk)
        except OSError as exc:
            return self._json(500, {"error": f"could not save: {exc}"})
        try:
            os.makedirs(ATTACH, exist_ok=True)
            shutil.copy2(target, os.path.join(ATTACH, stored))
        except OSError as exc:
            log(f"attachment mirror failed: {exc}")
        return self._json(200, {
            "name": stored,
            "path": target,
            "url": "/attach/" + quote_part(stored),
            "size": os.path.getsize(target),
        })

    def _static(self, rel: str) -> None:
        path = resolve_in(STATIC, rel)
        if not path or not os.path.isfile(path):
            self.send_error(404)
            return
        self._file_response(path, cache="no-cache")

    def _file_response(self, path: str, cache: str = "no-store") -> None:
        try:
            size = os.path.getsize(path)
            mime = mimetypes.guess_type(path)[0] or "application/octet-stream"
            if path.lower().endswith((".html", ".htm")):
                mime = "text/html; charset=utf-8"
            elif path.lower().endswith((".js", ".mjs")):
                mime = "text/javascript; charset=utf-8"
            elif path.lower().endswith(".css"):
                mime = "text/css; charset=utf-8"
            elif path.lower().endswith(".json"):
                mime = "application/json; charset=utf-8"
            elif path.lower().endswith(".svg"):
                mime = "image/svg+xml"
            self.send_response(200)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(size))
            self.send_header("Cache-Control", cache)
            self.end_headers()
            with open(path, "rb") as fh:
                shutil.copyfileobj(fh, self.wfile)
        except OSError:
            self.send_error(404)

    # -- routes ------------------------------------------------------------
    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        query = parse_qs(parsed.query)

        if path in ("/", "/index.html"):
            return self._static("index.html")
        if path == "/favicon.ico":
            self.send_response(204)
            self.end_headers()
            return
        if path == "/api/state":
            assert APP
            return self._json(200, APP.state())
        if path == "/api/events":
            # Resume where the browser left off: Last-Event-ID is sent by EventSource
            # after a drop, the query parameter is what the page itself passes.
            since = int((query.get("since") or ["0"])[0] or 0)
            try:
                since = max(since, int(self.headers.get("Last-Event-ID") or 0))
            except ValueError:
                pass
            return self._stream(since)
        if path == "/api/mimo/settings":
            return self._json(200, {"configured": MIMO_SETTINGS.is_configured()})
        if path == "/api/jobs":
            assert APP
            return self._json(200, {"jobs": APP.list_jobs()})
        if path == "/api/job":
            # One job, read-only, for a worker tab: its record plus the builder log tail
            # and report from that job's own folder (Leon 2026-12-14).
            assert APP
            jid = str((query.get("id") or [""])[0])
            data = APP.job_view(jid)
            return self._json(200, data) if data else self._json(404, {"error": "no such job"})
        if path == "/api/native/account":
            assert APP
            try:
                return self._json(200, APP.native_account())
            except Exception as exc:
                return self._json(503, {"error": str(exc)})
        if path == "/api/native/models":
            assert APP
            try:
                return self._json(200, APP.native_models())
            except Exception as exc:
                return self._json(503, {"error": str(exc)})
        if path == "/api/local-models":
            assert APP
            urls = query.get("url") or []
            network = (query.get("network") or ["0"])[0] in ("1", "true", "on")
            try:
                return self._json(200, APP.local_models(urls, network=network))
            except Exception as exc:
                return self._json(503, {"error": str(exc)})
        if path == "/api/setup/health":
            assert APP
            return self._json(200, APP.setup_health())
        if path == "/api/setup/test":
            assert APP
            return self._json(200, APP.setup_test())
        if path == "/api/builder-model":
            return self._json(200, {"builder": builder_choice() or None})
        if path == "/api/vision-model":
            return self._json(200, {"vision": vision_choice() or None})
        if path == "/api/savings":
            return self._json(200, {"savings": savings_choice()})
        if path == "/api/workflows":
            return self._json(200, workflows_payload())
        if path == "/api/farm/status":
            return self._json(200, farm_payload())
        if path == "/api/update/check":
            refresh = (query.get("refresh") or ["0"])[0] in ("1", "true", "on")
            return self._json(200, check_for_update(force=refresh))
        if path == "/api/native/skills":
            assert APP
            try:
                return self._json(200, APP.native_skills())
            except Exception as exc:
                return self._json(503, {"error": str(exc)})
        if path == "/api/native/mcp":
            assert APP
            try:
                return self._json(200, APP.native_mcp())
            except Exception as exc:
                return self._json(503, {"error": str(exc)})
        if path == "/api/native/threads":
            assert APP
            try:
                return self._json(200, APP.native_threads())
            except Exception as exc:
                return self._json(503, {"error": str(exc)})
        if path.startswith("/api/jobs/"):
            assert APP
            detail = APP.job_detail(path[len("/api/jobs/"):])
            if detail is None:
                return self._json(404, {"error": "no such job"})
            return self._json(200, detail)
        if path.startswith("/attach/"):
            assert APP
            name = unquote(path[len("/attach/"):])
            target = find_attachment(name)
            if not target:
                self.send_error(404)
                return
            return self._file_response(target, cache="no-store")
        if path.startswith("/ws/"):
            assert APP
            target = resolve_in(APP.workspace, path[len("/ws/"):])
            if not target or not os.path.isfile(target):
                self.send_error(404)
                return
            return self._file_response(target, cache="no-store")
        if path.startswith("/local/"):
            target = resolve_local_media(path[len("/local/"):])
            if not target:
                self.send_error(404)
                return
            return self._file_response(target, cache="no-store")
        if path.startswith("/static/"):
            return self._static(path[len("/static/"):])
        # Root-relative asset fallback: /assets/x.png loads from the workspace
        # root, so a previewed page with absolute paths still renders.
        assert APP
        fallback = resolve_in(APP.workspace, path.lstrip("/"))
        if fallback and os.path.isfile(fallback):
            return self._file_response(fallback, cache="no-store")
        self.send_error(404)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        assert APP
        if path == "/api/run":
            data = self._read_json()
            terminal = bool(data.get("builderTerminal", True))
            APP.builder_terminal = terminal
            try:
                job = APP.start_job(str(data.get("brief") or ""),
                                    attachments=data.get("attachments") or [],
                                    builder_terminal=terminal)
            except (ValueError, RuntimeError) as exc:
                return self._json(409, {"error": str(exc)})
            return self._json(202, {"job": job.public(),
                                    "queued": job.status == "queued"})
        if path == "/api/builder/watch":
            return self._json(200, APP.watch_builder(str(self._read_json().get("job") or "")
                                                     or None))
        if path == "/api/builder/retry":
            return self._json(200, APP.retry_builder())
        if path == "/api/mimo/settings":
            if not self._local_guard():
                return self._json(403, {"error": "local origin required"})
            data = self._read_bounded_json(mimo_tts.MAX_SETTINGS_BODY)
            if data is None:
                return self._json(400, {"error": "invalid settings request"})
            if "key" not in data or not isinstance(data["key"], str):
                return self._json(400, {"error": "key must be a string"})
            key = data["key"]
            try:
                if key == "":
                    if data.get("clear") is True:
                        MIMO_SETTINGS.clear_key()
                else:
                    MIMO_SETTINGS.save_key(key)
            except mimo_tts.MiMoError as exc:
                return self._json(exc.status, {"error": exc.code})
            except Exception:
                return self._json(500, {"error": "settings_failed"})
            return self._json(200, {"configured": MIMO_SETTINGS.is_configured()})
        if path == "/api/mimo/speech":
            if not self._local_guard():
                return self._json(403, {"error": "local origin required"})
            data = self._read_bounded_json(mimo_tts.MAX_SPEECH_BODY)
            if data is None:
                return self._json(400, {"error": "invalid speech request"})
            text = data.get("text")
            if not isinstance(text, str):
                return self._json(400, {"error": "text must be a string"})
            try:
                audio = mimo_tts.synthesize_speech(text, MIMO_SETTINGS)
            except mimo_tts.MiMoError as exc:
                return self._json(exc.status, {"error": exc.code})
            except Exception:
                return self._json(502, {"error": "speech_failed"})
            return self._audio_response(audio)
        if path == "/api/builder-model":
            data = self._read_json()
            if data.get("clear"):
                return self._json(200, {"builder": builder_choice_save(None) or None})
            url = str(data.get("url") or "").strip()
            model = str(data.get("model") or "").strip()
            if not url or not model:
                return self._json(400, {"error": "a builder choice needs both a server url and a model id"})
            choice = {"url": url, "model": model,
                      "kind": str(data.get("kind") or "")[:32],
                      "max_model_len": data.get("max_model_len") or None}
            return self._json(200, {"builder": builder_choice_save(choice)})
        if path == "/api/setup":
            data = self._read_json()
            try:
                if data.get("workspace"):
                    APP.set_workspace(str(data.get("workspace")))
                if data.get("profile") or data.get("create_profile") or data.get("done"):
                    APP.save_setup(data)
            except (ValueError, FileExistsError, OSError) as exc:
                return self._json(400, {"error": str(exc)})
            return self._json(200, {"ok": True, "health": APP.setup_health()})
        if path == "/api/vision-model":
            data = self._read_json()
            if data.get("clear"):
                return self._json(200, {"vision": vision_choice_save(None) or None})
            url = str(data.get("url") or "").strip()
            model = str(data.get("model") or "").strip()
            if not url or not model:
                return self._json(400, {"error": "a vision choice needs both a server url and a model id"})
            choice = {"url": url, "model": model, "kind": str(data.get("kind") or "")[:32]}
            return self._json(200, {"vision": vision_choice_save(choice)})
        if path == "/api/savings":
            data = self._read_json()
            try:
                updated = savings_choice_save(data)
            except ValueError as exc:
                return self._json(400, {"error": str(exc)})
            return self._json(200, {"savings": updated})
        if path == "/api/workflows":
            data = self._read_json()
            try:
                payload = workflow_choice_save(str(data.get("id") or ""))
            except ValueError as exc:
                return self._json(400, {"error": str(exc)})
            return self._json(200, payload)
        if path == "/api/farm/start":
            self._read_json()      # drain the body, or the next keep-alive request 501s
            return self._json(200, farm_start())
        if path == "/api/farm/setting":
            data = self._read_json()
            return self._json(200, farm_setting_save(bool(data.get("enabled"))))
        if path == "/api/update/apply":
            global _RESTART_REQUESTED
            if not self._local_guard():
                return self._json(403, {"error": "local origin required"})
            self._read_json()
            res = perform_update()
            if res.get("restarting"):
                _RESTART_REQUESTED = True
            self._json(200, res)
            if res.get("restarting"):
                def _stop_for_restart() -> None:
                    time.sleep(0.7)
                    try:
                        if HTTP_SERVER is not None:
                            HTTP_SERVER.shutdown()
                    except Exception:
                        pass
                threading.Thread(target=_stop_for_restart, daemon=True).start()
            return
        if path == "/api/new":
            self._read_json()      # drain the body, or the next keep-alive request 501s
            try:
                return self._json(200, APP.new_session())
            except RuntimeError as exc:
                return self._json(409, {"error": str(exc)})
        if path == "/api/steer":
            data = self._read_json()
            try:
                job = APP.steer(str(data.get("text") or ""),
                                thread_id=data.get("thread_id"),
                                mode=str(data.get("mode") or "auto"),
                                attachments=data.get("attachments") or [])
            except (ValueError, RuntimeError) as exc:
                return self._json(409, {"error": str(exc)})
            body = {"job": job.public()}
            # Tell the UI which turn this steer belongs to so its bubble and its
            # steer card reconcile instead of showing the same text twice.
            if job.steers:
                last = job.steers[-1]
                body["turn_id"] = last.get("turn_id") or job.active_turn_id
                body["steer_id"] = last.get("id")
            elif job.active_turn_id:
                body["turn_id"] = job.active_turn_id
            return self._json(202, body)
        if path == "/api/native/skills/toggle":
            data = self._read_json()
            try:
                result = APP.native_skill_toggle(
                    data.get("name"), data.get("path"), bool(data.get("enabled")))
            except Exception as exc:
                return self._json(400, {"error": str(exc)})
            return self._json(200, {"result": result})
        if path == "/api/native/skills/save":
            data = self._read_json()
            try:
                result = APP.native_skill_save(
                    str(data.get("name") or ""),
                    str(data.get("description") or ""),
                    str(data.get("body") or ""))
            except ValueError as exc:
                return self._json(400, {"error": str(exc)})
            return self._json(200, {"skill": result})
        if path == "/api/native/mcp/call":
            data = self._read_json()
            try:
                result = APP.native_mcp_call(
                    str(data.get("server") or ""),
                    str(data.get("tool") or ""),
                    data.get("arguments"))
            except Exception as exc:
                return self._json(400, {"error": str(exc)})
            return self._json(200, {"result": result})
        if path == "/api/native/thread/read":
            data = self._read_json()
            try:
                result = APP.native_thread_read(str(data.get("threadId") or ""))
            except Exception as exc:
                return self._json(400, {"error": str(exc)})
            return self._json(200, result)
        if path == "/api/native/compact":
            data = self._read_json()
            try:
                result = APP.native_compact(data.get("threadId"))
            except Exception as exc:
                return self._json(400, {"error": str(exc)})
            return self._json(200, {"result": result})
        if path == "/api/native/model":
            data = self._read_json()
            model = str(data.get("model") or "").strip()
            if not model:
                return self._json(400, {"error": "model is required"})
            APP.profile_model = model
            st = state_load()
            st["model"] = model
            state_save(st)
            HUB.publish({"type": "model", "model": model})
            return self._json(200, {"model": model})
        if path == "/api/native/mcp/reload":
            self._read_json()      # drain the body, or the next keep-alive request 501s
            try:
                result = APP.native("config/mcpServer/reload", {})
            except Exception as exc:
                return self._json(400, {"error": str(exc)})
            return self._json(200, {"result": result})
        if path == "/api/upload":
            return self._upload()
        if path == "/api/stop":
            stopped = APP.stop_job()
            return self._json(200, {"stopped": stopped})
        if path == "/api/workspace":
            data = self._read_json()
            try:
                ws = APP.set_workspace(str(data.get("path") or ""))
            except ValueError as exc:
                return self._json(400, {"error": str(exc)})
            return self._json(200, {"workspace": ws})
        if path == "/api/preview":
            data = self._read_json()
            if data.get("clear"):
                APP.preview_override = None
                APP.preview_override_mtime = 0.0
                try:
                    os.remove(os.path.join(APP.workspace, ".orchestrator", "preview.json"))
                except OSError:
                    pass
                return self._json(200, {"ok": True})
            target = resolve_in(APP.workspace, str(data.get("file") or ""))
            if not target or not os.path.isfile(target):
                return self._json(400, {"error": "file not found in the workspace"})
            rel = os.path.relpath(target, APP.workspace)
            folder = os.path.join(APP.workspace, ".orchestrator")
            os.makedirs(folder, exist_ok=True)
            with open(os.path.join(folder, "preview.json"), "w", encoding="utf-8") as fh:
                json.dump({"file": rel.replace("\\", "/")}, fh, indent=2)
            APP.preview_override_mtime = 0.0
            return self._json(200, {"file": rel})
        self.send_error(404)

    def _stream(self, since: int) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache, no-transform")
        self.send_header("Connection", "keep-alive")
        self.send_header("X-Accel-Buffering", "no")
        self.end_headers()
        try:
            # Tell EventSource how fast to retry, then resume from its Last-Event-ID.
            self.wfile.write(b"retry: 2000\n\n")
            self.wfile.flush()
        except OSError:
            return
        q, replay = HUB.subscribe(since)
        try:
            for event in replay:
                self._sse(dict(event, replay=True))
            while True:
                try:
                    event = q.get(timeout=15)
                except queue.Empty:
                    self.wfile.write(b": ping\n\n")
                    self.wfile.flush()
                    continue
                self._sse(event)
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass
        finally:
            HUB.unsubscribe(q)

    def _sse(self, event: dict) -> None:
        data = json.dumps(event, separators=(",", ":"))
        seq = event.get("seq")
        head = f"id: {seq}\n" if seq is not None else ""
        self.wfile.write((head + f"data: {data}\n\n").encode("utf-8"))
        self.wfile.flush()


def main() -> int:
    global APP, HTTP_SERVER
    ap = argparse.ArgumentParser(description="Orca Harness web harness")
    ap.add_argument("--dir", default=None, help="initial workspace (default: ~/NextJs)")
    ap.add_argument("--port", type=int, default=DEFAULT_PORT)
    ap.add_argument("--profile", default=None,
                    help=f"Codex profile for the director (default: saved, else {DEFAULT_PROFILE})")
    ap.add_argument("--model", default=None,
                    help="model for the director; pass '' for the profile default")
    ap.add_argument("--codex-home", default=None,
                    help="CODEX_HOME for the director (default: ~/.codex)")
    ap.add_argument("--context-window", type=int, default=DEFAULT_CONTEXT_WINDOW,
                    help="director context window for the context bar (default 60000)")
    ap.add_argument("--metrics-url", default=DEFAULT_METRICS_URL,
                    help="vLLM Prometheus endpoint for live tokens/sec (default 8097)")
    ap.add_argument("--profile-file", default=None,
                    help="Codex config profile file (default: <codex-home>/<profile>.config.toml)")
    ap.add_argument("--model-provider", default=None,
                    help="provider override for testing (e.g. hyperqwen)")
    ap.add_argument("--host", default="127.0.0.1")
    args = ap.parse_args()

    saved = state_load()
    setup = saved.get("setup") if isinstance(saved.get("setup"), dict) else {}
    profile = args.profile or setup.get("profile") or saved.get("profile") or DEFAULT_PROFILE
    model = (args.model if args.model is not None
             else (setup.get("model") or saved.get("model") or ""))
    workspace = args.dir or saved.get("workspace") or DEFAULT_WORKSPACE
    if not os.path.isdir(workspace):
        workspace = DEFAULT_WORKSPACE
    APP = App(workspace, profile, model, args.port, args.codex_home,
              args.context_window, args.metrics_url, args.profile_file,
              args.model_provider)
    APP.start()
    if farm_enabled():
        farm_start_async()

    server = ThreadingHTTPServer((args.host, args.port), Handler)
    HTTP_SERVER = server
    log(f"Orca Harness on http://{args.host}:{args.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        HTTP_SERVER = None
    if _RESTART_REQUESTED:
        try:
            spawn_restarted_server(sys.argv[1:])
        except Exception as exc:
            log(f"could not restart after update: {exc}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


