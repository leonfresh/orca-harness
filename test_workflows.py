"""Offline checks for Workflows (Settings > Workflow).

Run: python orca-harness/test_workflows.py
"""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import server  # noqa: E402
import workflows  # noqa: E402

checks = []


def check(name, ok):
    checks.append((name, bool(ok)))


# ---------------------------------------------------------------- the repo's personal workflow
leon_ids = [w["id"] for w in workflows.list_workflows(owner="leonf")]
other_ids = [w["id"] for w in workflows.list_workflows(owner="someoneelse")]
check("h3-video-720p is listed for leonf", "h3-video-720p" in leon_ids)
check("personal workflow is hidden from other users", "h3-video-720p" not in other_ids)
wf = workflows.get_workflow("h3-video-720p", owner="leonf")
check("workflow parses title, description and body",
      bool(wf) and wf["title"].startswith("H3 video") and wf["personal"]
      and "2+1 Fast" in wf["body"] and "720p" in wf["body"])
check("hidden workflow cannot be loaded by id",
      workflows.get_workflow("h3-video-720p", owner="someoneelse") is None)

# ---------------------------------------------------------------- parsing + visibility rules
with tempfile.TemporaryDirectory() as tmp:
    with open(os.path.join(tmp, "generic.md"), "w", encoding="utf-8") as fh:
        fh.write("---\ntitle: Generic workflow\ndescription: for everyone\n---\nDo the thing.\n")
    with open(os.path.join(tmp, "mine.md"), "w", encoding="utf-8") as fh:
        fh.write("---\ntitle: Mine\nowner: leonf\n---\nPersonal steps.\n")
    with open(os.path.join(tmp, "notitle.md"), "w", encoding="utf-8") as fh:
        fh.write("just notes, no header\n")
    check("generic workflow is visible to anyone",
          [w["id"] for w in workflows.list_workflows(tmp, owner="anyone")] == ["generic"])
    check("owner workflow is visible to its owner only",
          sorted(w["id"] for w in workflows.list_workflows(tmp, owner="leonf")) == ["generic", "mine"]
          and [w["id"] for w in workflows.list_workflows(tmp, owner="anyone")] == ["generic"])
    check("file without a title header is ignored",
          workflows.get_workflow("notitle", directory=tmp, owner="leonf") is None)
    check("director text carries the active workflow",
          "## Active workflow: Generic workflow" in workflows.director_workflow_instructions(
              tmp, owner="anyone", state={"workflow": "generic"})
          and "Do the thing." in workflows.director_workflow_instructions(
              tmp, owner="anyone", state={"workflow": "generic"}))
    check("Standard (no selection) adds nothing",
          workflows.director_workflow_instructions(tmp, owner="leonf", state={}) == "")
    check("missing workflow adds nothing",
          workflows.director_workflow_instructions(tmp, owner="leonf", state={"workflow": "gone"}) == "")
    check("another user's workflow adds nothing",
          workflows.director_workflow_instructions(tmp, owner="anyone", state={"workflow": "mine"}) == "")

# ---------------------------------------------------------------- server: payload, save, instructions
with tempfile.TemporaryDirectory() as tmp:
    old_state = server.STATE_FILE
    old_owner = os.environ.get("ORCH_OWNER")
    server.STATE_FILE = os.path.join(tmp, "state.json")
    os.environ["ORCH_OWNER"] = "leonf"
    try:
        payload = server.workflows_payload()
        check("API payload lists the visible workflows and the active id",
              any(w["id"] == "h3-video-720p" for w in payload["workflows"])
              and payload["active"] == ""
              and all("body" not in w for w in payload["workflows"]))
        payload = server.workflow_choice_save("h3-video-720p")
        saved = json.load(open(server.STATE_FILE, encoding="utf-8"))
        check("saving a workflow persists the id in state.json",
              payload["active"] == "h3-video-720p" and saved.get("workflow") == "h3-video-720p")
        try:
            server.workflow_choice_save("does-not-exist")
            rejected = False
        except ValueError:
            rejected = True
        check("unknown workflow id is rejected", rejected)

        ws = os.path.join(tmp, "ws")
        os.makedirs(ws)
        profile_file = os.path.join(tmp, "test.config.toml")
        with open(profile_file, "w", encoding="utf-8") as fh:
            fh.write('developer_instructions = """BASE_DIRECTOR_TEXT"""\n')
        app = server.App(workspace=ws, profile="test", model="gpt-test", port=4398,
                         profile_file=profile_file)
        text = app._director_instructions() or ""
        check("selected workflow is appended to the director's instructions",
              "BASE_DIRECTOR_TEXT" in text
              and "## Active workflow: H3 video, 720p two-card farm" in text
              and "2+1 Fast" in text and "dwd_bench.py" in text)

        payload = server.workflow_choice_save("")
        saved = json.load(open(server.STATE_FILE, encoding="utf-8"))
        check("Standard clears the workflow from state",
              payload["active"] == "" and "workflow" not in saved)
        text = app._director_instructions() or ""
        check("no workflow section once Standard is back",
              "## Active workflow" not in text and "BASE_DIRECTOR_TEXT" in text)

        os.environ["ORCH_OWNER"] = "someoneelse"
        try:
            server.workflow_choice_save("h3-video-720p")
            blocked = False
        except ValueError:
            blocked = True
        check("another user cannot select a personal workflow", blocked)
        check("API hides the personal workflow from another user",
              all(w["id"] != "h3-video-720p" for w in server.workflows_payload()["workflows"]))
    finally:
        server.STATE_FILE = old_state
        if old_owner is None:
            os.environ.pop("ORCH_OWNER", None)
        else:
            os.environ["ORCH_OWNER"] = old_owner

failed = [name for name, ok in checks if not ok]
for name, ok in checks:
    print(("PASS  " if ok else "FAIL  ") + name)
print("\n%d/%d passed" % (len(checks) - len(failed), len(checks)))
sys.exit(1 if failed else 0)
