#!/usr/bin/env python3
"""Savings settings for Orca Harness.

Each flag is a strict boolean persisted in state.json under "savings".
Missing flags default to False (Low = unchanged workflow).
High = all true. Partial updates retain other flags.
"""
from __future__ import annotations

import hashlib
import json
import os
import time

SAVINGS_KEYS = (
    "freshTrace",
    "compactReports",
    "selectiveShots",
    "taskTemplates",
    "localPlanning",
    "repoMap",
    "localRepair",
)

SAVINGS_STATE_KEY = "savings"


def savings_defaults() -> dict:
    """All flags false (Low = unchanged workflow)."""
    return {key: False for key in SAVINGS_KEYS}


def savings_high() -> dict:
    """All flags true."""
    return {key: True for key in SAVINGS_KEYS}


def load_savings(state: dict) -> dict:
    """Extract savings from state, filling missing keys with False."""
    raw = state.get(SAVINGS_STATE_KEY)
    if not isinstance(raw, dict):
        return savings_defaults()
    result = {}
    for key in SAVINGS_KEYS:
        value = raw.get(key)
        result[key] = bool(value) if isinstance(value, bool) else False
    return result


def merge_savings(existing: dict, updates: dict) -> dict:
    """Merge updates into existing, keeping only known boolean keys."""
    merged = dict(existing)
    for key, value in updates.items():
        if key in SAVINGS_KEYS and isinstance(value, bool):
            merged[key] = value
    return merged


def validate_savings_request(data: dict) -> tuple[dict, list[str]]:
    """Validate a savings update payload. Returns (clean_updates, errors)."""
    errors: list[str] = []
    clean: dict = {}
    for key, value in data.items():
        if key not in SAVINGS_KEYS:
            errors.append("unknown savings key: %s" % key)
        elif not isinstance(value, bool):
            errors.append("savings[%s] must be a boolean, got %s" % (key, type(value).__name__))
        else:
            clean[key] = value
    if errors:
        return {}, errors
    return dict(data), []


def save_savings(state_file: str, savings: dict) -> None:
    """Write savings into state.json atomically."""
    try:
        with open(state_file, "r", encoding="utf-8") as fh:
            state = json.load(fh)
        if not isinstance(state, dict):
            state = {}
    except (OSError, ValueError):
        state = {}
    state[SAVINGS_STATE_KEY] = savings
    tmp = state_file + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(state, fh, indent=2)
        os.replace(tmp, state_file)
    except OSError:
        pass


# ---------------------------------------------------------------------------
# Feature-specific helpers used by server.py and builder_run.py
# ---------------------------------------------------------------------------

def trace_scope_for_fresh(savings: dict, rollout_path: str | None,
                          resume: bool, since: float,
                          offset: int | None = None) -> tuple[float, int]:
    """Return a timestamp and byte offset for the current builder step.

    The timestamp handles ordinary rollout records. The offset is an additional
    guard for a stable resumed file, while rotation/new-file detection makes the
    caller restart from offset zero. The return value is safe when callers have
    no offset yet.
    """
    if not savings.get("freshTrace"):
        return 0.0, 0
    if not rollout_path:
        return 0.0, 0
    if offset is None and resume:
        try:
            offset = os.path.getsize(rollout_path)
        except OSError:
            offset = 0
    return since, max(0, int(offset or 0))


def should_compact_reports(savings: dict) -> bool:
    return bool(savings.get("compactReports"))


def should_dedup_shots(savings: dict) -> bool:
    return bool(savings.get("selectiveShots"))


def director_savings_instructions(savings: dict) -> str:
    """Return additional director instructions based on savings flags.

    These are appended to _director_instructions in server.py.
    """
    parts = []

    if savings.get("localPlanning"):
        parts.append(
            "\n## Local planning\n\n"
            "When the task requires investigation or planning, delegate that work to "
            "the builder within the same brief. Include the investigation steps in the "
            "builder task file. The director retains architectural decisions and "
            "accept/reject authority, but the builder does the legwork."
        )

    if savings.get("taskTemplates"):
        parts.append(
            "\n## Reusable task templates\n\n"
            "For recurring task types (syntax check, Playwright test, build verification), "
            "write a short brief that references the template rather than repeating the "
            "full boilerplate each time. A one-line brief like 'Run the syntax check template "
            "on the changed files' is sufficient when the template exists."
        )

    if savings.get("localRepair"):
        parts.append(
            "\n## Local repair\n\n"
            "When a builder step fails verification, give the Worker the exact failing "
            "command and output and tell it to fix the cause and re-run the check itself, "
            "repeating fix-and-recheck for up to 3 cycles inside the same task until the "
            "check passes or the failure is clearly outside the task scope. Allow it to "
            "rewrite a damaged file whole with write_file when an edit went wrong. Do not "
            "cap a step at a single correction. Do not automatically relaunch jobs or change "
            "permissions. Never override safety, required review, or user instructions."
        )

    return "".join(parts)


def compact_report_text(report: str, max_chars: int = 4096) -> str:
    """Bound repetitive successful output while preserving failures and evidence.

    Error, failure, blocker and evidence-bearing lines are retained. Excess
    middle text is omitted only when there is genuinely excess; short reports
    return unchanged. Full logs remain available in the local builder log.
    """
    if len(report) <= max_chars:
        return report

    lines = report.splitlines()
    failure_words = ("error", "fail", "blocker", "traceback", "exception", "warning")
    evidence_words = (".orchestrator", "shots/", "screenshot", ".png", ".jpg", ".jpeg", ".webp")

    # Collect failure/evidence lines first (these must always survive)
    critical: list[str] = []
    for line in lines:
        low = line.lower()
        if any(word in low for word in failure_words + evidence_words):
            critical.append(line)

    marker = ("[... compacted: repetitive successful output omitted; full local log: "
              ".orchestrator/builder.log ...]")
    critical_text = "\n".join(critical)

    # Budget: reserve space for marker + critical lines, split remainder head/tail
    fixed_overhead = len(marker) + 8  # marker + separators
    available = max_chars - fixed_overhead - len(critical_text)

    if available <= 0:
        # Even critical lines alone exceed budget; truncate critical from the end
        # (keep later/more relevant failures)
        budget = max_chars - fixed_overhead - 8
        if budget <= 0:
            return report[:max_chars - 120] + "\n[... compacted: %d chars omitted]" % (
                len(report) - max_chars + 120)
        critical_text = critical_text[-budget:]
        result = critical_text + "\n\n" + marker
        return result[:max_chars]

    # Split available between head and tail of the original report
    head_budget = available // 2
    tail_budget = available - head_budget

    head = report[:head_budget]
    tail = report[-tail_budget:] if tail_budget > 0 else ""

    parts = [part for part in (head, critical_text, marker, tail) if part]
    result = "\n\n".join(parts)

    if len(result) > max_chars:
        # Final safety trim
        omitted = len(report) - len(result)
        result = result[:max(0, max_chars - 120)] + (
            "\n[... compacted: %d chars omitted; full local log: "
            ".orchestrator/builder.log ...]" % max(0, omitted))

    return result[:max_chars]


def _shot_signature(path: str) -> str:
    """Stable identity for a visual artifact, with a path fallback."""
    try:
        with open(path, "rb") as fh:
            return hashlib.sha256(fh.read()).hexdigest()
    except OSError:
        return os.path.normcase(os.path.abspath(path))


def _shot_requires_visual(path: str) -> bool:
    """Check if a shot filename suggests it's required visual evidence."""
    low = os.path.basename(path).lower()
    return any(word in low for word in ("required", "visual", "evidence", "final"))


def dedup_shots_for_director(shots: list[str], required_visual: bool = False,
                             evidence_paths: list[str] | None = None) -> list[str]:
    """Remove redundant copies without dropping distinct or required evidence."""
    if required_visual:
        return list(shots)
    forced = {os.path.normcase(os.path.abspath(p)) for p in (evidence_paths or [])}
    seen = set()
    result = []
    for path in shots:
        identity = _shot_signature(path)
        normalized = os.path.normcase(os.path.abspath(path))
        if identity in seen and not forced:
            continue
        if not forced and len(result) >= 4 and not _shot_requires_visual(path):
            continue
        seen.add(identity)
        result.append(path)
    return result


def build_repo_map(workspace: str, max_files: int = 200, max_depth: int = 4,
                   state_file: str | None = None) -> str:
    """Build and cache a bounded workspace-relative map for reuse.

    The cache is intentionally stored inside the workspace and invalidated when
    the included file metadata changes or the map's own inputs change. Hidden,
    dependency, generated and symlinked paths are never included.
    """
    max_files = max(0, min(int(max_files), 200))
    max_depth = max(0, min(int(max_depth), 4))
    cache_dir = os.path.join(workspace, ".orchestrator")
    cache_file = os.path.join(cache_dir, "repo-map.json")
    signature_items: list[tuple[str, int, int]] = []

    skip_dirs = {
        "node_modules", "bower_components", "vendor", "__pycache__", ".venv", "venv",
        "env", ".cache", ".next", ".nuxt", "dist", "build", "out", "target",
        ".turbo", ".parcel-cache", ".git", ".hg", ".svn", "runs", "attachments",
    }
    skip_prefixes = (".env", "secret", "credential", "token", "password", "id_rsa")
    count = 0
    for dirpath, dirs, files in os.walk(workspace, followlinks=False):
        current = os.path.relpath(dirpath, workspace)
        depth = 0 if current == "." else len(current.split(os.sep))
        if depth >= max_depth:
            dirs[:] = []
            continue
        dirs[:] = sorted(d for d in dirs
                         if d not in skip_dirs
                         and not d.startswith(".")
                         and not os.path.islink(os.path.join(dirpath, d)))
        for name in sorted(files):
            if count >= max_files:
                break
            full = os.path.join(dirpath, name)
            rel = os.path.relpath(full, workspace).replace("\\", "/")
            low = rel.lower()
            if os.path.islink(full) or any(
                    segment.startswith(".") or segment in skip_dirs
                    for segment in rel.split("/")):
                continue
            if any(token in low for token in skip_prefixes):
                continue
            try:
                stat = os.stat(full, follow_symlinks=False)
            except OSError:
                continue
            signature_items.append((rel, stat.st_size, int(stat.st_mtime)))
            count += 1
    if count >= max_files:
        signature_items.append(("__file_limit__", max_files, 0))

    fingerprint = hashlib.sha256(repr(signature_items).encode("utf-8")).hexdigest()
    cached = None
    if state_file:
        try:
            with open(cache_file, "r", encoding="utf-8") as fh:
                cached = json.load(fh)
        except (OSError, ValueError):
            cached = None
    if isinstance(cached, dict) and cached.get("workspace") == os.path.abspath(workspace) \
            and cached.get("fingerprint") == fingerprint:
        entries = cached.get("entries")
        if isinstance(entries, list):
            return "\n".join(str(entry) for entry in entries)

    signature_items.sort()
    entries = sorted(item[0] for item in signature_items
                     if item[0] != "__file_limit__")
    if state_file:
        os.makedirs(cache_dir, exist_ok=True)
        tmp = cache_file + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump({
                    "workspace": os.path.abspath(workspace),
                    "fingerprint": fingerprint,
                    "entries": entries,
                    "built": time.time(),
                    "max_files": max_files,
                    "max_depth": max_depth,
                }, fh, indent=2)
            os.replace(tmp, cache_file)
        except OSError:
            pass
    return "\n".join(entries)
