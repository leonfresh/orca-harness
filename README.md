# Orca Harness

[![Orca Harness trailer featuring VIGIL 07 and 92% local output on an RTX 3090](docs/images/orca-trailer.jpg)](https://github.com/leonfresh/orca-harness/releases/download/trailer-v1/Orca-Harness-1080p.mp4)

**[Download the 49-second trailer in 1080p](https://github.com/leonfresh/orca-harness/releases/download/trailer-v1/Orca-Harness-1080p.mp4)** | [720p](https://github.com/leonfresh/orca-harness/releases/download/trailer-v1/Orca-Harness-GitHub.mp4) | [Captions and release notes](https://github.com/leonfresh/orca-harness/releases/tag/trailer-v1)

I built Orca Harness because I was spending my Astra 6.3 budget on the same loop over and over. Edit a file, run a check, read the log, try again.

Now Astra 6.3 is the **Orchestrator**. It sets the goal and decides whether the result holds up. **Qwen 4** is the **Worker** on my RTX 3090. It edits the files, runs the checks and sends back a short report with screenshots. The longer the debugging loop, the more work I can keep off the paid model.

You can try this on a consumer GPU if the model and context fit in VRAM. Local inference still costs power, and savings depend on how much work you delegate.

![VIGIL 07 visual effects work. Local Qwen 4 generated 36,801 output tokens (92%) and Astra 6.3 generated 3,180 (8%).](docs/images/vigil-output.png)

When we worked on VIGIL 07's visual effects, Qwen generated **36,801 of the 39,981 output tokens** recorded in the two session logs. Astra reviewed the screenshots and picked out what still needed work. Qwen handled the edits and reran the checks.

I counted output tokens from the initial effects request through the last recorded retry, excluding input and cached context. To measure dollar savings, I'd need to run the same task with Astra alone and compare both bills, including local power costs.

## Orca in action

![Orca Harness showing the Orchestrator reviewing VIGIL 07 on the left and the Worker's expanded test output on the right](docs/images/orca-columns.png)

*These screenshots replay excerpts from the VIGIL 07 session in the current UI. Local paths are shortened and role names updated.*

<table>
<tr>
<td width="48%" valign="top">

### Reviewing a visual change

The first version passed its checks, but one exhaust trail ran behind the controls. The Orchestrator spotted it in a screenshot and asked the Worker to shorten both trails.

The Worker ran the check again locally. I could expand the command on the right to see the particle counts, then open **Preview** and switch between the three frames to see where the trails ended.

That’s the part I want to pay Astra for. It can review the result while Qwen handles the edits and reruns on my GPU.

</td>
<td><img src="docs/images/orca-preview.png" alt="Orca Preview drawer with three VIGIL 07 thumbnails and the selected frame" width="430"></td>
</tr>
</table>

## VIGIL 07 in one session

The early hull was a rounded white blockout. The reviewed result is an angular blue and white patrol craft with a light bar and glowing twin exhaust trails that clear the controls.

![VIGIL 07 final patrol craft with separated streaks and twin exhaust trails](docs/images/vigil-07.png)

<table>
<tr>
<th align="left">Early rounded white blockout</th>
<th align="left">Glowing twin exhaust trails</th>
</tr>
<tr>
<td><img src="docs/images/vigil-early.png" alt="Early rounded white VIGIL 07 blockout" width="420"></td>
<td><img src="docs/images/vigil-exhaust.png" alt="VIGIL 07 glowing twin exhaust trails" width="420"></td>
</tr>
</table>

## How it works

A two-column web harness for the Astra 6.3 Orchestrator and Qwen 4 Worker workflow, built on Codex's own app-server protocol instead of screen-scraping a terminal.

- **Orchestrator (left):** a real Codex thread (`codex app-server`) with the
  `hyper-gpt` profile's instructions, model, effort and sandbox. Streams native
  items: agent messages (live deltas), reasoning, shell commands with full output,
  file changes with diffs, MCP calls, web searches, plans and generated images.
- **Worker (right):** the real Codex TUI (`codex`, same look as the codex-hyper
  terminal) runs each worker step in **its own Windows Terminal tab**, titled
  `qwen-hyper · <job-id>`. The right column streams that same run live by
  rendering the session's own rollout into `.orchestrator/builder.log`; the short
  `.orchestrator/builder-report.md` opens under it. The terminal is the real
  process, the column is its live text.
- **Preview (side pane):** the newest HTML file is served and shown; it opens by
  itself when a page is created during a run and reloads when the file changes.
  Images from the run appear in a thumbnail rail.
- **GPU farm (Settings > GPU farm):** a toggle, kept in `state.json`. Switching it on
  loads ComfyUI on both GPUs of the 3090 box over SSH — RTX 5080 on box `:8188`,
  RTX 3090 (bench) on box `:8190` — and makes sure both SSH tunnels exist here
  (`127.0.0.1:8188`, `127.0.0.1:8190`); while it is on, the server also loads them
  when Orca Harness starts. The section shows each GPU (`ready` / `down` / `wrong
  GPU`) and has a `start now` button. SSH is `user@100.103.49.100` with
  `~/.ssh/mira_gpu_ed25519` (`ssh gpu-3090`), never `leonfresh@`. The 3080 box
  (`ssh gpu`, 100.127.0.15) is a different machine.
- **Codex panel:** native sessions, skills, MCP tools and models — list, read,
  resume, toggle, call, save.
- No runtime build step or Node dependencies; the compiled Tailwind CSS is served with the app.

## Rebuild the brand CSS

The brand layer is built with the official pinned Tailwind standalone CLI v4.1.18:

```powershell
.\.orchestrator\tailwindcss-windows-x64.exe -i brand.css -o static\brand.min.css --minify
```

Run that command from `C:\Users\leonf\NextJs\orca-harness`. The input scans only `static/index.html`; Tailwind preflight is not imported, so the existing stylesheet remains authoritative.

## Start it

```
cd C:\Users\leonf\NextJs\orca-harness
start.cmd
```

Or: `python server.py --port 4340 --dir "C:\Users\leonf\NextJs\some-project"`.
Open <http://127.0.0.1:4340>. Set the workspace in the top bar (it is remembered).

## Setup wizard

On a machine without a working setup, Orca Harness opens a first-run wizard (also in
Settings > Run setup wizard). It checks that Codex CLI is installed and logged in
(`codex login status`), lists the profiles in your Codex home or creates a minimal
`<name>.config.toml` from a model your account can use, scans for a local model
server and saves the choice in `state.json`, asks for a workspace folder, and can test
both sides before finishing. Existing working setups skip it.

## Desktop window

`orca-app.cmd` opens the harness in its own WebView2 window through pywebview:
`pythonw orca_desktop.py` starts the server, waits for the page and shows it natively.
Closing the window stops the server it started. Needs `pip install pywebview` once and
the Edge WebView2 runtime (already on Windows 11).

## Portable Windows package

```
python packaging/build_portable.py
```

Builds `dist/Orca-Harness-win64.zip`: the official Python 3.12 embeddable runtime,
the app and an `Orca Harness.cmd` launcher, so testers do not install Python. They
still need Codex, a Codex profile and a local Qwen endpoint. `dist/` is gitignored.

One job at a time. **Stop** interrupts the turn with `turn/interrupt` and kills
the Worker.

## The Worker terminal

The harness owns the Worker launch so the real Codex TUI is the process doing the
work (`builder_run.py`, called through `builder-run.cmd`):

- The Orchestrator's developer instructions are rewritten **in memory** to call
  `orca-harness/builder-run.cmd` instead of `qwen-exec.cmd`, and to expect the async
  return. The profile on disk is untouched; if the launcher file is missing the
  swap is skipped.
- **One tab for everything.** A small dispatcher runs in a single Windows Terminal
  tab (title `qwen-hyper · orca-harness`) and reuses it for every step and every job.
  It is started lazily on the first Worker step and stays until you close it.
- **The step is asynchronous.** The Orchestrator's command returns at once with
  `[builder started]` — Codex kills a shell command after ~10 minutes, and holding
  it open for a whole Blender run is what left the TUI holding the folder lock (the
  744 stall). When the run's `task_complete` lands, a hidden watcher writes
  `.orchestrator/builder-report.md` and `.orchestrator/builder-result.json`, and the
  harness sends the Orchestrator a **new turn** with the report, the trace and this
  run's shots. The Orchestrator opens the shots, then accepts or writes the next task.
- **The second column mirrors the run** by rendering the session's own rollout into
  `.orchestrator/builder.log` in the shape the column understands (`exec` with the
  real command, `succeeded:`/`failed:` plus output, and `codex` narration). The
  terminal is the real process; the column is its live text.
- **Worker sessions are not routinely compacted.** The profile keeps only a high
  `model_auto_compact_token_limit` safety net (85% of the window) instead of a low
  routine limit that re-compacted the worker every step. Every builder result turn
  reports `Worker context: used / window · step N` from the rollout's own `token_count`
  event. The harness starts a **fresh Worker session** when that context passes
  `ORCH_FRESH_TOKENS` (default 45000), and the Orchestrator can also force one for the
  next step by writing an empty `.orchestrator/builder-fresh` before `builder-run`. A
  fresh Worker gets the Orchestrator's stand-alone task brief. Within a session, later
  steps of the same Orchestrator thread are `codex resume <session> ... "task"`; a new
  Orchestrator thread (or a workspace switch) also starts fresh. The trace prints
  `session <id> | resumed` or `new session`.
- **Watch live** in the Worker header opens a live Windows Terminal tab on
  `builder.log` on demand. Settings → **Worker terminal** turns the visible tab
  off; the step then runs headless and still streams into the right column.
- An orphaned Worker left by a crashed dispatcher is cleared before the next step,
  and helpers spawn with no console, so only one Worker tab can appear.

## Screenshot review

A step that produced screenshots is only accepted after the Orchestrator has actually
looked: when the Worker's result turn ends, the harness scans the Orchestrator's own
rollout for `view_image` calls on **this step's** PNGs. Fewer than two, and the
turn is not accepted — it is bounced back to the Orchestrator with the image paths and
an explicit instruction to open them and name the defects. The gate decision
(`shots`, `viewed`, `passed`, `bounced`) is written into the run record and shown
in the log. A bounced turn is never bounced twice.

## Codex-native behaviour (not reinvented)

The harness speaks the app-server JSON-RPC protocol and uses the engine's own
methods, so the semantics match the TUI:

- **Enter while a turn is running queues a steer** (`turn/steer` with the active
  turn id). Codex applies it after the next tool call; the card in the log starts
  as `STEER QUEUED` and flips to `STEER DELIVERED` when the user message enters the
  turn.
- **Esc sends it now**: `turn/interrupt`, then a new turn on the same thread with
  the text.
- **Ctrl+C / Stop** interrupts the turn.
- **Images** are attached as native `localImage` input items and passed to the
  model (paste, drop or the `+ image` button).
- **Sessions** are real Codex threads: list, read the full transcript, resume.
- **Skills** are Codex's own skill discovery: list, enable/disable
  (`skills/config/write`), and save a new `SKILL.md` under `~/.codex/skills`.
- **MCP tools** are Codex's own servers: list with schemas
  (`mcpServerStatus/list`), call one (`mcpServer/tool/call`), reload
  (`config/mcpServer/reload`).
- **Models** come from `model/list`; "use for next turn" changes the Orchestrator's
  model for subsequent turns.
- **Compact** calls `thread/compact/start` on the current thread.

Slash commands in the composer: `/status /sessions /skills /mcp /models /compact
/model <id> /steer <text> /now <text> /stop /help`.

## Layout of the run

- The app-server is started lazily on the first job and kept alive. Threads are
  persisted by Codex itself (under `CODEX_HOME`), so they survive a restart.
- The profile is read from `~/.codex/hyper-gpt.config.toml` (`--profile-file` to
  change it): model, effort, verbosity, approval policy, sandbox and
  `developer_instructions` are passed to `thread/start`. Director instructions are
  reloaded before each job/resume, so edits to the profile apply without restarting
  Orca Harness.
- `CODEX_HOME` is forced for the app-server so the Orchestrator cannot accidentally
  inherit the local model's home. `qwen-exec.cmd` still sets its own.
- Each job also leaves `runs/<timestamp>/` with `brief.md`, `run.json` (thread id,
  usage, status) and `events.jsonl` (the rendered transcript).

## The preview

- Files are served from the workspace root, so relative **and** root-relative
  assets work (`/ws/<path>` for the page; `/assets/x.png` falls through to the
  workspace).
- Auto target: the most recently modified `.html`/`.htm`, skipping `node_modules`,
  `.git`, `.next`, `dist`, `build`, `runs`, `_archive` and dot-directories. Images
  are listed in the picker too.
- An agent can point it explicitly by writing `.orchestrator/preview.json`:

```json
{ "file": "html/starraid-concept-plan.html" }
```

  or, for a running dev server:

```json
{ "url": "http://127.0.0.1:8123" }
```

- Pages that send `X-Frame-Options: DENY` cannot be framed; use **open**.

## Bottom bar

- **Context:** the input tokens the Orchestrator re-sends on the latest call, with the
  cached share drawn dimmer, against the model's reported context window.
- **Orchestrator TPS:** tokens per second of the last codex message (message timestamps +
  content token count), not the whole turn including tool waits.
- **qwen4 TPS:** live generation rate polled from the local vLLM Prometheus
  endpoint (default `http://127.0.0.1:8097/metrics`, `--metrics-url` to change).

## Endpoints

| Endpoint | Purpose |
|---|---|
| `GET /api/state` | workspace, job, usage, worker tail, preview, file lists |
| `GET /api/events` | SSE: job, native items, steer, worker, report, briefs, preview, media, metrics |
| `POST /api/run` | `{"brief":"...","attachments":[paths]}` |
| `POST /api/steer` | `{"text":"...","mode":"auto"|"now"}` |
| `POST /api/stop` | interrupt the active turn |
| `POST /api/workspace` | switch folder |
| `POST /api/upload` | raw image body, `X-Filename` header |
| `GET /api/native/account` | `account/read` + rate limits |
| `GET /api/native/models` | `model/list` |
| `GET /api/native/skills` | `skills/list` |
| `POST /api/native/skills/toggle` | enable/disable a skill |
| `POST /api/native/skills/save` | create a new `SKILL.md` |
| `GET /api/native/mcp` | MCP servers + tools |
| `POST /api/native/mcp/call` | call an MCP tool |
| `POST /api/native/mcp/reload` | reload MCP servers |
| `GET /api/native/threads` | native session list |
| `POST /api/native/thread/read` | read a native transcript |
| `POST /api/native/compact` | compact the current thread |
| `POST /api/native/model` | model for subsequent turns |
| `GET /api/jobs`, `GET /api/jobs/<id>` | harness run history |
| `GET /api/workflows` | visible workflows + active id |
| `POST /api/workflows` | `{"id":"<id>"}` select a workflow (empty = Standard) |
| `GET /api/farm/status` | which ComfyUI GPUs answer on `127.0.0.1:8188` / `:8190`, plus `enabled` / `starting` |
| `POST /api/farm/setting` | `{"enabled":true}` toggles Settings > GPU farm and loads both GPUs when on |
| `POST /api/farm/start` | start both ComfyUIs on the 3090 box + both SSH tunnels |
| `GET /ws/<path>` | workspace files (dotfiles/secrets blocked) |

## Notes

- The app-server is experimental in the CLI, so keep Codex updated; the protocol
  bundle can be inspected with `codex app-server generate-json-schema`.
- If the app-server exits, the harness restarts it on the next action; persisted
  threads remain available.

## Model servers

Settings -> **Model servers** finds local OpenAI-compatible endpoints:

- **detect** probes the ports model servers ship on (11434 Ollama, 1234 LM Studio,
  8000/8097/8098 vLLM, 8080/8096 llama.cpp, 5001, 5000) and adds any other local
  port whose owning process looks like a model server (`ollama`, `llama`, `vllm`,
  `lm studio`, `kobold`, `sglang`, ...). So a server on a non-standard port still
  shows up.
- **also scan the network** sweeps Tailscale peers and the local /24 (up to ~20 s).
- Every endpoint that answers is listed with the model ids it serves. Clicking one
  saves `{url, model}` in `state.json`; the next Worker task runs on it.

What gets used at launch (`builder_run.py`): it reads the saved choice and writes
`$CODEX_HOME/orch-builder.config.toml` with a `model_providers` entry for that base
URL, then runs `codex -p orch-builder -m <model>`. No choice means the original
`hyperqwen` / `qwen4` profile on 8097.

**The server must speak the OpenAI Responses API.** Codex CLI 0.177+ refuses
`wire_api = "chat"`, so the generated profile uses `wire_api = "responses"`. That
works on vLLM and on Ollama 0.13.3+ (stateless Responses). A server that only
offers `/v1/chat/completions` will list its models but the Worker will fail at
request time - check the version before blaming the harness.

On a fresh machine the Worker's Codex home is `~/.codex-orch` (or wherever
`ORCH_BUILDER_CODEX_HOME` points); it is never your hand-managed `~/.codex`.

## Worker terminal

Settings -> **Worker terminal** switches between the visible Windows Terminal tab
(`qwen-hyper * <job>`) and a hidden run. The Worker column streams the transcript
either way; the tab is only a window onto the same process, so hiding it costs
nothing.

### Vision model (optional, the eyes for shots)

The Worker is usually text-only and a local Orchestrator may be too, so Settings also
detects **vision** models (Qwen-VL, llava, moondream, minicpm-v, ...) and gives
them their own picker. They never appear in the Worker list, and the Worker never
appears there. When one is picked:

- every new screenshot is described before the Orchestrator's next turn, and the
  descriptions are added to that turn (and to `.orchestrator/shots-vision.json`);
- the eyes gate counts a described shot as a look, so an Orchestrator that cannot open
  images is not locked out of accepting a step;
- the vision server is called through the same OpenAI-compatible API
  (`/v1/chat/completions` with a data-URI image), so llama.cpp, vLLM and Ollama all
  work.

Steering the Orchestrator no longer wipes the Worker column: a resume (a steer or a
follow-up turn) keeps the transcript and appends `--- next step in this session ---`,
while a brand-new brief still starts clean.

## The live stream

Events reach the page over SSE (`/api/events`). Every event carries a monotonic
`seq` and is sent with `id:`, so a dropped connection resumes instead of replaying
from zero: the browser's `Last-Event-ID` wins over `?since`, the server answers with
`retry: 2000`, and the page keeps its own high-water mark (a server restart, which
resets the counter, is detected because the seq goes down). The page rebuilds a
closed EventSource itself, watches for 90 s of silence while a turn runs, and polls
`/api/state` every 5 s during a turn as a backstop. A reload should not be needed
to see the Orchestrator stream.

## Savings

In **Settings → Savings**, hover over, focus or tap an **i** for examples and trade-offs. Press Escape to dismiss the explanation. Moving the slider enables options from the top down and replaces any custom selection. All seven default to off.

**7/7 counts enabled options.** Shorter reports can reduce Astra input without changing the local output share. A file map can add input on a small task, and a local retry can increase Qwen output. Compare similar tasks and track both input and output before estimating savings.

| Feature | What it does |
|---------|--------------|
| Fresh trace | Scopes resumed Worker traces to the current step only, not the full history. |
| Compact reports | Trims repetitive tool output sent to the Orchestrator, preserving outcomes and evidence. |
| Selective shots | Deduplicates redundant screenshot evidence while keeping requested visual checks. |
| Task templates | Encourages shorter briefs when an existing template covers the check. |
| Local planning | Instructs the Orchestrator to delegate investigation to the Worker within the same brief. |
| Repo map | Adds up to 200 workspace paths to the Orchestrator's instructions to reduce repeated searches. |
| Local repair | Asks the Worker to try one targeted correction and recheck before reporting a failed check. |

Task templates, local planning and local repair guide the models through instructions. Local repair does not automatically restart a failed job.

**Restart required:** If the server is running an older build without the `/api/savings` endpoint, restart it once to enable the API. The UI will show a hint if the endpoint returns 404.

## Workflows

A workflow is a short playbook appended to the Orchestrator's instructions for the kind of work being done — for example the AI video pipeline (MiniMax H3 DWD UltraFrame at 720p on the 3090 + 5080, upscale afterwards). Pick one in **Settings → Workflow**; a change applies from the next turn, and the active workflow shows as a chip beside the model in the top bar. **Standard** adds nothing.

Each workflow is a Markdown file in `workflows/*.md` with a small front-matter header:

```
---
title: H3 video, 720p two-card farm
description: One line shown in the Workflow picker
owner: leonf
---
...instructions...
```

- The workflow id is the filename stem (`h3-video-720p`). Files without a `title:` header (such as a README) are ignored.
- `owner:` makes a workflow personal: it is listed and loaded only when the harness runs as that operating-system user (lowercased; `ORCH_OWNER` overrides it, comma-separated allows several). A personal workflow can therefore be committed to the public repo and stays hidden for everyone else. Without `owner:` the workflow is offered to every user.
- The selection is saved in `state.json` under `workflow`. A workflow that is deleted or hidden is ignored and the Orchestrator falls back to Standard.
- Files in this repo: `workflows/h3-video-720p.md` (personal, `owner: leonf`) — the MiniMax H3 + DWD UltraFrame 720p two-card video workflow.
