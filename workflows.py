#!/usr/bin/env python3
"""Workflows for Orca Harness.

A workflow is a short playbook appended to the Orchestrator's developer instructions
for the kind of work being done (AI video, code change, ...). One is selected at a
time in Settings > Workflow (Standard = no workflow, nothing added).

Each workflow is a Markdown file in workflows/*.md with a small front-matter block:

    ---
    title: H3 video, 720p two-card farm
    description: One line shown in the Workflow picker
    owner: leonf
    ---
    ...instructions...

Rules:
- The id is the filename stem (e.g. h3-video-720p). README.md and files without a
  `title:` header are ignored.
- `owner:` makes a workflow personal. It is listed and loaded only when the harness
  runs as that user (the OS user name, lowercased; ORCH_OWNER overrides it, and a
  comma-separated list allows several). A personal workflow can therefore be committed
  to the public repo and stays hidden for everyone else.
- The selection is saved in state.json under "workflow" ("" = Standard).
"""
from __future__ import annotations

import getpass
import os
import re

WORKFLOW_STATE_KEY = "workflow"
WORKFLOW_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,59}$")


def workflows_dir(root: str | None = None) -> str:
    root = root or os.path.dirname(os.path.abspath(__file__))
    return os.path.join(root, "workflows")


def current_owner() -> str:
    """The user name personal workflows are matched against (lowercased)."""
    who = (os.environ.get("ORCH_OWNER") or os.environ.get("USERNAME")
           or os.environ.get("USER") or getpass.getuser() or "")
    return who.strip().lower()


def parse_front_matter(text: str) -> tuple[dict, str]:
    """Split a workflow file into (header dict, body). The header is optional."""
    meta: dict[str, str] = {}
    body = text
    lines = text.replace("\r\n", "\n").split("\n")
    if lines and lines[0].strip() == "---":
        for i in range(1, len(lines)):
            if lines[i].strip() == "---":
                for raw in lines[1:i]:
                    if ":" in raw:
                        key, value = raw.split(":", 1)
                        meta[key.strip().lower()] = value.strip().strip('"').strip("'")
                body = "\n".join(lines[i + 1:]).strip()
                break
    return meta, body


def _owner_allows(owner_field: str, owner: str | None = None) -> bool:
    """True when a workflow with this owner field is visible to the current user."""
    want = str(owner_field or "").strip().lower()
    if not want:
        return True
    who = (owner if owner is not None else current_owner()).lower()
    if not who:
        return False
    allowed = [part.strip() for part in want.split(",") if part.strip()]
    return who in allowed


def _read_workflow(path: str) -> dict | None:
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            text = fh.read()
    except OSError:
        return None
    meta, body = parse_front_matter(text)
    wf_id = os.path.splitext(os.path.basename(path))[0]
    if not WORKFLOW_ID_RE.match(wf_id):
        return None
    if not body.strip() or not meta.get("title"):
        return None
    return {
        "id": wf_id,
        "title": meta.get("title") or wf_id,
        "description": meta.get("description") or "",
        "owner": str(meta.get("owner") or "").strip().lower(),
        "personal": bool(meta.get("owner")),
        "body": body.strip(),
    }


def list_workflows(directory: str | None = None, owner: str | None = None) -> list[dict]:
    """Workflows visible to this user, sorted by title (personal ones only for their owner)."""
    folder = directory or workflows_dir()
    out: list[dict] = []
    if not os.path.isdir(folder):
        return out
    for name in sorted(os.listdir(folder)):
        if not name.lower().endswith(".md"):
            continue
        wf = _read_workflow(os.path.join(folder, name))
        if wf is None or not _owner_allows(wf["owner"], owner):
            continue
        out.append(wf)
    out.sort(key=lambda w: (w["title"].lower(), w["id"]))
    return out


def get_workflow(workflow_id: str, directory: str | None = None,
                 owner: str | None = None) -> dict | None:
    """One visible workflow by id, or None when it is missing, hidden or malformed."""
    workflow_id = str(workflow_id or "").strip()
    if not workflow_id or not WORKFLOW_ID_RE.match(workflow_id):
        return None
    for wf in list_workflows(directory, owner):
        if wf["id"] == workflow_id:
            return wf
    return None


def public_workflow(wf: dict | None) -> dict | None:
    """The fields the Settings picker needs (no instruction text)."""
    if not wf:
        return None
    return {"id": wf["id"], "title": wf["title"], "description": wf["description"],
            "personal": bool(wf["personal"])}


def active_workflow_id(state: dict | None) -> str:
    value = (state or {}).get(WORKFLOW_STATE_KEY)
    return value.strip() if isinstance(value, str) else ""


def active_workflow(directory: str | None = None, owner: str | None = None,
                    state: dict | None = None) -> dict | None:
    """The selected workflow, if it is still present and visible to this user."""
    return get_workflow(active_workflow_id(state), directory, owner)


def director_workflow_instructions(directory: str | None = None, owner: str | None = None,
                                   state: dict | None = None) -> str:
    """Text appended to the Orchestrator's developer instructions, '' for Standard."""
    wf = active_workflow(directory, owner, state)
    if not wf:
        return ""
    return "\n\n## Active workflow: %s\n\n%s\n" % (wf["title"], wf["body"])
