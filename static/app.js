"use strict";

const $ = (id) => document.getElementById(id);

const els = {
  workspace: $("workspace"), setWs: $("setWs"), modelChip: $("modelChip"),
  statusPill: $("statusPill"), timer: $("timer"), usage: $("usage"),
  codexToggle: $("codexToggle"), historyToggle: $("historyToggle"),
  previewToggle: $("previewToggle"),
  orchLog: $("orchLog"), orchEmpty: $("orchEmpty"), brief: $("brief"),
  runBtn: $("runBtn"), stopBtn: $("stopBtn"), composerHint: $("composerHint"),
  composer: $("composer"), attachBtn: $("attachBtn"), attachStrip: $("attachStrip"),
  fileInput: $("fileInput"), followupChip: $("followupChip"), followupLabel: $("followupLabel"),
  followupClear: $("followupClear"), directorSub: $("directorSub"), resumeBtn: $("resumeBtn"),
  workerLog: $("workerLog"), workerDot: $("workerDot"), followBtn: $("followBtn"),
  builderMeta: $("builderMeta"), bElapsed: $("bElapsed"), bLast: $("bLast"),
  bStall: $("bStall"), bRetry: $("bRetry"),
  paneBuilder: $("paneBuilder"), paneDirector: $("paneDirector"),
  paneTabBuilder: $("paneTabBuilder"), paneTabDirector: $("paneTabDirector"),
  clearWorker: $("clearWorker"), stopBuilder: $("stopBuilder"), slashMenu: $("slashMenu"),
  watchBuilder: $("watchBuilder"),
  reportBox: $("reportBox"), reportText: $("reportText"), reportClose: $("reportClose"),
  activityBar: $("activityBar"), activityText: $("activityText"), activityTimer: $("activityTimer"), activitySecondary: $("activitySecondary"),
  drawer: $("preview"), previewLabel: $("previewLabel"), previewSub: $("previewSub"),
  previewDot: $("previewDot"), autoPreview: $("autoPreview"),
  previewReload: $("previewReload"), previewExternal: $("previewExternal"),
  previewClose: $("previewClose"), previewPicker: $("previewPicker"),
  previewStamp: $("previewStamp"), previewFrame: $("previewFrame"), frameEmpty: $("frameEmpty"),
  previewImg: $("previewImg"), frameWrap: $("frameWrap"),
  drawerResize: $("drawerResize"),
  settingsToggle: $("settingsToggle"), settingsPanel: $("settingsPanel"), settingsClose: $("settingsClose"),
  setupOverlay: $("setupOverlay"), setupBody: $("setupBody"), setupProgress: $("setupProgress"),
  setupNext: $("setupNext"), setupBack: $("setupBack"), setupSkip: $("setupSkip"),
  setupClose: $("setupClose"), setupMsg: $("setupMsg"), openSetup: $("openSetup"),
  setModel: $("setModel"), setModelApply: $("setModelApply"), setModelCustom: $("setModelCustom"),
  setModelMsg: $("setModelMsg"), setWorkflow: $("setWorkflow"), setWorkflowApply: $("setWorkflowApply"),
  setWorkflowMsg: $("setWorkflowMsg"), workflowChip: $("workflowChip"),
  setSkins: $("setSkins"), setFlow: $("setFlow"), setLocalUrl: $("setLocalUrl"),
  setLocalProbe: $("setLocalProbe"), setLocalList: $("setLocalList"),
  setLocalNetwork: $("setLocalNetwork"), setLocalSaved: $("setLocalSaved"),
  setVisionList: $("setVisionList"), setVisionSaved: $("setVisionSaved"),
  setBuilderTerminal: $("setBuilderTerminal"),
  setFarm: $("setFarm"), setFarmStart: $("setFarmStart"), setFarmMsg: $("setFarmMsg"),
  setUpdateMsg: $("setUpdateMsg"), setUpdateBtn: $("setUpdateBtn"),
  setUpdateLink: $("setUpdateLink"),
  savingsSlider: $("savingsSlider"), savingsCount: $("savingsCount"), savingsMsg: $("savingsMsg"),
  mediaRail: $("mediaRail"), railItems: $("railItems"),
  historyPanel: $("historyPanel"), historyList: $("historyList"),
  historyClose: $("historyClose"), historyLive: $("historyLive"),
  codexPanel: $("codexPanel"), codexClose: $("codexClose"),
  cxTabs: $("cxTabs"), cxSub: $("cxSub"), cxCompact: $("cxCompact"),
  cxStatus: $("cxStatus"), cxStatusBody: $("cxStatusBody"), cxRefreshStatus: $("cxRefreshStatus"),
  cxSessions: $("cxSessions"), cxSessionList: $("cxSessionList"), cxRefreshSessions: $("cxRefreshSessions"),
  cxSkills: $("cxSkills"), cxSkillList: $("cxSkillList"), cxRefreshSkills: $("cxRefreshSkills"),
  cxSkillName: $("cxSkillName"), cxSkillDesc: $("cxSkillDesc"), cxSkillBody: $("cxSkillBody"),
  cxSkillSave: $("cxSkillSave"), cxSkillMsg: $("cxSkillMsg"),
  cxTools: $("cxTools"), cxToolsBody: $("cxToolsBody"), cxRefreshTools: $("cxRefreshTools"),
  cxReloadMcp: $("cxReloadMcp"),
  cxModels: $("cxModels"), cxModelList: $("cxModelList"), cxRefreshModels: $("cxRefreshModels"),
  sbJob: $("sbJob"), sbTime: $("sbTime"), ctxTotal: $("ctxTotal"), ctxFresh: $("ctxFresh"),
  ctxText: $("ctxText"), sbDirTps: $("sbDirTps"), sbBuilderTps: $("sbBuilderTps"),
  sbWin: $("sbWin"), sbLimits: $("sbLimits"), tooltip: $("tooltip"),
  flowbar: $("flowbar"), flowState: $("flowState"),
  flowYou: $("flowYou"), flowDirector: $("flowDirector"), flowBuilder: $("flowBuilder"),
};

const ui = {
  running: false,
  job: null,
  startedAt: 0,
  seen: new Set(),
  preview: null,
  lastPreviewKey: "",
  lastRefresh: 0,
  autoOpenAllowed: true,
  follow: true,
  workerText: "",
  workerOpen: new Set(),
  // "" = live (the running job). A job id = pinned: that job's log and report stay on
  // screen and the live stream must not repaint them (Leon 2026-12-14).
  pinnedJob: "",
  jobsSeen: [],
  // Builder step readout (Leon 2026-12-14: one tab, no job strip, show elapsed and last output).
  stepStartedAt: 0,
  lastOutputAt: 0,
  stepJobId: "",
  timerId: 0,
  attachments: [],
  historyMode: false,
  freshSession: false,
  slashIndex: 0,
  steerThread: null,
  pendingTurnSeq: 0,
  pendingTurnId: null,
  steerCardBubbleId: null,
  contextWindow: 60000,
  metrics: null,
  cxTab: "status",
  flow: "idle",
  flowTimer: 0,
  liveRestored: null,
  lastSeq: 0,
  lastEventAt: Date.now(),
  activity: { mode: "", label: "", secondary: "", turnStart: 0, timerId: 0 },
}

const SAVINGS_KEYS = ["freshTrace", "compactReports", "selectiveShots", "taskTemplates", "localPlanning", "repoMap", "localRepair"];

async function loadSavings() {
  if (!els.savingsSlider) return;
  try {
    const res = await fetch("/api/savings", { cache: "no-store" });
    if (!res.ok) {
      if (res.status === 404) {
        els.savingsMsg.textContent = "Restart the server to enable Savings.";
        els.savingsMsg.className = "hint text-[10px] text-amber-400 mt-1";
      } else {
        els.savingsMsg.textContent = "Could not load savings settings.";
        els.savingsMsg.className = "hint text-[10px] text-red-400 mt-1";
      }
      return;
    }
    const data = await res.json();
    const flags = data.savings || {};
    // Set checkboxes to match saved flags
    const cbs = document.querySelectorAll(".savings-cb");
    cbs.forEach(cb => {
      const key = cb.dataset.key;
      cb.checked = !!flags[key];
    });
    syncSavingsSlider();
    els.savingsMsg.textContent = "";
  } catch (err) {
    els.savingsMsg.textContent = "Could not reach savings API.";
    els.savingsMsg.className = "hint text-[10px] text-red-400 mt-1";
  }
}

async function saveSavings() {
  if (!els.savingsSlider) return;
  const flags = {};
  document.querySelectorAll(".savings-cb").forEach(cb => {
    flags[cb.dataset.key] = cb.checked;
  });
  els.savingsMsg.textContent = "Saving...";
  els.savingsMsg.className = "hint text-[10px] text-slate-400 mt-1";
  try {
    const res = await fetch("/api/savings", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(flags),
    });
    if (!res.ok) {
      if (res.status === 404) {
        els.savingsMsg.textContent = "Restart the server to enable Savings.";
        els.savingsMsg.className = "hint text-[10px] text-amber-400 mt-1";
      } else {
        els.savingsMsg.textContent = "Save failed. Try again.";
        els.savingsMsg.className = "hint text-[10px] text-red-400 mt-1";
      }
      return;
    }
    els.savingsMsg.textContent = "Saved.";
    els.savingsMsg.className = "hint text-[10px] text-mint-400 mt-1";
    setTimeout(() => { els.savingsMsg.textContent = ""; }, 2000);
  } catch (err) {
    els.savingsMsg.textContent = "Network error saving.";
    els.savingsMsg.className = "hint text-[10px] text-red-400 mt-1";
  }
}

function syncSavingsSlider() {
  const cbs = document.querySelectorAll(".savings-cb");
  let count = 0;
  cbs.forEach(cb => { if (cb.checked) count++; });
  els.savingsSlider.value = count;
  els.savingsSlider.setAttribute("aria-valuenow", count);
  els.savingsCount.textContent = count + "/7";
}

function syncSavingsSwitches() {
  // Slider sets first N checkboxes in order
  const n = parseInt(els.savingsSlider.value, 10);
  const cbs = document.querySelectorAll(".savings-cb");
  cbs.forEach((cb, i) => { cb.checked = i < n; });
  els.savingsSlider.setAttribute("aria-valuenow", n);
  els.savingsCount.textContent = n + "/7";
  saveSavings();
}

const savingsHelp = {
  freshTrace: "When the Worker resumes, Orca checks the new part of its log for repeated calls and errors. Earlier attempts stay on disk. This does not reset the model's context.",
  compactReports: "Orca trims long Worker reports before the Orchestrator reads them. It prioritizes errors and test evidence. Reports under 4,096 characters pass through unchanged.",
  selectiveShots: "Orca filters duplicate screenshots and limits extra images on routine steps. Required visual reviews keep the full set, so those steps may cost the same.",
  taskTemplates: "For repeated checks, the Orchestrator can refer to an existing template instead of rewriting the steps. This helps only when a suitable template exists.",
  localPlanning: "Asks the Worker to investigate files and plan the edits. The Orchestrator still makes design decisions and reviews the result. Useful when exploration takes many calls.",
  repoMap: "Adds up to 200 workspace paths to the Orchestrator's instructions. This can avoid directory searches, but adds input tokens when the file is already known.",
  localRepair: "Asks the Worker to make one targeted fix and retest before reporting a failed check. This can avoid a round trip to the Orchestrator at the cost of more local work.",
};

function addSavingsHelp(cb) {
  const label = cb.closest("label");
  const row = document.createElement("div");
  row.className = "savings-row";
  const help = document.createElement("div");
  help.className = "savings-help";
  const button = document.createElement("button");
  button.type = "button";
  button.textContent = "i";
  button.setAttribute("aria-label", "About " + cb.getAttribute("aria-label"));
  const tip = document.createElement("span");
  tip.id = "tip-" + cb.dataset.key;
  tip.setAttribute("role", "tooltip");
  tip.textContent = savingsHelp[cb.dataset.key];
  button.setAttribute("aria-describedby", tip.id);
  cb.setAttribute("aria-describedby", tip.id);
  label.before(row);
  help.append(button, tip);
  row.append(label, help);

  function show() {
    document.querySelectorAll(".savings-help:focus-within, .savings-help:hover").forEach(other => {
      if (other !== help) other.classList.add("dismissed");
    });
    help.classList.remove("dismissed");
    const top = row.closest(".settings-body").getBoundingClientRect().top;
    help.classList.toggle("below", row.getBoundingClientRect().top - top < tip.offsetHeight);
  }
  button.addEventListener("mouseenter", show);
  button.addEventListener("focus", show);
  button.addEventListener("click", () => { button.focus(); show(); });
}

// Wire savings controls
if (els.savingsSlider) {
  els.savingsSlider.addEventListener("input", syncSavingsSwitches);
  document.querySelectorAll(".savings-cb").forEach(cb => {
    addSavingsHelp(cb);
    cb.addEventListener("change", () => {
      syncSavingsSlider();
      saveSavings();
    });
  });
};

const ANSI = /\x1b(?:\[[0-9;?]*[ -\/]*[@-~]|\][^\x07]*\x07)/g;

// ------------------------------------------------------------------ helpers
function fmtNum(n) {
  n = Number(n) || 0;
  if (n >= 1e9) return (n / 1e9).toFixed(1) + "B";
  if (n >= 1e6) return (n / 1e6).toFixed(n >= 1e7 ? 0 : 1) + "M";
  if (n >= 1e3) return (n / 1e3).toFixed(n >= 1e4 ? 0 : 1) + "k";
  return String(n);
}

function fmtClock(seconds) {
  const s = Math.max(0, Math.floor(seconds));
  const m = Math.floor(s / 60);
  const h = Math.floor(m / 60);
  if (h) return `${h}:${String(m % 60).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
  return `${String(m).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
}

// ------------------------------------------------------------------ activity bar
function detectActivity() {
  const a = ui.activity;
  if (!ui.running || !ui.startedAt || !ui.workerText?.trim()) { clearActivity(); return; }
  if (!a.turnStart) a.turnStart = Date.now();

  const lines = (ui.workerText || "").replace(/\r\n?/g, "\n").split("\n");
  const isRole = (line) => /^(thinking|exec|codex|user|tokens used)\s*$/.test(line.trim());
  let latest = null;
  let latestIndex = -1;
  for (let i = lines.length - 1; i >= 0; i--) {
    if (isRole(lines[i])) {
      latest = lines[i].trim();
      latestIndex = i;
      break;
    }
  }

  let mode = "working";
  let label = "Working";
  let secondary = "Waiting for a Worker update.";
  let detail = "";

  if (latest === "thinking") {
    mode = "thinking";
    label = "Thinking";
    const after = [];
    for (let i = latestIndex + 1; i < lines.length; i++) {
      if (isRole(lines[i])) break;
      const text = lines[i].trim();
      if (text) after.push(text);
    }
    detail = after.join(" ");
    secondary = detail
      ? detail.length > 180 ? detail.slice(0, 177) + "..." : detail
      : "Processing the Worker plan.";
  } else if (latest === "exec") {
    mode = "exec";
    label = "Running tool";
    for (let i = latestIndex + 1; i < lines.length; i++) {
      if (isRole(lines[i])) break;
      const text = lines[i].trim();
      if (text) {
        detail = text;
        break;
      }
    }
    secondary = detail ? detail : "Running the requested Worker tool.";
  } else if (latest === "codex") {
    mode = "codex";
    label = "Working";
    secondary = "Generating the Worker response.";
  }

  a.mode = mode;
  a.label = label;
  a.secondary = secondary;
  els.activityText.textContent = label;
  els.activitySecondary.textContent = secondary;
  els.activityBar.hidden = false;

  if (!document.getElementById("activityEsc")) {
    const escEl = document.createElement("span");
    escEl.id = "activityEsc";
    escEl.className = "activity-esc";
    escEl.textContent = " \u2022 Esc to interrupt";
    els.activityTimer.parentNode.appendChild(escEl);
  }

  if (!a.timerId) {
    a.timerId = setInterval(() => {
      if (!ui.activity.turnStart) return;
      const elapsed = (Date.now() - ui.activity.turnStart) / 1000;
      els.activityTimer.textContent = fmtClock(elapsed);
    }, 1000);
  }
  els.activityTimer.textContent = fmtClock((Date.now() - ui.activity.turnStart) / 1000);
}

function clearActivity() {
  const a = ui.activity;
  a.mode = "";
  a.label = "";
  a.secondary = "";
  a.turnStart = 0;
  if (a.timerId) { clearInterval(a.timerId); a.timerId = 0; }
  els.activityBar.hidden = true;
  els.activityText.textContent = "";
  els.activityTimer.textContent = "";
  els.activitySecondary.textContent = "";
  const escEl = document.getElementById("activityEsc");
  if (escEl) escEl.remove();
}

function escapeHtml(s) {
  return String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

// ------------------------------------------------------------------ markdown
// A small, safe markdown subset: headings, paragraphs, lists, tables, fenced
// code, blockquotes, hr, bold/italic/strike, inline code, http(s) links and
// local file links/images. Local paths (C:\..., C:/..., file:///...) go through
// /local/, which the server serves only for media inside the allowed roots.
function localMediaUrl(url) {
  const raw = String(url || "").trim();
  if (/^https?:\/\//i.test(raw)) return raw;
  const p = raw.replace(/^file:\/\/\/?/i, "").replace(/\\/g, "/");
  if (/^[A-Za-z]:\//.test(p)) return "/local/" + p;
  return null;
}

const IMG_URL_RE = /\.(png|jpe?g|webp|gif|avif|bmp|svg)(?:[?#].*)?$/i;

function mdInline(text) {
  let s = escapeHtml(text);
  s = s.replace(/`([^`\n]+)`/g, (_, code) => `<code>${code}</code>`);
  s = s.replace(/!\[([^\]]*)\]\(([^)\s]+)\)/g, (match, alt, url) => {
    const src = localMediaUrl(url);
    if (!src) return match;
    return `<button type="button" class="director-image-button md-image-button" data-preview-src="${src}" data-preview-label="${escapeHtml(alt || src)}" title="Preview ${escapeHtml(alt || src)}" aria-label="Preview ${escapeHtml(alt || src)} in Preview pane"><img src="${src}" alt="${alt}" loading="lazy"></button>`;
  });
  s = s.replace(/\[([^\]]+)\]\(([^)\s]+)\)/g, (match, label, url) => {
    const href = localMediaUrl(url);
    if (!href) return match;
    // A local picture opens in Preview rather than competing with a new tab.
    if (IMG_URL_RE.test(href)) {
      return `<button type="button" class="director-image-button md-image-button" data-preview-src="${href}" data-preview-label="${escapeHtml(label)}" title="Preview ${escapeHtml(label)}" aria-label="Preview ${escapeHtml(label)} in Preview pane"><img src="${href}" alt="${label}" loading="lazy"></button>`;
    }
    return `<a href="${href}" target="_blank" rel="noreferrer noopener">${label}</a>`;
  });
  s = s.replace(/\*\*([^*\n]+)\*\*/g, "<strong>$1</strong>");
  s = s.replace(/__([^_\n]+)__/g, "<strong>$1</strong>");
  s = s.replace(/(^|[^*])\*([^*\n]+)\*/g, "$1<em>$2</em>");
  s = s.replace(/~~([^~\n]+)~~/g, "<del>$1</del>");
  return s;
}

function mdToHtml(src) {
  const lines = String(src || "").replace(/\r\n?/g, "\n").split("\n");
  const out = [];
  let i = 0;

  const isTableSep = (line) => {
    const t = line.trim();
    if (!t.includes("|") || !t.includes("-")) return false;
    return /^\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)+\|?$/.test(t);
  };
  const splitRow = (line) =>
    line.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map((c) => c.trim());
  const alignOf = (line) => splitRow(line).map((c) => {
    const left = c.startsWith(":"), right = c.endsWith(":");
    return left && right ? "center" : right ? "right" : left ? "left" : "";
  });
  const isBlockStart = (k) =>
    /^\s*(#{1,6}\s|```|>\s?|[-*+]\s|\d+\.\s)/.test(lines[k]) ||
    isTableSep(lines[k]) ||
    (lines[k].includes("|") && k + 1 < lines.length && isTableSep(lines[k + 1]));

  while (i < lines.length) {
    const line = lines[i];
    if (/^\s*$/.test(line)) { i++; continue; }

    const fence = line.match(/^\s*```(\w*)\s*$/);
    if (fence) {
      i++;
      const buf = [];
      while (i < lines.length && !/^\s*```\s*$/.test(lines[i])) buf.push(lines[i++]);
      i++;
      out.push(`<pre class="md-code"><code>${escapeHtml(buf.join("\n"))}</code></pre>`);
      continue;
    }

    const heading = line.match(/^(#{1,6})\s+(.*)$/);
    if (heading) {
      const n = heading[1].length;
      out.push(`<h${n}>${mdInline(heading[2])}</h${n}>`);
      i++;
      continue;
    }

    if (/^\s*([-*_])\s*(\1\s*){2,}$/.test(line)) { out.push("<hr>"); i++; continue; }

    if (line.includes("|") && i + 1 < lines.length && isTableSep(lines[i + 1])) {
      const head = splitRow(line);
      const aligns = alignOf(lines[i + 1]);
      i += 2;
      const rows = [];
      while (i < lines.length && lines[i].includes("|") && !/^\s*$/.test(lines[i])) {
        rows.push(splitRow(lines[i++]));
      }
      const cell = (tag, text, k) =>
        `<${tag}${aligns[k] ? ` style="text-align:${aligns[k]}"` : ""}>${mdInline(text || "")}</${tag}>`;
      const thead = head.map((c, k) => cell("th", c, k)).join("");
      const tbody = rows.map((r) => `<tr>${r.map((c, k) => cell("td", c, k)).join("")}</tr>`).join("");
      out.push(`<div class="md-tablewrap"><table><thead><tr>${thead}</tr></thead><tbody>${tbody}</tbody></table></div>`);
      continue;
    }

    if (/^\s*>\s?/.test(line)) {
      const buf = [];
      while (i < lines.length && /^\s*>\s?/.test(lines[i])) {
        buf.push(lines[i++].replace(/^\s*>\s?/, ""));
      }
      out.push(`<blockquote>${mdToHtml(buf.join("\n"))}</blockquote>`);
      continue;
    }

    if (/^\s*([-*+]|\d+\.)\s+/.test(line)) {
      const ordered = /^\s*\d+\./.test(line);
      const items = [];
      while (i < lines.length && /^\s*([-*+]|\d+\.)\s+/.test(lines[i])) {
        items.push(lines[i++].replace(/^\s*([-*+]|\d+\.)\s+/, ""));
      }
      const tag = ordered ? "ol" : "ul";
      out.push(`<${tag}>${items.map((it) => `<li>${mdInline(it)}</li>`).join("")}</${tag}>`);
      continue;
    }

    const buf = [line];
    i++;
    while (i < lines.length && !/^\s*$/.test(lines[i]) && !isBlockStart(i)) {
      buf.push(lines[i++]);
    }
    out.push(`<p>${buf.map(mdInline).join("<br>")}</p>`);
  }
  return out.join("");
}

function prettyCommand(cmd) {
  if (!cmd) return "";
  const marker = " -Command ";
  const idx = cmd.indexOf(marker);
  let out = idx >= 0 ? cmd.slice(idx + marker.length) : cmd;
  if ((out.startsWith("'") && out.endsWith("'")) || (out.startsWith('"') && out.endsWith('"'))) {
    out = out.slice(1, -1);
  }
  return out.replace(/\\n/g, "\n").replace(/\\"/g, '"');
}

function prettyJson(value, cap = 40000) {
  let text;
  try { text = JSON.stringify(value, null, 2); } catch { text = String(value); }
  return text.length > cap ? text.slice(0, cap) + "\n… truncated" : text;
}

function ago(seconds) {
  if (!seconds) return "";
  const diff = Math.max(0, Date.now() / 1000 - seconds);
  if (diff < 90) return "just now";
  if (diff < 3600) return Math.round(diff / 60) + " min ago";
  if (diff < 86400) return Math.round(diff / 3600) + " h ago";
  return Math.round(diff / 86400) + " d ago";
}

// ------------------------------------------------------------------ tooltip
let tipTimer = 0;
let tipTarget = null;

function showTip(target, x, y) {
  const text = target.getAttribute("data-tip") || "";
  if (!text) return;
  const label = target.getAttribute("data-tiplabel") || "";
  els.tooltip.innerHTML = (label ? `<div class="tt-head">${escapeHtml(label)}</div>` : "") + escapeHtml(text);
  els.tooltip.hidden = false;
  const pad = 14;
  const rect = els.tooltip.getBoundingClientRect();
  let left = x + pad;
  let top = y + pad;
  if (left + rect.width > window.innerWidth - 8) left = Math.max(8, window.innerWidth - rect.width - 8);
  if (top + rect.height > window.innerHeight - 8) top = Math.max(8, y - rect.height - pad);
  els.tooltip.style.left = left + "px";
  els.tooltip.style.top = top + "px";
}

function hideTip() {
  clearTimeout(tipTimer);
  tipTimer = 0;
  tipTarget = null;
  els.tooltip.hidden = true;
}

document.addEventListener("mouseover", (e) => {
  const target = e.target.closest("[data-tip]");
  if (!target || target === tipTarget) return;
  hideTip();
  tipTarget = target;
  const x = e.clientX, y = e.clientY;
  tipTimer = setTimeout(() => { if (tipTarget === target) showTip(target, x, y); }, 180);
});
document.addEventListener("mousemove", (e) => {
  if (tipTarget && !els.tooltip.hidden) showTip(tipTarget, e.clientX, e.clientY);
});
document.addEventListener("mouseout", (e) => {
  const target = e.target.closest("[data-tip]");
  if (!target) return;
  if (!e.relatedTarget || !target.contains(e.relatedTarget)) hideTip();
});
document.addEventListener("scroll", hideTip, true);
window.addEventListener("blur", hideTip);

// -------------------------------------------------------------------- job UI
const FLOW_LABEL = {
  idle: "idle · waiting for a brief",
  brief: "brief in · orchestrator reading it",
  plan: "orchestrator writing the task file",
  build: "worker working · qwen4",
  report: "report back · orchestrator reviewing",
  reply: "reply · orchestrator answering you",
};
const FLOW_NODES = {
  idle: [], brief: ["you", "orchestrator"], plan: ["orchestrator"],
  build: ["orchestrator", "worker"], report: ["worker", "orchestrator"],
  reply: ["orchestrator", "you"],
};
function setFlow(state) {
  const s = FLOW_LABEL[state] ? state : "idle";
  ui.flow = s;
  if (!els.flowbar) return;
  els.flowbar.dataset.flow = s;
  if (els.flowState) els.flowState.textContent = FLOW_LABEL[s];
  const on = new Set(FLOW_NODES[s]);
  if (els.flowYou) els.flowYou.classList.toggle("on", on.has("you"));
  if (els.flowDirector) els.flowDirector.classList.toggle("on", on.has("orchestrator"));
  if (els.flowBuilder) els.flowBuilder.classList.toggle("on", on.has("worker"));
}

function setStatus(status) {
  const pill = els.statusPill;
  const known = ["idle", "starting", "running", "stopping", "done", "stopped", "error", "gated"];
  const cls = known.includes(status) ? status : "idle";
  pill.className = "pill " + cls;
  pill.textContent = status || "idle";
  ui.running = status === "running" || status === "starting" || status === "stopping";
  els.runBtn.disabled = false; // Enter still queues while running
  els.runBtn.textContent = "Send";
  els.stopBtn.hidden = !ui.running;
  els.sbJob.className = "sb-job " + (status || "");
  els.sbJob.textContent = status || "idle";
  if (ui.running) {
    if (!ui.timerId) {
      ui.timerId = setInterval(() => {
        if (!ui.startedAt) return;
        const text = fmtClock((Date.now() - ui.startedAt) / 1000);
        els.timer.textContent = text;
        els.sbTime.textContent = text;
        detectActivity();
      }, 500);
    }
  } else {
    clearInterval(ui.timerId);
    ui.timerId = 0;
    els.timer.textContent = "";
    els.sbTime.textContent = "";
  }
}

function updateUsage(usage) {
  const u = usage || {};
  const total = u.input_tokens || 0;
  const cached = u.cached_input_tokens || 0;
  const fresh = Math.max(0, total - cached);
  els.usage.innerHTML =
    `<span>in <b title="input tokens on the latest call, cached included">${fmtNum(total)}</b></span>` +
    `<span>cached <b title="cache hits, billed cheaper">${fmtNum(cached)}</b></span>` +
    `<span>out <b title="output + reasoning tokens">${fmtNum(u.output_tokens || 0)}</b></span>`;
  const win = ui.contextWindow || 60000;
  const totalPct = Math.min(100, (total / win) * 100);
  const freshPct = Math.min(100, (fresh / win) * 100);
  els.ctxTotal.style.width = totalPct + "%";
  els.ctxFresh.style.width = freshPct + "%";
  els.ctxText.textContent = `${fmtNum(total)} / ${fmtNum(win)}`;
  els.ctxText.parentElement.title =
    `${total.toLocaleString()} input tokens on the latest call · ${fmtNum(cached)} cached ` +
    `(${total ? Math.round((cached / total) * 100) : 0}%) · ${fmtNum(fresh)} fresh · window ${fmtNum(win)}`;
}

function updateMetrics(metrics) {
  if (!metrics) return;
  ui.metrics = metrics;
  if (metrics.ok) {
    const idle = metrics.idle === true;
    const prefill = metrics.working === true && ui.flow === "build";
    els.sbBuilderTps.textContent = prefill ? "working…"
      : idle ? "idle" : metrics.tps == null ? "—" : `${metrics.tps} tok/s`;
    els.sbBuilderTps.title = `vLLM generation rate over the last ~6s from ${metrics.source}` +
      (metrics.working ? " · job running, Worker inside a command" : "") +
      (metrics.running != null ? ` · ${metrics.running} request(s) running` : "");
    els.sbBuilderTps.style.color = prefill ? "var(--amber)"
      : !idle && metrics.tps > 0 ? "var(--green)" : "var(--muted)";
  } else {
    els.sbBuilderTps.textContent = "—";
    els.sbBuilderTps.title = `metrics endpoint unreachable (${metrics.source}) — the 3090 may be off`;
    els.sbBuilderTps.style.color = "var(--muted)";
  }
}

function updateDirectorTps() {
  const tps = ui.job && ui.job.tps;
  els.sbDirTps.textContent = tps ? `${tps} tok/s` : "—";
  els.sbDirTps.title = tps ? "Orchestrator output tokens over the last turn's wall time" : "no turn measured yet";
}

function updateWin() {
  els.sbWin.textContent = `${fmtNum(ui.contextWindow)} window`;
  els.composerHint.textContent = ui.steerThread
    ? "follow-up · Enter queues, Esc sends now"
    : ui.running
      ? "Enter queues · Esc interrupts"
      : `Reply to continue · ${fmtNum(ui.contextWindow)} window`;
}

function fmtReset(ts) {
  if (!ts) return "";
  try { return new Date(ts * 1000).toLocaleString(); } catch { return ""; }
}

function updateLimits(limits) {
  ui.limits = limits || null;
  const el = els.sbLimits;
  if (!el) return;
  if (!limits || limits.primaryUsed == null) {
    el.textContent = "5h — · wk —";
    el.title = "ChatGPT plan usage: waiting for the app-server";
    el.classList.remove("sb-hot");
    return;
  }
  const p = Math.round(limits.primaryUsed);
  const s = Math.round(limits.secondaryUsed || 0);
  el.textContent = `5h ${p}% · wk ${s}%`;
  el.title =
    `ChatGPT ${limits.plan || "plan"} usage — ` +
    `5-hour window: ${p}% used${limits.primaryResets ? ` (resets ${fmtReset(limits.primaryResets)})` : ""}; ` +
    `weekly window: ${s}% used${limits.secondaryResets ? ` (resets ${fmtReset(limits.secondaryResets)})` : ""}`;
  el.classList.toggle("sb-hot", p >= 80 || s >= 80);
}

// ------------------------------------------------------------------ orch log
function clearOrch() {
  els.orchLog.querySelectorAll(".msg, .cmd, .toolcard, .briefcard, .history-banner, .steercard, .imgcard, .cont-divider, .turnarchive")
    .forEach((n) => n.remove());
  els.orchEmpty.style.display = "";
  ui.historyMode = false;
  els.directorSub.textContent = "plans · delegates · never edits";
  if (els.resumeBtn) els.resumeBtn.hidden = true;
}

function hideEmpty() {
  els.orchEmpty.style.display = "none";
}

function appendDivider(text) {
  hideEmpty();
  const div = document.createElement("div");
  div.className = "cont-divider";
  div.textContent = text;
  els.orchLog.appendChild(div);
  scrollOrch();
}

function scrollOrch() {
  els.orchLog.scrollTop = els.orchLog.scrollHeight;
}

// The queue: a job sent while the builder is busy waits its turn (one GPU, one
// builder). It shows as one line until it starts, then that line goes away and the
// normal job-start path takes over (Leon 2026-12-14).
function addQueued(job) {
  if (!job || !job.id) return;
  const id = CSS.escape(String(job.id));
  if (document.querySelector(`#orchLog .msg.queued[data-job="${id}"]`)) return;
  const div = addLine("queued", "queued \u00b7 " + (job.label || job.brief || job.id) +
                             " \u2014 starts when the current job finishes");
  div.dataset.job = String(job.id);
}

function dropQueued(job) {
  const sel = job && job.id
    ? `#orchLog .msg.queued[data-job="${CSS.escape(String(job.id))}"]`
    : "#orchLog .msg.queued";
  for (const el of document.querySelectorAll(sel)) el.remove();
}

function addLine(kind, text) {
  hideEmpty();
  const div = document.createElement("div");
  div.className = "msg " + kind;
  if (kind === "director") {
    div.classList.add("md");
    div.innerHTML = mdToHtml(text);
  } else {
    div.textContent = text;
  }
  els.orchLog.appendChild(div);
  scrollOrch();
  return div;
}

function addCommand(item) {
  const existing = document.querySelector(`.cmd[data-id="${CSS.escape(String(item.id || ""))}"]`);
  const cmdText = item.command || "";
  if (existing) {
    const out = existing.querySelector("pre.out");
    if (out && item.output) out.textContent = item.output;
    const exit = existing.querySelector(".exit");
    if (exit) {
      exit.className = "exit " + (item.status === "in_progress" ? "run" : (item.exit_code === 0 ? "ok" : "bad"));
      exit.textContent = item.status === "in_progress" ? "running" : `exit ${item.exit_code}`;
    }
    if (cmdText) existing.dataset.tip = prettyCommand(cmdText);
    return;
  }
  const runningNow = item.status === "in_progress";
  const d = document.createElement("details");
  d.className = "cmd";
  d.dataset.id = item.id || "";
  d.open = false;                        // a new shell box is always minimized (Leon, 2026-12-13)
  d.dataset.tip = prettyCommand(cmdText);
  d.dataset.tiplabel = "FULL COMMAND";
  d.innerHTML =
    `<summary><span class="cmdlabel">shell</span><span class="cmdname"></span>` +
    `<span class="exit ${runningNow ? "run" : (item.exit_code === 0 ? "ok" : "bad")}">` +
    `${runningNow ? "running" : "exit " + item.exit_code}</span></summary>` +
    `<pre class="cmdfull"></pre><pre class="out"></pre>`;
  d.querySelector(".cmdname").textContent = prettyCommand(cmdText).split("\n")[0].slice(0, 300);
  d.querySelector(".cmdfull").textContent = "$ " + prettyCommand(cmdText);
  if (item.output) d.querySelector(".out").textContent = item.output;
  hideEmpty();
  els.orchLog.appendChild(d);
  scrollOrch();
}

function commandDelta(id, text) {
  let d = document.querySelector(`.cmd[data-id="${CSS.escape(String(id || ""))}"]`);
  if (!d) return;
  let out = d.querySelector("pre.out");
  if (!out) { out = document.createElement("pre"); out.className = "out"; d.appendChild(out); }
  out.textContent += text;
  scrollOrch();
}

function diffBlock(changes) {
  const box = document.createElement("div");
  box.className = "diff";
  for (const change of changes || []) {
    const head = document.createElement("span");
    head.textContent = `--- ${change.path || change.file || "file"} (${change.kind || change.type || "change"})`;
    head.style.color = "#8fb3dd";
    box.appendChild(head);
    const diff = String(change.diff || change.patch || change.unifiedDiff || "");
    if (!diff) continue;
    for (const line of diff.split("\n")) {
      const row = document.createElement(line.startsWith("-") ? "del" : line.startsWith("+") ? "ins" : "span");
      row.textContent = line;
      box.appendChild(row);
    }
  }
  return box;
}

function toolSummary(item) {
  const raw = item.raw || {};
  if (item.item_type === "fileChange" && Array.isArray(raw.changes)) {
    return raw.changes.map((c) => c.path || c.file).filter(Boolean).join(", ");
  }
  if (item.item_type === "mcpToolCall") return `${raw.server || "mcp"} · ${raw.tool || ""}`;
  if (item.item_type === "webSearch") return raw.query || "";
  if (item.item_type === "imageGeneration") return raw.savedPath || raw.revisedPrompt || "image";
  if (item.item_type === "imageView") return raw.path || "image";
  return raw.command || raw.path || raw.file || raw.query || raw.name || raw.tool ||
    raw.recipient || raw.server || raw.text ||
    (raw.arguments ? JSON.stringify(raw.arguments).slice(0, 200) : "");
}

function toolTypeLabel(item) {
  const map = {
    fileChange: "file change", mcpToolCall: "mcp call", webSearch: "web search",
    imageGeneration: "image", imageView: "image", plan: "plan",
    dynamicToolCall: "tool", collabAgentToolCall: "agent", subAgentActivity: "agent",
    sleep: "sleep", enteredReviewMode: "review", exitedReviewMode: "review",
    contextCompaction: "compact",
  };
  return map[item.item_type] || String(item.item_type || "tool").replace(/_/g, " ");
}

function addTool(item) {
  const raw = item.raw || {};
  const existing = document.querySelector(`.toolcard[data-id="${CSS.escape(String(item.id || ""))}"]`);
  if (existing) {
    existing.dataset.tip = prettyJson(raw, 12000);
    return;
  }
  const d = document.createElement("details");
  d.className = "toolcard";
  d.dataset.id = item.id || "";
  d.open = false;                        // a new tool box is always minimized (Leon, 2026-12-13)
  d.dataset.tip = prettyJson(raw, 12000);
  d.dataset.tiplabel = "FULL " + String(item.item_type || "tool").toUpperCase() + " CALL";
  d.innerHTML = `<summary><span class="ttype"></span><span class="tname"></span></summary>`;
  d.querySelector(".ttype").textContent = toolTypeLabel(item);
  d.querySelector(".tname").textContent = String(toolSummary(item) || "").slice(0, 300);
  const pre = document.createElement("pre");
  pre.textContent = prettyJson(raw);
  d.appendChild(pre);
  if (Array.isArray(raw.changes) && raw.changes.length) d.appendChild(diffBlock(raw.changes));
  hideEmpty();
  els.orchLog.appendChild(d);
  scrollOrch();
}

function directorImageButton(name, url, mtime, cacheBust) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = "director-image-button";
  button.title = `Preview ${name}`;
  button.setAttribute("aria-label", `Preview ${name} in Preview pane`);
  const img = document.createElement("img");
  img.src = cacheBust ? url + "?v=" + Date.now() : url;
  img.alt = name;
  img.loading = "lazy";
  button.appendChild(img);
  button.addEventListener("click", (e) => {
    e.preventDefault();
    e.stopPropagation();
    previewImage({ rel: name, url, mtime: mtime || Date.now() / 1000 });
  });
  return button;
}

function addImageCard(item) {
  const raw = item.raw || {};
  // Prefer the real local path through /local/: /ws/ refuses dot-directories, so every
  // screenshot under .orchestrator/ rendered as a broken image (Leon, 2026-12-13).
  const url = localMediaUrl(raw.path || raw.savedPath || raw._url || raw.url)
    || raw._url || raw.url;
  const name = raw._rel || raw.savedPath || raw.path || "";
  const card = document.createElement("div");
  card.className = "imgcard";
  card.innerHTML = `<div class="im-name"></div>`;
  card.querySelector(".im-name").textContent = name;
  if (url) {
    card.appendChild(directorImageButton(name, url, raw.mtime, true));
  } else {
    const pre = document.createElement("pre");
    pre.textContent = prettyJson(raw);
    card.appendChild(pre);
  }
  hideEmpty();
  els.orchLog.appendChild(card);
  scrollOrch();
}

function addBriefMessage(brief, attachments, jobId, pendingTurnId) {
  // The harness feeds the builder's result to the director as a resume job whose
  // brief IS that result turn. It is not something Leon typed, so it must not get
  // his brief bubble (Leon 2026-12-13: "im getting it ... saying I wrote it").
  if (String(brief || "").startsWith(BUILDER_STEP_PREFIX)) return addBuilderStep(brief);
  hideEmpty();
  const div = document.createElement("div");
  div.className = "msg briefmsg";
  // The text, without the attachment strip: adoption and dedupe compare this, so a
  // message that carried a file still matches its own echo after a restore.
  div.dataset.text = String(brief || "");
  if (jobId) div.dataset.job = String(jobId);
  if (pendingTurnId) div.dataset.pendingTurn = String(pendingTurnId);
  div.textContent = brief || "";
  if (attachments && attachments.length) {
    const strip = document.createElement("div");
    strip.className = "brief-attach";
    for (const a of attachments) {
      if (/\.(mp3|wav|m4a|aac|ogg|oga|opus|flac)$/i.test(a.name)) {
        const tile = document.createElement("button");
        tile.type = "button";
        tile.className = "brief-audio";
        tile.textContent = "?";
        tile.title = "play " + a.name;
        tile.addEventListener("click", () => { new Audio(a.url).play().catch(() => {}); });
        strip.appendChild(tile);
        continue;
      }
      strip.appendChild(directorImageButton(a.name, a.url, a.mtime, false));
    }
    div.appendChild(strip);
  }
  els.orchLog.appendChild(div);
  scrollOrch();
  return div;
}

// The director receives the builder's result as a user turn, so the thread says
// "user" for something Leon never typed. Show it as a builder card (prefix check
// also covers jobs saved before the server tagged them, 2026-12-13).
const BUILDER_STEP_PREFIX = "Builder step finished (";

function addBuilderStep(text) {
  const sig = cmdHash(String(text || ""));
  if (document.querySelector(`#orchLog .msg.builderstep[data-sig="${sig}"]`)) return null;
  hideEmpty();
  const d = document.createElement("details");
  d.className = "msg builderstep";
  d.dataset.sig = sig;
  const sum = document.createElement("summary");
  sum.className = "builderstep-head";
  const first = (String(text).split("\n").find((l) => l.trim()) || "").slice(0, 120);
  sum.textContent = first.replace(/^Builder step finished/, "Worker step finished") || "Worker step finished";
  sum.title = "the Worker's result, fed back to the Orchestrator";
  const body = document.createElement("div");
  body.className = "md";
  body.innerHTML = mdToHtml(String(text).replace(/^Builder step finished/, "Worker step finished"));
  d.append(sum, body);
  els.orchLog.appendChild(d);
  scrollOrch();
  return d;
}

// One brief bubble per job, whether it arrives from the send, the SSE start or
// a state poll: without this a missed job-start event left Leon's message
// invisible until a refresh, and echoing locally risked a duplicate.
function echoBriefInner(job, text, pendingTurnId) {
  const brief = String(text || "");
  if (!job || !job.id) {
    ui.pendingTurnId = pendingTurnId || ui.pendingTurnId;
    return addBriefMessage(brief, [], null, ui.pendingTurnId);
  }
  if (brief.startsWith(BUILDER_STEP_PREFIX)) return addBuilderStep(brief);
  if (document.querySelector(`#orchLog .msg.briefmsg[data-job="${CSS.escape(String(job.id))}"]`)) {
    return document.querySelector(`#orchLog .msg.briefmsg[data-job="${CSS.escape(String(job.id))}"]`);
  }
  const candidate = pendingTurnId || ui.pendingTurnId;
  if (candidate) {
    const provisional = document.querySelector(
      `#orchLog .msg.briefmsg[data-pending-turn="${CSS.escape(String(candidate))}"]`
    );
    if (provisional) {
      provisional.dataset.job = String(job.id);
      if (ui.pendingTurnId === candidate) ui.pendingTurnId = null;
      return provisional;
    }
  }
  // The same words can arrive twice: a steer echoes locally with only a steer-turn id,
  // and the resume turn that carries that text then starts as its own job (Leon saw two
  // identical "continue" bubbles, 2026-12-14). Adopt the unclaimed bubble instead of
  // adding a second one; only steer/turn bubbles are adopted, never a real new brief.
  const want = brief.trim();
  if (want) {
    const unclaimed = [...document.querySelectorAll("#orchLog .msg.briefmsg:not([data-job])")]
      .find((el) => (el.dataset.steerTurn || el.dataset.pendingTurn) &&
                    (el.textContent || "").trim().endsWith(want));
    if (unclaimed) {
      unclaimed.dataset.job = String(job.id);
      // Confirmed: drop the pending marker so a later echo carrying a different
      // id cannot re-adopt this row (that collapsed two deliberate sends into one).
      delete unclaimed.dataset.pendingTurn;
      delete unclaimed.dataset.steerTurn;
      return unclaimed;
    }
    // The optimistic row may already be claimed by the POST id, but a follow-up that
    // fell back to a resume start (server.steer -> start_job) carries a NEW job id for
    // the same words. The id check above misses it, the pending-turn check misses it and
    // the :not([data-job]) adoption above cannot reach a claimed row, so a second
    // identical bubble appeared. Reconcile the one-to-one scoped pending match by the
    // SAME brief text even when its data-job differs, then re-tag it. Two deliberate
    // consecutive sends keep distinct ids/turns, so they never share a pending marker
    // and stay separate; this never dedupes by text alone.
    const claimed = [...document.querySelectorAll("#orchLog .msg.briefmsg[data-job]")]
      .find((el) => el.dataset.job !== String(job.id) &&
                    (el.dataset.pendingTurn || el.dataset.steerTurn) &&
                    (el.dataset.text || el.textContent || "").trim() === want);
    if (claimed) {
      claimed.dataset.job = String(job.id);
      if (ui.pendingTurnId && claimed.dataset.pendingTurn === ui.pendingTurnId) {
        ui.pendingTurnId = null;
      }
      // Confirmed: clear the pending/steer marker. The row is no longer an
      // optimistic candidate, so a second deliberate send with its own id stays
      // its own row instead of being re-matched here. (The resume fallback
      // retires queued steercards anyway, so the steer-card link is already gone.)
      delete claimed.dataset.pendingTurn;
      delete claimed.dataset.steerTurn;
      return claimed;
    }
  }
  return addBriefMessage(brief, job.attachments || [], job.id, candidate || undefined);
}

/* Any echo may tag a bubble with its job id, which is the identity the heal pass uses.
   Heal on the spot so the second copy of Leon's message never stays on screen. */
function echoBrief(job, text, pendingTurnId) {
  const node = echoBriefInner(job, text, pendingTurnId);
  try { healOrchLog(); } catch (err) { /* never let the heal break the echo */ }
  return node;
}

function nextPendingTurnId() {
  ui.pendingTurnSeq += 1;
  ui.pendingTurnId = `pending-turn-${ui.pendingTurnSeq}`;
  return ui.pendingTurnId;
}

// One node per streamed director message, whatever order the SSE pair arrives in.
// A start that lands after its own final (a replayed or out-of-order event) used to
// draw a second, identical bubble with the same id (Leon 2026-12-13: "double
// messages sent by me after a refresh").
function directorNodes(id) {
  if (!id) return [];
  return [...document.querySelectorAll(`#orchLog .msg.director[data-id="${CSS.escape(String(id))}"]`)];
}

function messageStart(id) {
  if (!id || directorNodes(id).length) return;
  hideEmpty();
  const div = document.createElement("div");
  div.className = "msg director streaming md";
  div.dataset.id = id;
  div.dataset.raw = "";
  els.orchLog.appendChild(div);
  scrollOrch();
}

function messageDelta(id, text) {
  if (!id || !text) return;
  let div = document.querySelector(`.msg.streaming[data-id="${CSS.escape(id)}"]`);
  if (!div) {
    if (directorNodes(id).length) return;   // the final already landed and is authoritative
    messageStart(id);
    div = document.querySelector(`.msg.streaming[data-id="${CSS.escape(id)}"]`);
  }
  if (!div) return;
  div.dataset.raw = (div.dataset.raw || "") + text;
  div.innerHTML = mdToHtml(div.dataset.raw);
  scrollOrch();
}

function messageFinal(item) {
  const nodes = item.id ? directorNodes(item.id) : [];
  if (nodes.length) {
    const div = nodes.find((n) => n.classList.contains("streaming")) || nodes[0];
    for (const extra of nodes) if (extra !== div) extra.remove();   // heal an old double
    if (item.text) div.dataset.raw = item.text;
    div.innerHTML = mdToHtml(div.dataset.raw || "");
    div.classList.remove("streaming");
    hydrateDirectorImageButtons();
    return;
  }
  if (!item.text) return;
  if (item.id && document.querySelector(`.msg[data-id="${CSS.escape(item.id)}"]`)) return;
  hideEmpty();
  const node = document.createElement("div");
  node.className = "msg director md";
  node.dataset.id = item.id || "";
  node.dataset.raw = item.text;
  node.innerHTML = mdToHtml(item.text);
  els.orchLog.appendChild(node);
  hydrateDirectorImageButtons();
  scrollOrch();
}

/* A reload in the middle of a turn used to leave the director column empty
   until the next event, because only finished runs were restored. Read the
   running job's events once instead (Leon 2026-12-13). */
async function restoreLiveLog(job) {
  if (!job || !job.id || ui.historyMode || ui.liveRestored === job.id) return;
  if (document.querySelector("#orchLog .msg.director, #orchLog .msg.briefmsg")) return;
  ui.liveRestored = job.id;
  try {
    const r = await fetch("/api/jobs/" + encodeURIComponent(job.id), { cache: "no-store" });
    const { events = [] } = await r.json();
    hideEmpty();
    echoBrief(job, job.brief || "");
    for (const item of events) addOrchItem(item);
    scrollOrch();
  } catch (err) { /* the empty state is harmless if this fails */ }
}

/* A final reply can miss the live stream (a dropped event, a late reconnect, a
   history restore racing the turn). When a run ends, read its events once and
   add any director message the pane does not already show. */
async function reconcileRun(jobId) {
  if (!jobId || ui.historyMode) return;
  try {
    const r = await fetch("/api/jobs/" + encodeURIComponent(jobId), { cache: "no-store" });
    const { events = [] } = await r.json();
    const seen = new Set([...document.querySelectorAll(".msg.director")]
      .map((n) => (n.dataset.raw || n.innerText || "").trim()).filter(Boolean));
    for (const item of events) {
      if (item.kind !== "message" || !item.text) continue;
      const text = String(item.text).trim();
      const byId = item.id
        ? document.querySelector(`.msg.director[data-id="${CSS.escape(item.id)}"]`)
        : null;
      if (byId) {
        // A drop can leave the bubble half-written: fill it in when the run's own
        // record of the message is longer than what the stream delivered.
        if ((byId.dataset.raw || "").length < text.length) {
          byId.dataset.raw = text;
          byId.innerHTML = mdToHtml(text);
          byId.classList.remove("streaming");
        }
        continue;
      }
      if (seen.has(text)) continue;
      seen.add(text);
      hideEmpty();
      const node = document.createElement("div");
      node.className = "msg director md";
      node.dataset.id = item.id || "";
      node.dataset.raw = item.text;
      node.innerHTML = mdToHtml(item.text);
      els.orchLog.appendChild(node);
    }
    healOrchLog();
  } catch (err) { /* a failed reconcile must never disturb the view */ }
  hydrateDirectorImageButtons();
}

/* One node per identity (a director message by id, a brief by job). Runs after a
   reconcile AND straight after a brief is tagged with its job, so a bubble the stream
   drew for the same turn disappears at once instead of ten seconds later. */
function healOrchLog() {
  const ids = new Set();
  for (const n of document.querySelectorAll("#orchLog .msg.director[data-id]")) {
    const id = n.dataset.id;
    if (!id) continue;
    if (ids.has(id)) n.remove(); else ids.add(id);
  }
  const briefIds = new Set();
  for (const n of document.querySelectorAll("#orchLog .msg.briefmsg[data-job]")) {
    const jid = n.dataset.job;
    if (briefIds.has(jid)) n.remove(); else briefIds.add(jid);
  }
  hydrateDirectorImageButtons();
  scrollOrch();
}

// Link an existing unlinked steer bubble to a steer card with the same text and
// remove the card's duplicate text. Called from both directions (SSE first or
// POST response first) so event order cannot produce two copies of the message.
function linkSteerCardToBubble(bubble, text) {
  if (!bubble || !bubble.isConnected) return;
  if (bubble.dataset.steerId) return;
  const want = String(text || bubble.dataset.text || "").trim();
  const card = [...document.querySelectorAll("#orchLog .steercard")]
    .find((c) => !c.dataset.bubbleLinked && c.querySelector(".st-text") &&
                 (c.querySelector(".st-text").textContent || "").trim() === want);
  if (!card) return;
  const cardId = card.id;
  bubble.dataset.steerId = cardId;
  if (card.dataset.steerTurn) bubble.dataset.steerTurn = card.dataset.steerTurn;
  card.dataset.bubbleLinked = "1";
  const stale = card.querySelector(".st-text");
  if (stale) stale.remove();
  ui.steerCardBubbleId = cardId;
}

// Find an unlinked bubble for this steer by its exact text, preferring one with
// the same turn id. Steer bubbles carry a pending/steer marker, never data-job.
function findSteerBubble(rec, text) {
  const want = String(text || "").trim();
  const bubbles = [...document.querySelectorAll("#orchLog .msg.briefmsg")].filter((node) => (
    !node.dataset.steerId &&
    (node.dataset.steerTurn || node.dataset.pendingTurn)
  ));
  if (rec.turn_id) {
    const matched = bubbles.find((node) => (
      (node.dataset.steerTurn === String(rec.turn_id) ||
       node.dataset.pendingTurn === String(rec.turn_id)) &&
      (node.dataset.text || node.textContent || "").trim() === want
    ));
    if (matched) return matched;
  }
  return bubbles.reverse().find((node) =>
    (node.dataset.text || node.textContent || "").trim() === want) || null;
}

function steerCard(rec, identity) {
  const id = rec.id || "steer";
  const text = rec.text || "";
  const cardId = "steer-" + id;
  // A state update for an existing card must keep its already-linked bubble
  // (findSteerBubble skips linked bubbles so a new steer cannot steal one).
  const linked = document.querySelector(
    `#orchLog .msg.briefmsg[data-steer-id="${CSS.escape(cardId)}"]`
  );
  const bubble = (identity && identity.bubble) || linked;
  const represented = bubble && bubble.isConnected ? bubble : findSteerBubble(rec, text);
  let card = document.getElementById(cardId);
  if (!card) {
    card = document.createElement("div");
    card.id = cardId;
    card.className = "steercard";
    card.innerHTML = `<div class="st-head"></div>`;
    els.orchLog.appendChild(card);
  }
  const state = rec.state || "queued";
  card.className = "steercard " + state;
  card.dataset.steerTurn = rec.turn_id || card.dataset.steerTurn || "";
  card.querySelector(".st-head").textContent =
    state === "delivered" ? "STEER DELIVERED" :
    state === "interrupting" ? "INTERRUPTING · SENDING NOW" : "STEER QUEUED · AFTER NEXT TOOL CALL";
  if (represented && represented.isConnected) {
    represented.dataset.steerId = cardId;
    if (rec.turn_id) represented.dataset.steerTurn = rec.turn_id;
    card.dataset.bubbleLinked = "1";
    ui.steerCardBubbleId = cardId;
    const staleText = card.querySelector(".st-text");
    if (staleText) staleText.remove();
  } else {
    ui.steerCardBubbleId = null;
    let textNode = card.querySelector(".st-text");
    if (!textNode) {
      textNode = document.createElement("div");
      textNode.className = "st-text";
      card.appendChild(textNode);
    }
    textNode.textContent = text;
  }
  scrollOrch();
}

function addOrchItem(item) {
  if (!item) return;
  switch (item.kind) {
    case "message": messageFinal(item); break;
    case "message_start": messageStart(item.id); break;
    case "message_delta": messageDelta(item.id, item.text); break;
    case "reasoning": if (item.text) addLine("reasoning", item.text); break;
    case "error": addLine("error", item.text || ""); break;
    case "warning": addLine("warning", item.text || ""); break;
    case "turn": addLine("turn", "started"); break;
    case "user": {
      const text = item.text || "";
      if (text.startsWith(BUILDER_STEP_PREFIX)) { addBuilderStep(text); break; }
      if (!text) break;
      // The brief message bubble is the authoritative display for a user turn.
      // Skip the redundant .msg.user line when one already represents this turn,
      // keyed by job id (stable identity) with text fallback for unowned bubbles.
      const jid = ui.job && ui.job.id ? String(ui.job.id) : "";
      const existing = [...document.querySelectorAll("#orchLog .msg.briefmsg")];
      const covered = jid
        ? existing.some((el) => el.dataset.job === jid &&
            (el.dataset.text !== undefined ? el.dataset.text : el.textContent) === text)
        : existing.some((el) => !el.dataset.job &&
            (el.dataset.text !== undefined ? el.dataset.text : el.textContent) === text);
      if (covered) break;
      addLine("user", text);
      break;
    }
    case "builder": if (item.text) addBuilderStep(item.text); break;
    case "command": addCommand(item); break;
    case "command_delta": commandDelta(item.id, item.text || ""); break;
    case "tool":
      if (["imageGeneration", "imageView"].includes(item.item_type) && item.raw && item.raw._url) {
        addImageCard(item);
      } else {
        addTool(item);
      }
      break;
    case "other":
    case "raw": addLine("raw", item.text || ""); break;
  }
}

// ------------------------------------------------------------- worker pane
// The builder log is codex-exec's human transcript: a header, then sections
// labelled user / codex / thinking / exec. Parse it into cards instead of
// dumping raw text, so the builder column reads like the director column.
// A short stable hash of a string (djb2), for keys that must tell similar long commands apart.
function cmdHash(s) {
  let x = 5381;
  for (let i = 0; i < s.length; i++) x = ((x * 33) ^ s.charCodeAt(i)) >>> 0;
  return x.toString(36);
}

function buildWorkerNodes(text) {
  const lines = String(text || "").replace(/\r\n?/g, "\n").split("\n");
  const nodes = [];
  const isRole = (line) => /^(user|steer|codex|thinking|exec|tokens used)\s*$/.test(line.trim());
  const execN = new Map();               // per-command occurrence, so one card's open state never spills onto another run of the same command
  let i = 0;

  // Header: everything before the first role line — but only when the log really
  // starts at the Codex banner. A 24KB tail starts mid-entry; skip its leading
  // fragment instead of pretending it is the header.
  const startsWithHeader = /^OpenAI Codex/.test((lines[0] || "").trim());
  if (startsWithHeader) {
    const head = [];
    while (i < lines.length && !isRole(lines[i])) head.push(lines[i++]);
    if (head.some((l) => l.trim() && !/^-{6,}\s*$/.test(l))) {
      const meta = document.createElement("div");
      meta.className = "wmeta";
      const title = head.find((l) => /^OpenAI Codex/.test(l)) || head.find((l) => l.trim()) || "";
      const model = head.find((l) => /^model:/.test(l)) || "";
      const provider = head.find((l) => /^provider:/.test(l)) || "";
      meta.innerHTML =
        `<span class="wtitle">${escapeHtml(title)}</span>` +
        (model ? `<span class="wsub">${escapeHtml(model.replace(/^model:\s*/, ""))}</span>` : "") +
        (provider ? `<span class="wsub wdim">${escapeHtml(provider.replace(/^provider:\s*/, ""))}</span>` : "");
      nodes.push(meta);
    }
  } else {
    const lead = [];
    while (i < lines.length && !isRole(lines[i])) lead.push(lines[i++]);
    // A tail can start inside one big command output with no role marker left in it.
    // Showing that fragment as plain text beats an empty pane.
    if (i >= lines.length && lead.some((l) => l.trim())) {
      const plain = document.createElement("div");
      plain.className = "wplain";
      plain.textContent = lead.join("\n");
      nodes.push(plain);
      return nodes;
    }
  }

  while (i < lines.length) {
    const role = lines[i].trim();
    if (/^-{6,}$/.test(role)) { i++; continue; }

    if (role === "steer") {
      i++;
      const buf = [];
      while (i < lines.length && !isRole(lines[i])) buf.push(lines[i++]);
      const sec = document.createElement("div");
      sec.className = "wsec wsteer";
      const chip = document.createElement("div");
      chip.className = "wchip";
      chip.textContent = "steer sent to worker";
      const body = document.createElement("div");
      body.className = "wmd";
      body.innerHTML = mdToHtml(buf.join("\n"));
      sec.appendChild(chip);
      sec.appendChild(body);
      nodes.push(sec);
      continue;
    }

    if (role === "user" || role === "codex" || role === "thinking") {
      i++;
      const buf = [];
      while (i < lines.length && !isRole(lines[i])) buf.push(lines[i++]);
      if (role === "user") {
        const text = buf.join("\n").trim();
        const first = (text.split("\n").find((l) => l.trim()) || "").slice(0, 110);
        const d = document.createElement("details");
        d.className = "wsec wuser wbrief";
        if (ui.workerOpen.has("brief")) d.open = true;
        d.addEventListener("toggle", () => {
          if (d.open) ui.workerOpen.add("brief"); else ui.workerOpen.delete("brief");
        });
        const sum = document.createElement("summary");
        sum.className = "wchip wsum";
        sum.textContent = "brief · " + first;
        sum.title = "click to read the task the Orchestrator wrote";
        const body = document.createElement("div");
        body.className = "wmd";
        body.innerHTML = mdToHtml(text);
        d.append(sum, body);
        nodes.push(d);
        continue;
      }
      const sec = document.createElement("div");
      sec.className = "wsec w" + role;
      const chip = document.createElement("div");
      chip.className = "wchip";
      chip.textContent = role;
      const body = document.createElement("div");
      body.className = "wmd";
      body.innerHTML = mdToHtml(buf.join("\n"));
      sec.appendChild(chip);
      sec.appendChild(body);
      nodes.push(sec);
      continue;
    }

    if (role === "exec") {
      i++;
      const cmd = (lines[i] || "").trim();
      i++;
      let status = "";
      if (/^\s*(succeeded|failed|exited)\b/.test(lines[i] || "")) status = lines[i++].trim();
      const out = [];
      while (i < lines.length && !isRole(lines[i])) out.push(lines[i++]);
      const outText = out.join("\n").replace(/\s+$/, "");
      const n = execN.get(cmd) || 0;
      execN.set(cmd, n + 1);
      // Key on the whole command (hashed), not its first 80 chars: every PowerShell run shares that
      // prefix, and truncated keys made one opened card open all its neighbours (Leon, 2026-12-13).
      const key = "exec:" + cmdHash(cmd) + ":" + n;
      const d = document.createElement("details");
      d.className = "wexec";
      d.dataset.key = key;
      const bad = /error|failed|exited [1-9]/.test(status);
      if (bad) d.classList.add("bad");
      // Every tool box starts minimized, failures included (Leon, 2026-12-13); the red border and
      // summary colour still flag a failure. Only a card he opened himself stays open across renders.
      if (ui.workerOpen.has(key)) d.open = true;
      d.addEventListener("toggle", () => {
        if (d.open) ui.workerOpen.add(key); else ui.workerOpen.delete(key);
      });
      const sum = document.createElement("summary");
      sum.className = "wcmd";
      sum.title = cmd;
      const name = document.createElement("span");
      name.className = "wname";
      name.textContent = "$ " + cmd.replace(/\s+/g, " ");
      const meta = document.createElement("span");
      meta.className = "wmeta-line";
      const outLines = outText ? outText.split("\n").length : 0;
      meta.textContent = [status.replace(/:\s*$/, ""), outLines ? outLines + " lines" : ""].filter(Boolean).join(" · ");
      sum.append(name, meta);
      d.appendChild(sum);
      if (outText) {
        const pre = document.createElement("pre");
        pre.className = "wout";
        pre.textContent = outText;
        d.appendChild(pre);
      }
      nodes.push(d);
      continue;
    }

    if (role === "tokens used") {
      i++;
      const t = document.createElement("div");
      t.className = "wtokens";
      t.textContent = "tokens used: " + ((lines[i] || "").trim() || "?");
      i++;
      nodes.push(t);
      continue;
    }

    const plainLines = [];
    while (i < lines.length && !isRole(lines[i]) && !/^-{6,}\s*$/.test(lines[i].trim())) {
      plainLines.push(lines[i++]);
    }
    if (plainLines.some((l) => l.trim())) {
      const plain = document.createElement("div");
      plain.className = "wplain wmd";
      plain.innerHTML = mdToHtml(plainLines.join("\n"));
      nodes.push(plain);
    }
  }
  return nodes;
}

let workerRenderTimer = 0;

function scheduleWorkerRender() {
  clearTimeout(workerRenderTimer);
  workerRenderTimer = setTimeout(renderWorker, 120);
}

/* The local builder's Windows pipe double-encodes glyphs ("Iâ€™ll" for "I'll").
   The server repairs its chunks, but fix the whole text again here: a legacy
   chunk already in the pane, a line split across chunks, or a second encoding
   layer all end up clean on render (Leon 2026-12-13). */
const CP1252_EXTRA = {
  0x20ac: 0x80, 0x201a: 0x82, 0x0192: 0x83, 0x201e: 0x84, 0x2026: 0x85,
  0x2020: 0x86, 0x2021: 0x87, 0x02c6: 0x88, 0x2030: 0x89, 0x0160: 0x8a,
  0x2039: 0x8b, 0x0152: 0x8c, 0x017d: 0x8e, 0x2018: 0x91, 0x2019: 0x92,
  0x201c: 0x93, 0x201d: 0x94, 0x2022: 0x95, 0x2013: 0x96, 0x2014: 0x97,
  0x02dc: 0x98, 0x2122: 0x99, 0x0161: 0x9a, 0x203a: 0x9b, 0x0153: 0x9c,
  0x017e: 0x9e, 0x0178: 0x9f,
};
function cp1252Byte(ch) {
  const c = ch.charCodeAt(0);
  if (c < 0x100) return c;   // ASCII, Latin-1 and any C1 byte kept as the byte
  return Object.prototype.hasOwnProperty.call(CP1252_EXTRA, c) ? CP1252_EXTRA[c] : null;
}
function repairMojibakeOnce(text) {
  const dec = new TextDecoder("utf-8", { fatal: true });
  let out = "";
  for (let i = 0; i < text.length;) {
    const ch = text[i];
    if (ch === "\u00e2" || ch === "\u00c3" || ch === "\u00c2" || ch === "\u00f0") {
      let fixed = null, used = 0;
      for (const ln of [4, 3, 2]) {
        const seg = text.slice(i, i + ln);
        if (seg.length < 2) continue;
        const bytes = [];
        let ok = true;
        for (const s of seg) {
          const b = cp1252Byte(s);
          if (b == null) { ok = false; break; }
          bytes.push(b);
        }
        if (!ok) continue;
        try {
          const s2 = dec.decode(new Uint8Array(bytes));
          if (s2 && s2 !== seg) { fixed = s2; used = ln; break; }
        } catch (e) { /* not a mojibake sequence, try shorter */ }
      }
      if (fixed) { out += fixed; i += used; } else { out += ch; i++; }
    } else { out += ch; i++; }
  }
  return out;
}
function repairMojibake(text) {
  let t = String(text || "");
  if (!/[\u00e2\u00c3\u00c2\u00f0]/.test(t)) return t;
  for (let pass = 0; pass < 3; pass++) {
    const fixed = repairMojibakeOnce(t);
    if (fixed === t) break;
    t = fixed;
  }
  return t;
}

function renderWorker() {
  const box = els.workerLog;
  const text = repairMojibake(ui.workerText || "");
  const nearBottom = box.scrollHeight - box.scrollTop - box.clientHeight < 80;
  box.classList.add("rich");
  box.innerHTML = "";
  if (!text.trim()) {
    box.innerHTML = '<span class="muted">Worker output will appear here when a task starts.</span>';
    return;
  }
  for (const node of buildWorkerNodes(text)) box.appendChild(node);
  if (ui.follow && nearBottom) box.scrollTop = box.scrollHeight;
}

function appendWorker(text) {
  if (!text) return;
  ui.lastOutputAt = Date.now();       // the header's "last output Ns ago" is this line's arrival
  ui.workerText = (ui.workerText || "") + text;
  if (ui.workerText.length > 320000) ui.workerText = ui.workerText.slice(-240000);
  scheduleWorkerRender();
}

function resetWorker(text) {
  ui.workerText = String(text || "");
  if (ui.workerText.trim()) ui.lastOutputAt = Date.now();
  ui.workerOpen = new Set();
  ui.follow = true;
  renderWorker();
  els.workerLog.scrollTop = els.workerLog.scrollHeight;
}

function showReport(text) {
  const clean = repairMojibake(text || "");
  els.reportText.innerHTML = mdToHtml(clean);
  els.reportBox.hidden = !clean;
}

// ------------------------------------------------------------ builder readout
// One builder tab, one queue: the strip of numbered job tabs is gone (Leon 2026-12-14),
// so this is just the step's status line. The session the readout belongs to: the thread
// one the current job runs on. Jobs from another director session are never shown.
function currentThread() {
  if (ui.steerThread) return ui.steerThread;
  if (ui.job && ui.job.thread_id) return ui.job.thread_id;
  return "";
}

/* The builder is ONE tab now (Leon 2026-12-14): no job strip, just this step's own
   readout - elapsed, last output, and a stalled warning with a retry. */
const STALL_AFTER_MS = 5 * 60 * 1000;

function renderBuilderMeta(jobs) {
  if (!els.builderMeta) return;
  const everything = Array.isArray(jobs) ? jobs : [];
  const job = ui.job || null;
  const id = job ? job.id : "";
  if (id !== ui.stepJobId) {          // a new step: restart the clock, drop a stale "last output"
    ui.stepJobId = id;
    ui.stepStartedAt = job && job.started ? job.started * 1000 : 0;
    ui.lastOutputAt = 0;
  }
  ui.jobsSeen = everything;
  paintBuilderMeta();
}

function clockSpan(ms) {
  const s = Math.max(0, Math.round(ms / 1000));
  if (s < 60) return s + "s";
  const m = Math.floor(s / 60);
  if (m < 60) return m + "m " + String(s % 60).padStart(2, "0") + "s";
  return Math.floor(m / 60) + "h " + String(m % 60).padStart(2, "0") + "m";
}

function paintBuilderMeta() {
  if (!els.bElapsed) return;
  const job = ui.job;
  // No job on screen: the column may still be showing the last/active builder step, so a
  // lonely "idle" beside a live transcript reads as a lie. Show the line only with a job.
  if (els.builderMeta) els.builderMeta.hidden = !job;
  if (!job) return;
  const running = !!(job && ["starting", "running", "stopping"].indexOf(job.status) !== -1);
  const now = Date.now();
  els.bElapsed.textContent = running && ui.stepStartedAt
    ? "step " + clockSpan(now - ui.stepStartedAt)
    : "idle";
  if (els.bLast) {
    if (ui.lastOutputAt) els.bLast.textContent = "last output " + clockSpan(now - ui.lastOutputAt) + " ago";
    else els.bLast.textContent = running ? "waiting for output" : "no output yet";
  }
  const quiet = running && ui.lastOutputAt && (now - ui.lastOutputAt) > STALL_AFTER_MS;
  if (els.bStall) {
    els.bStall.hidden = !quiet;
    if (quiet) els.bStall.textContent = "stalled " + clockSpan(now - ui.lastOutputAt);
  }
  if (els.bRetry) {
    els.bRetry.hidden = !quiet;
    els.bRetry.disabled = !!ui.retrying;
  }
}

async function retryBuilderStep() {
  if (ui.retrying) return;
  ui.retrying = true;
  paintBuilderMeta();
  try {
    const res = await fetch("/api/builder/retry", { method: "POST" });
    const data = await res.json().catch(() => ({}));
    if (!res.ok || !data.ok) addLine("raw", "retry: " + (data.error || ("HTTP " + res.status)));
    else addLine("raw", "retry queued \u00b7 " + (data.task || "the same step"));
  } catch (err) {
    addLine("raw", "retry failed: " + err);
  } finally {
    ui.retrying = false;
    paintBuilderMeta();
  }
}

if (els.bRetry) els.bRetry.addEventListener("click", retryBuilderStep);
setInterval(paintBuilderMeta, 1000);

function shortJob(id) {
  // 20261214-013944-acc6a7 -> 013944
  const m = String(id || "").match(/^\d{8}-(\d{6})/);
  return m ? m[1] : String(id || "").slice(-6);
}

let tabsTimer = 0;
function fetchTabs() {
  clearTimeout(tabsTimer);
  tabsTimer = setTimeout(async () => {
    try {
      const res = await fetch("/api/state", { cache: "no-store" });
      const st = await res.json();
      renderBuilderMeta(st.jobs || []);
    } catch (err) {
      console.warn("tabs failed", err);
    }
  }, 250);
}

async function pinJob(id) {
  if (!id) return;
  try {
    const res = await fetch("/api/job?id=" + encodeURIComponent(id), { cache: "no-store" });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "could not load that job");
    ui.pinnedJob = id;
    els.directorSub.textContent = "viewing job " + shortJob(id) + " \u00b7 read-only";
    resetWorker(data.worker ? data.worker.text : "");
    showReport(data.report || "");
    renderBuilderMeta(ui.jobsSeen);
  } catch (err) {
    addLine("error", String(err));
  }
}

function goLive() {
  if (!ui.pinnedJob) return;
  ui.pinnedJob = "";
  els.directorSub.textContent = "";
  renderBuilderMeta(ui.jobsSeen);
  fetchState();
}

// ------------------------------------------------------------------ preview
function previewKey(p) {
  return p ? `${p.kind}:${p.url || p.rel || ""}` : "";
}

function openDrawer() {
  els.drawer.classList.add("open");
  els.previewToggle.textContent = "Hide";
  els.previewToggle.setAttribute("aria-pressed", "true");
}

function closeDrawer(userClosed = false) {
  els.drawer.classList.remove("open");
  els.previewToggle.textContent = "Preview";
  els.previewToggle.setAttribute("aria-pressed", "false");
  if (userClosed) ui.autoOpenAllowed = false;
}

function setPreview(p, opts = {}) {
  if (!p) return;
  const prev = ui.preview;
  const key = previewKey(p);
  const targetChanged = key !== ui.lastPreviewKey;
  const mtimeChanged = !prev || Number(prev.mtime || 0) !== Number(p.mtime || 0);

  ui.preview = p;
  ui.lastPreviewKey = key;
  ui.previewSelectedAt = opts.force ? Date.now() : (ui.previewSelectedAt || 0);
  els.previewLabel.textContent = p.label || p.rel || p.url;
  els.previewLabel.title = p.label || "";
  els.previewSub.textContent = p.source === "agent"
    ? "the agent asked for this one"
    : p.source === "shots"
      ? "this run's newest screenshot"
      : (p.kind === "url" ? "already-running page" : "a page this run touched");
  els.previewDot.className = "dot " + (p.kind === "url" ? "green" : "blue");
  els.frameEmpty.classList.add("hidden");

  const src = p.kind === "url" ? p.url : (p.url + "?v=" + encodeURIComponent(p.mtime || Date.now()));
  const wantLoad = targetChanged || (mtimeChanged && els.autoPreview.checked) || opts.force;
  const now = Date.now();
  if (wantLoad && (targetChanged || now - ui.lastRefresh > 550 || opts.force)) {
    ui.lastRefresh = now;
    showPreviewTarget(p, src);
  }
  els.previewStamp.textContent = p.mtime
    ? "updated " + new Date(p.mtime * 1000).toLocaleTimeString()
    : "";

  const paneOpen = els.drawer.classList.contains("open");
  if (opts.autoOpen && els.autoPreview.checked && ui.autoOpenAllowed && !paneOpen) openDrawer();
}

function isImagePreview(p) {
  const name = String((p && (p.rel || p.url)) || "").split("?")[0].split("#")[0].toLowerCase();
  return /\.(png|jpe?g|webp|gif|svg|avif|bmp)$/.test(name);
}

// Pictures go in an <img> that fits the pane; only pages use the iframe.
function showPreviewTarget(p, src) {
  const img = els.previewImg;
  const frame = els.previewFrame;
  const wrap = els.frameWrap;
  if (!img || !wrap) { frame.hidden = false; frame.src = src; return; }
  if (isImagePreview(p)) {
    frame.hidden = true;
    frame.removeAttribute("src");
    img.hidden = false;
    img.classList.remove("zoom");
    wrap.classList.remove("zoomed");
    img.alt = p.label || p.rel || "";
    img.title = "click to zoom";
    img.src = src;
  } else {
    img.hidden = true;
    img.removeAttribute("src");
    frame.hidden = false;
    frame.src = src;
  }
}

if (els.previewImg && els.frameWrap) {
  els.previewImg.addEventListener("click", () => {
    const zoomed = els.previewImg.classList.toggle("zoom");
    els.frameWrap.classList.toggle("zoomed", zoomed);
    els.previewImg.title = zoomed ? "click to fit" : "click to zoom";
  });
}

function previewImage(media) {
  const p = {
    kind: "file",
    rel: media.rel || media.name,
    url: media.url,
    label: media.rel || media.name,
    mtime: media.mtime || Date.now() / 1000,
    source: "agent",
  };
  ui.autoOpenAllowed = true;
  setPreview(p, { force: true });
  openDrawer();
}

function onPreviewEvent(ev) {
  const p = ev.preview;
  if (!p) return;
  if (Date.now() - (ui.previewSelectedAt || 0) < 2000) return;
  // Only open itself for a page that really changed during the running job.
  // A preview created while idle (another project writes HTML, or the
  // workspace is rescanned) must not pop the pane open with nothing to show.
  const jobStart = (ui.job && ui.job.started) || (ui.startedAt ? ui.startedAt / 1000 : 0);
  const freshForJob = !!ev.created && ui.running && jobStart &&
    Number(p.mtime || 0) >= jobStart - 2;
  setPreview(p, { autoOpen: freshForJob });
}

function refreshPreview() {
  if (!ui.preview) return;
  const p = ui.preview;
  const base = p.url;
  const sep = base.includes("?") ? "&" : "?";
  showPreviewTarget(p, `${base}${sep}v=${Date.now()}`);
  ui.lastRefresh = Date.now();
}

function hydrateDirectorImageButtons(root = els.orchLog) {
  root.querySelectorAll(".msg.director.md [data-preview-src]").forEach((button) => {
    if (button.dataset.previewBound === "1") return;
    button.dataset.previewBound = "1";
    button.addEventListener("click", (e) => {
      e.preventDefault();
      e.stopPropagation();
      previewImage({
        rel: button.dataset.previewLabel || button.dataset.previewSrc,
        url: button.dataset.previewSrc,
        mtime: Date.now() / 1000,
      });
    });
  });
}
function addMedia(media) {
  if (!media) return;
  els.mediaRail.hidden = false;
  const btn = document.createElement("button");
  btn.title = media.rel;
  const img = document.createElement("img");
  img.src = media.url + "?v=" + encodeURIComponent(media.mtime || Date.now());
  img.alt = media.rel;
  btn.appendChild(img);
  btn.addEventListener("click", () => previewImage(media));
  els.railItems.prepend(btn);
  while (els.railItems.children.length > 12) els.railItems.lastChild.remove();
}

// -------------------------------------------------------------- attachments
function renderAttachments() {
  els.attachStrip.hidden = ui.attachments.length === 0;
  els.attachStrip.innerHTML = "";
  ui.attachments.forEach((a, index) => {
    const chip = document.createElement("div");
    chip.className = "attach-chip";
    const isAudio = /\.(mp3|wav|m4a|aac|ogg|oga|opus|flac)$/i.test(a.name);
    const img = document.createElement(isAudio ? "span" : "img");
    if (isAudio) { img.textContent = "?"; img.className = "attach-audio"; }
    else { img.src = a.url; img.alt = a.name; }
    const name = document.createElement("span");
    name.className = "an";
    name.textContent = a.name;
    const remove = document.createElement("button");
    remove.type = "button";
    remove.textContent = "×";
    remove.title = "remove";
    remove.addEventListener("click", () => {
      ui.attachments.splice(index, 1);
      renderAttachments();
    });
    chip.append(img, name, remove);
    els.attachStrip.appendChild(chip);
  });
}

async function uploadFiles(files) {
  const list = Array.from(files || []).filter((f) => f.type &&
    (f.type.startsWith("image/") || f.type.startsWith("audio/")));
  for (const file of list.slice(0, 8 - ui.attachments.length)) {
    try {
      const res = await fetch("/api/upload", {
        method: "POST",
        headers: { "Content-Type": file.type, "X-Filename": encodeURIComponent(file.name || "image") },
        body: file,
      });
      const data = await res.json();
      if (!res.ok) { addLine("error", data.error || "upload failed"); continue; }
      ui.attachments.push(data);
      renderAttachments();
    } catch (err) {
      addLine("error", "upload failed: " + err);
    }
  }
}

// ------------------------------------------------------------------ history
function renderHistory(jobs) {
  els.historyList.innerHTML = "";
  if (!jobs.length) {
    els.historyList.innerHTML = '<p class="hint" style="padding:10px">no runs yet</p>';
    return;
  }
  for (const job of jobs) {
    const item = document.createElement("button");
    item.type = "button";
    item.className = "hist-item";
    const state = job.status || "unknown";
    const started = job.started ? new Date(job.started * 1000).toLocaleString() : "";
    const usage = job.usage || {};
    item.innerHTML =
      `<div class="hrow"><span class="hid"></span><span class="hstate ${escapeHtml(state)}"></span></div>` +
      `<div class="hbrief"></div><div class="hmeta"></div>`;
    item.querySelector(".hid").textContent = job.id;
    item.querySelector(".hstate").textContent = state;
    item.querySelector(".hbrief").textContent = job.brief || "(no brief)";
    item.querySelector(".hmeta").textContent =
      `${started} · in ${fmtNum(usage.input_tokens || 0)} · out ${fmtNum(usage.output_tokens || 0)}` +
      (job.kind === "resume" ? " · continuation" : job.thread_id ? " · session" : "");
    item.addEventListener("click", () => openHistoryJob(job.id));
    els.historyList.appendChild(item);
  }
}

async function loadHistory() {
  try {
    const res = await fetch("/api/jobs", { cache: "no-store" });
    const data = await res.json();
    renderHistory(data.jobs || []);
  } catch (err) {
    els.historyList.innerHTML = `<p class="hint" style="padding:10px">${escapeHtml(String(err))}</p>`;
  }
}

function showHistoryBanner(title, job, extraButtons = []) {
  const banner = document.createElement("div");
  banner.className = "history-banner";
  banner.innerHTML = `<span class="grow"></span>`;
  banner.querySelector(".grow").textContent = title;
  const buttons = [{ label: "back to live", action: backToLive }].concat(extraButtons);
  for (const b of buttons) {
    const btn = document.createElement("button");
    btn.className = "ghost small";
    btn.textContent = b.label;
    btn.addEventListener("click", b.action);
    banner.appendChild(btn);
  }
  els.orchLog.appendChild(banner);
  hideEmpty();
}

async function openThreadHistory(threadId, restoreWorkspace = null, focusId = null) {
  const canRestore = () => !restoreWorkspace || (
    !ui.historyMode && els.workspace.value === restoreWorkspace &&
    (!ui.job || ui.job.id === focusId) &&
    !els.historyPanel.classList.contains("open") && !els.codexPanel.classList.contains("open")
  );
  try {
    const list = await fetch("/api/jobs", { cache: "no-store" });
    const { jobs = [] } = await list.json();
    const chain = jobs.filter((j) => j.thread_id === threadId)
      .sort((a, b) => (a.started || 0) - (b.started || 0));
    if (!chain.length) return false;
    const details = [];
    for (const j of chain) {
      const r = await fetch("/api/jobs/" + encodeURIComponent(j.id), { cache: "no-store" });
      details.push({ job: j, events: (await r.json()).events || [] });
    }
    if (!canRestore()) return false;
    clearOrch();
    ui.historyMode = true;
    const last = chain[chain.length - 1];
    ui.job = last;
    ui.pinnedJob = "";
    fetchTabs();                 // the strip belongs to the session now on screen
    els.directorSub.textContent = chain.length > 1
      ? `saved session · ${chain.length} turns · read-only`
      : "last saved run · read-only";
    els.resumeBtn.hidden = true;
    els.resumeBtn.onclick = () => { closeHistoryPanel(); armFollowUp(last.id, threadId); };
    const replay = ({ job, events }) => {
      addBriefMessage(job.brief || "(no brief)", job.attachments || [], job.id);
      for (const item of events) addOrchItem(item);
    };
    // Old turns stay in the model's context, but the pane opened for one
    // project must not replay another project's run (the Firechess Today work
    // filled the call-page session, Leon 2026-12-13). They sit collapsed.
    const prior = details.slice(0, -1);
    const current = details[details.length - 1];
    if (prior.length) {
      const box = document.createElement("details");
      box.className = "turnarchive";
      const sum = document.createElement("summary");
      sum.textContent = `${prior.length} earlier turn${prior.length === 1 ? "" : "s"} in this thread · hidden`;
      box.appendChild(sum);
      const body = document.createElement("div");
      body.className = "turnarchive-body";
      box.appendChild(body);
      els.orchLog.appendChild(box);
      const realLog = els.orchLog;
      els.orchLog = body;
      try {
        prior.forEach((turn, i) => { if (i) appendDivider("continued"); replay(turn); });
      } finally {
        els.orchLog = realLog;
      }
    }
    if (current) replay(current);
    updateUsage(last.usage || {});
    els.historyPanel.classList.remove("open");
    scrollOrch();
    return true;
  } catch (err) {
    if (canRestore()) addLine("error", "history failed: " + err);
    return false;
  }
}

async function openHistoryJob(id, restoreWorkspace = null) {
  const canRestore = () => !restoreWorkspace || (
    !ui.job && !ui.historyMode && els.workspace.value === restoreWorkspace &&
    !els.historyPanel.classList.contains("open") && !els.codexPanel.classList.contains("open")
  );
  try {
    const res = await fetch("/api/jobs/" + encodeURIComponent(id), { cache: "no-store" });
    const data = await res.json();
    if (!canRestore()) return;
    if (!res.ok) { addLine("error", data.error || "could not load job"); return; }
    const job = data.job || {};
    if (job.thread_id && job.kind === "resume" &&
        await openThreadHistory(job.thread_id, restoreWorkspace, job.id)) return;
    clearOrch();
    ui.historyMode = true;
    ui.job = job;
    const resume = job.thread_id ? () => {
      closeHistoryPanel();
      armFollowUp(job.id, job.thread_id);
    } : null;
    if (restoreWorkspace) {
      // Restored after a refresh: no banner, the statusbar already says done.
      els.directorSub.textContent = "last saved run · read-only";
      els.resumeBtn.hidden = true;
      els.resumeBtn.onclick = resume;
    } else {
      els.directorSub.textContent = "history · read-only transcript";
      showHistoryBanner(`viewing ${job.id} \u00b7 ${job.status || ""}`, job,
        resume ? [{ label: "resume session", action: resume }] : []);
    }
    addBriefMessage(job.brief || "(no brief)", job.attachments || [], job.id);
    for (const item of data.events || []) addOrchItem(item);
    updateUsage(job.usage || {});
    els.historyPanel.classList.remove("open");
    scrollOrch();
  } catch (err) {
    if (canRestore()) addLine("error", "history failed: " + err);
  }
}

function backToLive() {
  clearOrch();
  if (ui.historyMode) ui.job = null;
  ui.historyMode = false;
  clearFollowUp();
  els.directorSub.textContent = "plans · delegates · never edits";
  els.resumeBtn.hidden = true;
  els.historyPanel.classList.remove("open");
  fetchState();
}

function closeHistoryPanel() {
  els.historyPanel.classList.remove("open");
}

// --------------------------------------------------------------- follow-up
const COMPOSER_PLACEHOLDER = "Describe the build";

function armFollowUp(label, threadId) {
  ui.steerThread = threadId || null;
  els.followupLabel.textContent = `follow-up to ${label}`;
  els.followupChip.hidden = false;
  els.brief.placeholder = `Follow-up to ${label} — Enter sends, Esc sends now`;
  updateWin();
  els.brief.focus();
}

function clearFollowUp() {
  ui.steerThread = null;
  els.followupChip.hidden = true;
  els.brief.placeholder = COMPOSER_PLACEHOLDER;
  updateWin();
}

async function sendFollowUp(text, mode = "auto") {
  try {
    // Remember which job was on screen BEFORE the request. SSE can deliver the new
    // job's start event (and update ui.job) before this POST returns; comparing with
    // the post-event ui.job then mistook every new turn for a steer into itself and
    // drew the same message twice.
    const prevJobId = ui.job && ui.job.id ? String(ui.job.id) : "";
    const res = await fetch("/api/steer", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text, mode, thread_id: ui.steerThread || (ui.job && ui.job.thread_id),
                             attachments: ui.attachments.map((a) => a.path) }),
    });
    const data = await res.json();
    if (!res.ok) { addLine("error", data.error || "follow-up failed"); return false; }
    // A steer into the job already on screen reuses its id, so echoBrief would dedupe
    // it away; show that text as its own bubble instead.
    if (data.job && prevJobId && String(data.job.id) === prevJobId) {
      // A steer into the job on screen is not a new job: keep it out of data-job
      // (several steers can share one job) and let its steer card link to it.
      const pendingTurn = data.turn_id || data.pending_turn || nextPendingTurnId();
      const fb = addBriefMessage(text, [], null, pendingTurn);
      if (fb) {
        fb.dataset.steerTurn = String(pendingTurn);
        linkSteerCardToBubble(fb, text);
      }
    }
    else echoBrief(data.job, text, data.turn_id || data.pending_turn);
    ui.attachments = [];
    renderAttachments();
    return true;
  } catch (err) {
    addLine("error", "follow-up failed: " + err);
    return false;
  }
}

// ---------------------------------------------------------------- codex panel
function openCodex(tab) {
  closeSettings();
  els.codexPanel.classList.add("open");
  switchCxTab(tab || ui.cxTab);
}

function closeCodex() {
  els.codexPanel.classList.remove("open");
}

function switchCxTab(tab) {
  ui.cxTab = tab;
  for (const btn of els.cxTabs.querySelectorAll("button")) {
    btn.classList.toggle("active", btn.dataset.tab === tab);
  }
  const map = { status: els.cxStatus, sessions: els.cxSessions, skills: els.cxSkills,
                tools: els.cxTools, models: els.cxModels };
  for (const [key, node] of Object.entries(map)) node.hidden = key !== tab;
  if (tab === "status") loadCxStatus();
  if (tab === "sessions") loadCxSessions();
  if (tab === "skills") loadCxSkills();
  if (tab === "tools") loadCxTools();
  if (tab === "models") loadCxModels();
}

function cxCard(title, meta, desc) {
  const card = document.createElement("div");
  card.className = "cx-card";
  card.innerHTML = `<div class="cx-top"><span class="cx-title"></span><span class="cx-meta"></span></div>` +
    `<div class="cx-desc"></div>`;
  card.querySelector(".cx-title").textContent = title || "";
  card.querySelector(".cx-meta").textContent = meta || "";
  card.querySelector(".cx-desc").textContent = desc || "";
  return card;
}

function cxError(target, err) {
  target.innerHTML = "";
  const p = document.createElement("p");
  p.className = "hint";
  p.textContent = String(err);
  target.appendChild(p);
}

async function loadCxStatus() {
  els.cxStatusBody.innerHTML = '<p class="hint">loading…</p>';
  try {
    const [accRes, modelsRes] = await Promise.all([
      fetch("/api/native/account", { cache: "no-store" }),
      fetch("/api/native/models", { cache: "no-store" }),
    ]);
    const acc = await accRes.json();
    const models = await modelsRes.json();
    els.cxStatusBody.innerHTML = "";
    const account = acc.account || {};
    const info = account.account || {};
    const limits = acc.rateLimits || {};
    let desc = `auth: ${account.requiresOpenaiAuth ? "required" : "ok"} · user ${account.userId || "?"}`;
    if (info.email) desc += `\nemail: ${info.email}`;
    if (info.planType) desc += `\nplan: ${info.planType}`;
    if (limits.rateLimits) desc += `\nrate limits: ${JSON.stringify(limits.rateLimits)}`;
    const card = cxCard("account", "", desc);
    els.cxStatusBody.appendChild(card);
    const modelCard = cxCard("model", ui.job && ui.job.model || "", 
      `Orchestrator: ${els.modelChip.textContent}\ncontext window: ${fmtNum(ui.contextWindow)}\n` +
      `models available: ${(models.data || []).length}`);
    els.cxStatusBody.appendChild(modelCard);
    const threads = document.createElement("div");
    threads.className = "cx-row";
    const sb = document.createElement("button");
    sb.className = "ghost small";
    sb.textContent = "open sessions";
    sb.addEventListener("click", () => switchCxTab("sessions"));
    threads.appendChild(sb);
    modelCard.appendChild(threads);
  } catch (err) {
    cxError(els.cxStatusBody, err);
  }
}

async function loadCxSessions() {
  els.cxSessionList.innerHTML = '<p class="hint">loading…</p>';
  try {
    const res = await fetch("/api/native/threads", { cache: "no-store" });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "thread list failed");
    els.cxSessionList.innerHTML = "";
    for (const thread of data.threads || []) {
      const card = cxCard(thread.name || thread.preview || thread.id,
        `${thread.status || ""} · ${ago(thread.updatedAt)}`,
        `${thread.preview || ""}\n${thread.cwd || ""}\n${thread.model || ""}`);
      const row = document.createElement("div");
      row.className = "cx-row";
      const read = document.createElement("button");
      read.className = "ghost small";
      read.textContent = "read";
      read.addEventListener("click", () => readNativeThread(thread.id));
      const resume = document.createElement("button");
      resume.className = "ghost small";
      resume.textContent = "resume";
      resume.addEventListener("click", () => {
        closeCodex();
        armFollowUp(thread.id.slice(0, 8), thread.id);
      });
      row.append(read, resume);
      card.appendChild(row);
      els.cxSessionList.appendChild(card);
    }
    if (!(data.threads || []).length) {
      els.cxSessionList.innerHTML = '<p class="hint">no sessions</p>';
    }
  } catch (err) {
    cxError(els.cxSessionList, err);
  }
}

async function readNativeThread(threadId) {
  try {
    const res = await fetch("/api/native/thread/read", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ threadId }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "thread read failed");
    clearOrch();
    ui.historyMode = true;
    els.directorSub.textContent = "native thread · read-only transcript";
    showHistoryBanner(`native session ${threadId.slice(0, 8)}`, {}, [{
      label: "resume",
      action: () => {
        closeCodex();
        armFollowUp(threadId.slice(0, 8), threadId);
      },
    }]);
    for (const item of data.events || []) addOrchItem(item);
    closeCodex();
    scrollOrch();
  } catch (err) {
    addLine("error", "thread read failed: " + err);
  }
}

async function loadCxSkills() {
  els.cxSkillList.innerHTML = '<p class="hint">loading…</p>';
  try {
    const res = await fetch("/api/native/skills", { cache: "no-store" });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "skills failed");
    els.cxSkillList.innerHTML = "";
    for (const skill of data.skills || []) {
      const card = cxCard(skill.name, `${skill.scope || ""} · ${skill.enabled ? "on" : "off"}`,
        skill.description || skill.shortDescription || "");
      const row = document.createElement("div");
      row.className = "cx-row";
      const pill = document.createElement("span");
      pill.className = "cx-pill " + (skill.enabled ? "on" : "off");
      pill.textContent = skill.enabled ? "enabled" : "disabled";
      const toggle = document.createElement("button");
      toggle.className = "ghost small";
      toggle.textContent = skill.enabled ? "disable" : "enable";
      toggle.addEventListener("click", async () => {
        const r = await fetch("/api/native/skills/toggle", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ name: skill.name, path: skill.path, enabled: !skill.enabled }),
        });
        const d = await r.json();
        if (!r.ok) addLine("error", d.error || "skill toggle failed");
        loadCxSkills();
      });
      row.append(pill, toggle);
      card.appendChild(row);
      if (skill.path) {
        const path = document.createElement("div");
        path.className = "cx-meta";
        path.style.marginTop = "4px";
        path.textContent = skill.path;
        path.title = skill.path;
        card.appendChild(path);
      }
      els.cxSkillList.appendChild(card);
    }
    if (!(data.skills || []).length) els.cxSkillList.innerHTML = '<p class="hint">no skills found</p>';
  } catch (err) {
    cxError(els.cxSkillList, err);
  }
}

async function saveCxSkill() {
  const name = els.cxSkillName.value.trim();
  const description = els.cxSkillDesc.value.trim();
  const body = els.cxSkillBody.value.trim();
  if (!name || !description || !body) {
    els.cxSkillMsg.textContent = "name, description and body are all required";
    return;
  }
  els.cxSkillSave.disabled = true;
  try {
    const res = await fetch("/api/native/skills/save", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name, description, body }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "save failed");
    els.cxSkillMsg.textContent = "saved " + (data.skill && data.skill.path);
    els.cxSkillName.value = "";
    els.cxSkillDesc.value = "";
    els.cxSkillBody.value = "";
    loadCxSkills();
  } catch (err) {
    els.cxSkillMsg.textContent = String(err);
  } finally {
    els.cxSkillSave.disabled = false;
  }
}

async function loadCxTools() {
  els.cxToolsBody.innerHTML = '<p class="hint">loading MCP servers…</p>';
  try {
    const res = await fetch("/api/native/mcp", { cache: "no-store" });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "mcp list failed");
    els.cxToolsBody.innerHTML = "";
    for (const server of data.servers || []) {
      const status = server.runtimeStatus && (server.runtimeStatus.type || server.runtimeStatus.status || server.runtimeStatus);
      const card = cxCard(server.name, typeof status === "string" ? status : "",
        server.toolsError ? "tools error: " + server.toolsError : `${(server.tools || []).length} tools`);
      for (const tool of server.tools || []) {
        const box = document.createElement("div");
        box.className = "cx-tool";
        box.innerHTML = `<div class="cx-top"><span class="cx-title"></span><span class="cx-meta"></span></div>` +
          `<div class="cx-args"></div><div class="cx-run"><input placeholder="{}"><button class="ghost small">call</button></div>` +
          `<pre hidden></pre>`;
        box.querySelector(".cx-title").textContent = tool.name;
        box.querySelector(".cx-meta").textContent = tool.description || "";
        box.querySelector(".cx-args").textContent = tool.inputSchema
          ? "args: " + Object.keys((tool.inputSchema.properties) || {}).join(", ")
          : "";
        const input = box.querySelector("input");
        const btn = box.querySelector("button");
        const out = box.querySelector("pre");
        btn.addEventListener("click", async () => {
          let args;
          try { args = input.value.trim() ? JSON.parse(input.value) : {}; }
          catch { out.hidden = false; out.textContent = "arguments must be JSON"; return; }
          btn.disabled = true;
          out.hidden = false;
          out.textContent = "calling…";
          try {
            const r = await fetch("/api/native/mcp/call", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ server: server.name, tool: tool.name, arguments: args }),
            });
            const d = await r.json();
            out.textContent = r.ok ? prettyJson(d.result, 12000) : (d.error || "call failed");
          } catch (err) {
            out.textContent = String(err);
          } finally {
            btn.disabled = false;
          }
        });
        card.appendChild(box);
      }
      els.cxToolsBody.appendChild(card);
    }
    if (!(data.servers || []).length) els.cxToolsBody.innerHTML = '<p class="hint">no MCP servers</p>';
  } catch (err) {
    cxError(els.cxToolsBody, err);
  }
}

async function loadCxModels() {
  els.cxModelList.innerHTML = '<p class="hint">loading…</p>';
  try {
    const res = await fetch("/api/native/models", { cache: "no-store" });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "models failed");
    els.cxModelList.innerHTML = "";
    for (const model of data.data || []) {
      const card = cxCard(model.displayName || model.id,
        `${model.id}${model.provider ? " · " + model.provider : ""}`,
        model.description || "");
      const row = document.createElement("div");
      row.className = "cx-row";
      const use = document.createElement("button");
      use.className = "ghost small";
      use.textContent = "use for next turn";
      use.addEventListener("click", async () => {
        const r = await fetch("/api/native/model", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ model: model.id }),
        });
        const d = await r.json();
        if (!r.ok) addLine("error", d.error || "model change failed");
        else els.modelChip.textContent = model.id;
      });
      row.appendChild(use);
      card.appendChild(row);
      els.cxModelList.appendChild(card);
    }
  } catch (err) {
    cxError(els.cxModelList, err);
  }
}

// ---------------------------------------------------------------- events
function handleEvent(ev) {
  if (!ev || typeof ev !== "object") return;
  if (ev.seq) {
    if (ui.seen.has(ev.seq)) return;
    ui.seen.add(ev.seq);
    if (ui.seen.size > 4000) ui.seen = new Set([...ui.seen].slice(-2000));
  }

  switch (ev.type) {
    case "workspace":
      if (ev.replay) break;  // /api/state already set it; a replayed one would clear the restored log
      els.workspace.value = ev.workspace || "";
      resetWorker("");
      clearOrch();
      showReport("");
      setFlow("idle");
      ui.lastPreviewKey = "";
      fetchState();
      break;
    case "job": {
      if (ev.replay) break;  // past starts/ends: /api/state and the history restore carry them
      const job = ev.job || {};
      if (ev.event === "queued") {
        // One builder at a time: this job waits its turn. It must NOT take over the
        // column or the status - the running one still owns them.
        addQueued(job);
        break;
      }
      if (ev.event === "start" && ev.queued) dropQueued();
      // A started job replaces the last one in the strip; refresh it from the server
      // so the queue order and statuses are exact rather than guessed.
      if (ev.event === "start" || ev.event === "end" || ev.event === "stopping" ||
          ev.event === "thread") fetchTabs();
      ui.job = job;
      setStatus(job.status);
      updateUsage(job.usage);
      updateDirectorTps();
      if (job.context_window) { ui.contextWindow = job.context_window; updateWin(); }
      if (ev.event === "start") {
        ui.startedAt = (job.started || Date.now() / 1000) * 1000;
        ui.autoOpenAllowed = true;
        ui.activity.turnStart = Date.now();
        const continuing = Boolean(job.thread_id && job.thread_id === ui.steerThread);
        clearFollowUp();
        clearTimeout(ui.flowTimer);
        setFlow("brief");
        // Each NEW turn starts its own builder run. Without this the pane kept the
        // previous turn's transcript, which after a project switch read as the
        // wrong project's logs (Leon 2026-12-13). A resume is the same session, so
        // its builder transcript stays: steering must not wipe the builder column.
        if (job.kind !== "resume") {
          resetWorker("");
          showReport("");
        }
        if (job.kind === "resume") {
          // Same session, new turn: keep what is on screen instead of wiping it.
          ui.historyMode = false;
          els.directorSub.textContent = "continuing that session";
          els.resumeBtn.hidden = true;
          if (continuing) appendDivider("continued");
          // Retire queued steercards that the resume is about to consume.
          for (const sc of document.querySelectorAll(".steercard.queued")) {
            sc.remove();
          }
          ui.steerCardBubbleId = null;
          echoBrief(job, job.brief || "");
          fetchState();
        } else {
          backToLive();
          echoBrief(job, job.brief || "");
        }
      }
      if (ev.event === "end") {
        ui.startedAt = 0;
        clearActivity();
        if (job.error) addLine("error", job.error);
        setFlow(job.error ? "idle" : "reply");
        clearTimeout(ui.flowTimer);
        ui.flowTimer = setTimeout(() => { if (!ui.running) setFlow("idle"); }, 6000);
        setTimeout(() => {
          if (ui.job && ui.job.id === job.id) reconcileRun(job.id);
        }, 600);
      }
      break;
    }
    case "orch":
      if (ev.job_id && ui.job && ev.job_id !== ui.job.id) break;
      if (!ev.replay && ui.running && (ev.item || {}).kind === "message" && (ui.flow === "brief" || ui.flow === "idle")) setFlow("plan");
      addOrchItem(ev.item || {});
      break;
    case "steer":
      if (ev.job_id && ui.job && ev.job_id !== ui.job.id) break;
      if (ev.steer) steerCard(ev.steer, ev.steerIdentity || null);
      break;
    case "builder_steer":
      // A chat steer also reached the Worker: it is working on new input now, so the
      // previous step's Done popup goes away and the Worker column refreshes.
      if (ui.freshSession || ui.pinnedJob) break;
      showReport("");
      fetchState();
      break;
    case "worker":
      // A replayed chunk belongs to an older run: the hub keeps only the last
      // few minutes of events, so replay mixed projects' transcripts in one
      // pane (Firechess output in a call-page session, Leon 2026-12-13).
      // /api/state carries the current log's tail instead.
      if (ev.replay || ui.freshSession || ui.pinnedJob) break;
      if (ev.reset) resetWorker(ev.text || "");
      else appendWorker(ev.text || "");
      // The Worker producing output again means the previous step's report popup is
      // stale and must not hang over the running step (Leon, 2026-12-15).
      if ((ev.text || "").trim()) showReport("");
      setFlow("build");
      detectActivity();
      break;
    case "report":
      if (ui.freshSession || ui.pinnedJob) break;
      showReport(ev.text || "");
      if (!ev.replay) setFlow("report");
      break;
    case "gate": {
      const gate = ev.gate || {};
      const line = gate.passed
        ? `eyes gate: opened ${(gate.viewed || []).length} of ${(gate.shots || []).length} shots`
        : `eyes gate: opened ${(gate.viewed || []).length} of ${(gate.shots || []).length} shots` +
          (gate.bounced ? " - bounced back to the Orchestrator" : " - not met");
      addLine(gate.passed ? "raw" : "error", line);
      break;
    }
    case "limits": updateLimits(ev.limits || null); break;
    case "brief":
      addBriefChild(ev.name, ev.text);
      if (!ev.replay && ui.running) setFlow("plan");
      break;
    case "preview": onPreviewEvent(ev); break;
    case "media": addMedia(ev.media); break;
    case "metrics": updateMetrics(ev.metrics); break;
  }
}

function addBriefChild(name, text) {
  // Task briefs from .orchestrator/task-N.md, shown inline.
  const id = "brief-" + name;
  if (document.getElementById(id)) return;
  hideEmpty();
  const card = document.createElement("details");
  card.className = "briefcard";
  card.id = id;
  card.open = false;                     // starts minimized; the arrow follows the real state
  card.innerHTML = `<summary class="brief-head"><span>task brief \u2192 Worker \u00B7 ${escapeHtml(name)}</span><span class="bstate">▸</span></summary>`;
  card.addEventListener("toggle", () => { card.querySelector(".bstate").textContent = card.open ? "▾" : "▸"; });
  const pre = document.createElement("pre");
  pre.textContent = text || "(empty)";
  card.appendChild(pre);
  els.orchLog.appendChild(card);
  scrollOrch();
}

let EVENT_SOURCE = null;
let RECONNECT_TIMER = 0;

function connect() {
  // Resume from the last event this page rendered, so a drop costs nothing: the
  // server replays only what was missed (Last-Event-ID does the same for the
  // browser's own retries). A dead stream used to need a page reload.
  if (EVENT_SOURCE) {
    try { EVENT_SOURCE.close(); } catch (e) { /* already closed */ }
  }
  clearTimeout(RECONNECT_TIMER);
  const es = new EventSource("/api/events?since=" + (ui.lastSeq || 0));
  EVENT_SOURCE = es;
  es.onmessage = (msg) => {
    ui.lastEventAt = Date.now();
    try {
      const ev = JSON.parse(msg.data);
      if (ev && ev.seq) {
        // A lower seq means the server restarted: its counter began again, so the
        // old high-water mark would ask for events that will never exist.
        ui.lastSeq = (ev.seq < (ui.lastSeq || 0)) ? ev.seq : Math.max(ui.lastSeq || 0, ev.seq);
      }
      handleEvent(ev);
    } catch (err) { console.warn("bad event", err); }
  };
  es.onerror = () => {
    if (ui.running) els.statusPill.textContent = "reconnecting…";
    if (es.readyState === EventSource.CLOSED) {
      RECONNECT_TIMER = setTimeout(connect, 1500);
    }
  };
  es.onopen = () => {
    ui.lastEventAt = Date.now();
    if (ui.job) setStatus(ui.job.status);
    if (ui.running) {
      fetchState();
      if (ui.job) reconcileRun(ui.job.id);
    }
  };
}

// A silent stream (proxy killed it, the PC slept) never fires onerror in some
// browsers. Watch for silence while a turn is running and rebuild the connection.
setInterval(() => {
  if (!ui.running) return;
  if (Date.now() - (ui.lastEventAt || 0) > 90000) {
    console.warn("event stream silent for 90 s; reconnecting");
    connect();
  }
}, 10000);

// A light backstop while a turn runs: /api/state carries job status, usage, the
// builder tail and the report, so a missed event cannot leave the page stale.
setInterval(() => {
  if (ui.running || ui.steerThread) fetchState();
}, 5000);

// ------------------------------------------------------------------ state
async function fetchState() {
  try {
    const res = await fetch("/api/state", { cache: "no-store" });
    const st = await res.json();
    els.workspace.value = st.workspace || "";
    els.modelChip.textContent = st.model || st.profile || "codex";
    if (els.workflowChip) {
      const wf = st.workflow || null;
      els.workflowChip.hidden = !wf;
      els.workflowChip.textContent = wf ? wf.title : "";
      els.workflowChip.title = wf
        ? `Active workflow: ${wf.title}${wf.description ? "\n" + wf.description : ""}`
        : "";
    }
    if (els.flowDirModel) els.flowDirModel.textContent = String(st.model || "astra").replace(/^gpt-/, "") || "astra";
    ui.contextWindow = st.context_window || 60000;
    updateWin();
    updateUsage(st.job ? st.job.usage : {});
    if (st.metrics) updateMetrics(st.metrics);
    if (st.limits) updateLimits(st.limits);
    if (st.job && !(ui.freshSession && !st.running)) {
      ui.job = st.job;
      updateUsage(st.job.usage);
      updateDirectorTps();
      if (st.running) ui.startedAt = (st.job.started || Date.now() / 1000) * 1000;
      setStatus(st.job.status);
      if (st.running && ui.flow === "idle") setFlow("plan");
      if (st.running && !ui.freshSession) restoreLiveLog(st.job);
    } else {
      setStatus("idle");
    }
    if (!ui.freshSession && st.worker && st.worker.text && (!ui.workerText || !st.running) && !ui.pinnedJob) resetWorker(st.worker.text);
    // The server owns whether a report is current: a null report while the Worker is
    // on a newer step must hide the old popup, not leave it up (Leon, 2026-12-15).
    if (!ui.freshSession && !ui.pinnedJob) showReport(st.report || "");
    renderBuilderMeta(st.jobs || []);
    const selectedRecently = Date.now() - (ui.previewSelectedAt || 0) < 2000;
    if (st.preview && !selectedRecently) setPreview(st.preview, { force: st.running, autoOpen: false });
    fillPicker(st.html_files || [], st.images || []);
    return st;
  } catch (err) {
    console.warn("state failed", err);
  }
}

function fillPicker(files, images) {
  const sel = els.previewPicker;
  const current = sel.value;
  sel.innerHTML = '<option value="">auto · this run</option>';
  const htmlGroup = document.createElement("optgroup");
  htmlGroup.label = "HTML";
  for (const f of files) {
    const opt = document.createElement("option");
    opt.value = f;
    opt.textContent = f;
    htmlGroup.appendChild(opt);
  }
  sel.appendChild(htmlGroup);
  if (images && images.length) {
    const imgGroup = document.createElement("optgroup");
    imgGroup.label = "images";
    for (const f of images) {
      const opt = document.createElement("option");
      opt.value = f;
      opt.textContent = f;
      imgGroup.appendChild(opt);
    }
    sel.appendChild(imgGroup);
  }
  if (current) sel.value = current;
}

// ---------------------------------------------------------------- actions
async function submitComposer() {
  const text = els.brief.value.trim();
  if (!text) return;
  if (text.startsWith("/")) { await runSlashCommand(text); return; }
  if (ui.steerThread) {
    if (await sendFollowUp(text, "auto")) els.brief.value = "";
    return;
  }
  if (!ui.running && !ui.freshSession && ui.job && ui.job.thread_id) {
    // Same as the Codex TUI: a message after a finished turn continues that thread.
    if (await sendFollowUp(text, "auto")) els.brief.value = "";
    return;
  }
  if (ui.running) {
    // Codex default: type while working, Enter queues into the active turn.
    try {
      const res = await fetch("/api/steer", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text, mode: "auto", thread_id: ui.job && ui.job.thread_id }),
      });
      const data = await res.json();
      if (!res.ok) { addLine("error", data.error || "steer failed"); return; }
      els.brief.value = "";
      // A queued message is provisional until the server confirms its own turn.
      // Carry that client turn id so a later confirmed resume reconciles this row.
      const pendingTurnId = data.turn_id || data.pending_turn || nextPendingTurnId();
      const queuedBubble = addBriefMessage(text, [], null, pendingTurnId);
      if (queuedBubble) {
        queuedBubble.dataset.steerTurn = pendingTurnId;
        // The SSE steer event may have arrived before this response; reconcile
        // now so the steer card does not also print the same message text.
        linkSteerCardToBubble(queuedBubble, text);
      }
    } catch (err) {
      addLine("error", "steer failed: " + err);
    }
    return;
  }
  els.runBtn.disabled = true;
  try {
    const res = await fetch("/api/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ brief: text, attachments: ui.attachments.map((a) => a.path),
                             builderTerminal: builderTerminalOn() }),
    });
    const data = await res.json();
    if (!res.ok) {
      addLine("error", data.error || "could not start the job");
      els.runBtn.disabled = false;
      return;
    }
    els.brief.value = "";
    ui.freshSession = false;
    ui.attachments = [];
    renderAttachments();
    if (data.queued) {
      // It is not running yet: one line, no job takeover, no cleared builder column.
      addQueued(data.job || { id: "", label: text });
      els.runBtn.disabled = false;
      return;
    }
    echoBrief(data.job, text, data.turn_id || data.pending_turn);
  } catch (err) {
    addLine("error", "network: " + err);
    els.runBtn.disabled = false;
  }
}

async function sendNow(text) {
  if (!text) return;
  if (await sendFollowUp(text, "now")) els.brief.value = "";
}

const SLASH_COMMANDS = [
  { cmd: "/help", desc: "list the commands" },
  { cmd: "/status", desc: "account, limits, codex status" },
  { cmd: "/sessions", desc: "native Codex sessions" },
  { cmd: "/skills", desc: "skills: list, toggle, save" },
  { cmd: "/mcp", desc: "MCP servers and tools" },
  { cmd: "/models", desc: "models available to the Orchestrator" },
  { cmd: "/model", desc: "switch the Orchestrator model", arg: "<id>" },
  { cmd: "/compact", desc: "compact this thread" },
  { cmd: "/steer", desc: "queue text into the running turn", arg: "<text>" },
  { cmd: "/now", desc: "interrupt and send now", arg: "<text>" },
  { cmd: "/queue", desc: "start a NEW job after the current one", arg: "<brief>" },
  { cmd: "/stop", desc: "stop the Orchestrator and the Worker" },
  { cmd: "/new", desc: "start a fresh session" },
];

function slashSuggestions() {
  const m = els.brief.value.match(/^\/([A-Za-z]*)$/);
  if (!m || els.brief.selectionStart !== els.brief.value.length) return [];
  const q = ("/" + m[1]).toLowerCase();
  return SLASH_COMMANDS.filter((c) => c.cmd.startsWith(q));
}

function closeSlashMenu() {
  els.slashMenu.hidden = true;
  els.slashMenu.innerHTML = "";
  ui.slashIndex = 0;
}

function renderSlashMenu() {
  const list = slashSuggestions();
  if (!list.length) { closeSlashMenu(); return; }
  ui.slashIndex = Math.min(ui.slashIndex || 0, list.length - 1);
  els.slashMenu.innerHTML = "";
  list.forEach((c, i) => {
    const item = document.createElement("button");
    item.type = "button";
    item.className = "slash-item" + (i === ui.slashIndex ? " active" : "");
    item.dataset.cmd = c.cmd;
    const name = document.createElement("span");
    name.className = "scmd";
    name.textContent = c.cmd + (c.arg ? " " + c.arg : "");
    const desc = document.createElement("span");
    desc.className = "sdesc";
    desc.textContent = c.desc;
    item.append(name, desc);
    item.addEventListener("mousedown", (e) => { e.preventDefault(); acceptSlash(indexOf(item)); });
    els.slashMenu.appendChild(item);
  });
  els.slashMenu.hidden = false;
}

function indexOf(node) {
  return Array.from(els.slashMenu.children).indexOf(node);
}

function acceptSlash(index) {
  const list = slashSuggestions();
  const pick = list[index || 0];
  if (!pick) { closeSlashMenu(); return; }
  els.brief.value = pick.cmd + " ";
  closeSlashMenu();
  els.brief.focus();
}

async function runSlashCommand(text) {
  const [cmd, ...rest] = text.split(/\s+/);
  const arg = rest.join(" ");
  const say = (msg) => addLine("raw", msg);
  switch (cmd.toLowerCase()) {
    case "/help":
      say("/status /sessions /skills /mcp /models /compact /model <id> /steer <text> /now <text> /queue <brief> /stop /new");
      break;
    case "/status": openCodex("status"); break;
    case "/sessions": openCodex("sessions"); break;
    case "/skills": openCodex("skills"); break;
    case "/mcp":
    case "/tools": openCodex("tools"); break;
    case "/models": openCodex("models"); break;
    case "/compact":
      try {
        const res = await fetch("/api/native/compact", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
        const data = await res.json();
        if (!res.ok) throw new Error(data.error || "compact failed");
        say("compaction started");
      } catch (err) { addLine("error", String(err)); }
      break;
    case "/model":
      if (!arg) { addLine("error", "usage: /model <id>"); break; }
      try {
        const res = await fetch("/api/native/model", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ model: arg }) });
        const data = await res.json();
        if (!res.ok) throw new Error(data.error || "model change failed");
        els.modelChip.textContent = arg;
        say("next turn uses " + arg);
      } catch (err) { addLine("error", String(err)); }
      break;
    case "/steer": if (arg) await sendNowOrQueue(arg, "auto"); break;
    case "/now": if (arg) await sendNowOrQueue(arg, "now"); break;
    case "/queue": {
      // A NEW job while one is running: it waits its turn in its own folder and gets
      // its own builder tab. (Enter alone steers into the running job instead.)
      if (!arg) { addLine("error", "usage: /queue <brief> - starts a new job after the current one"); break; }
      try {
        const res = await fetch("/api/run", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ brief: arg, attachments: ui.attachments.map((a) => a.path),
                                 builderTerminal: builderTerminalOn() }),
        });
        const data = await res.json();
        if (!res.ok) { addLine("error", data.error || "could not queue that job"); break; }
        ui.attachments = [];
        renderAttachments();
        if (data.queued) addQueued(data.job || { id: "", label: arg });
        else echoBrief(data.job, arg);
        fetchTabs();
      } catch (err) { addLine("error", String(err)); }
      break;
    }
    case "/stop": await stopJob(); break;
    case "/new": {
      // Tell the server first: /api/state falls back to the last job and would
      // otherwise refill the builder column with the finished run's log.
      try {
        const res = await fetch("/api/new", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: "{}",
        });
        if (!res.ok) {
          const data = await res.json().catch(() => ({}));
          addLine("error", data.error || "could not start a new session");
          break;
        }
      } catch (err) { addLine("error", "network: " + err); break; }
      ui.freshSession = true;
      ui.steerThread = null;
      ui.job = null;
      ui.pinnedJob = "";
      renderBuilderMeta([]);          // a new session starts with no tabs
      clearFollowUp();
      clearOrch();
      resetWorker("");
      showReport("");
      els.directorSub.textContent = "new session · next brief starts fresh";
      els.resumeBtn.hidden = true;
      addLine("raw", "new session · your next brief starts a fresh thread");
      focusComposer();
      break;
    }
    default:
      addLine("error", "unknown command " + cmd + " · /help");
  }
  els.brief.value = els.brief.value.startsWith("/") ? "" : els.brief.value;
}

async function sendNowOrQueue(text, mode) {
  try {
    const res = await fetch("/api/steer", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text, mode, thread_id: ui.job && ui.job.thread_id }),
    });
    const data = await res.json();
    if (!res.ok) addLine("error", data.error || "steer failed");
  } catch (err) {
    addLine("error", String(err));
  }
}

function focusComposer() {
  els.brief.focus();
}

async function stopJob() {
  els.stopBtn.disabled = true;
  clearActivity();
  try {
    await fetch("/api/stop", { method: "POST" });
  } catch (err) {
    addLine("error", "stop failed: " + err);
  } finally {
    els.stopBtn.disabled = false;
  }
}

async function setWorkspace() {
  const path = els.workspace.value.trim();
  if (!path) return;
  try {
    const res = await fetch("/api/workspace", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ path }),
    });
    const data = await res.json();
    if (!res.ok) { alert(data.error || "could not use that folder"); return; }
    clearOrch();
    resetWorker("");
    showReport("");
    els.mediaRail.hidden = true;
    els.railItems.innerHTML = "";
    APP = null;
  } catch (err) {
    alert("network: " + err);
  }
}

async function choosePreview(file) {
  if (!file) {
    try {
      await fetch("/api/preview", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ clear: true }),
      });
      fetchState();
    } catch (err) { alert("network: " + err); }
    return;
  }
  try {
    const res = await fetch("/api/preview", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ file }),
    });
    const data = await res.json();
    if (!res.ok) { alert(data.error || "cannot preview that file"); return; }
    openDrawer();
    fetchState();
  } catch (err) {
    alert("network: " + err);
  }
}

// ------------------------------------------------------------------ settings
const SKINS = ["midnight", "terminal", "cyberpunk"];

function applySkin(name, persist = true) {
  const skin = SKINS.includes(name) ? name : "midnight";
  if (skin === "midnight") delete document.body.dataset.skin;
  else document.body.dataset.skin = skin;
  if (persist) localStorage.setItem("orch.skin", skin);
  document.querySelectorAll("#setSkins .skin-opt").forEach((b) =>
    b.classList.toggle("on", b.dataset.skin === skin));
}

/* Show or hide the flow strip (Settings > Flow strip); kept in localStorage like the skin. */
function applyFlow(on, persist = true) {
  document.body.classList.toggle("no-flow", !on);
  if (persist) localStorage.setItem("orch.flow", on ? "1" : "0");
  if (els.setFlow) els.setFlow.checked = on;
}

/* Run the builder in its own visible Windows Terminal tab (Settings > Builder terminal). */
function builderTerminalOn() {
  return localStorage.getItem("orch.builderTerminal") !== "0";
}

function applyBuilderTerminal(on, persist = true) {
  if (persist) localStorage.setItem("orch.builderTerminal", on ? "1" : "0");
  if (els.setBuilderTerminal) els.setBuilderTerminal.checked = on;
}

/* Workflows (Settings > Workflow): a named playbook added to the Orchestrator's instructions. */
let workflowsData = [];

function showWorkflowDesc() {
  if (!els.setWorkflowMsg) return;
  const id = els.setWorkflow ? els.setWorkflow.value : "";
  const wf = workflowsData.find((w) => w.id === id);
  els.setWorkflowMsg.textContent = wf
    ? (wf.description || "")
    : "Standard: the Orchestrator runs its normal instructions with no workflow added.";
}

async function loadWorkflows() {
  if (!els.setWorkflow) return;
  try {
    const res = await fetch("/api/workflows", { cache: "no-store" });
    if (!res.ok) { els.setWorkflowMsg.textContent = "Could not load workflows."; return; }
    const data = await res.json();
    workflowsData = data.workflows || [];
    const active = data.active || "";
    els.setWorkflow.innerHTML = '<option value="">Standard (no workflow)</option>' +
      workflowsData.map((w) =>
        `<option value="${escapeHtml(w.id)}">${escapeHtml(w.title)}${w.personal ? " · personal" : ""}</option>`
      ).join("");
    els.setWorkflow.value = active;
    showWorkflowDesc();
  } catch (err) {
    els.setWorkflowMsg.textContent = "Could not reach the workflows API.";
  }
}

async function applyWorkflow() {
  if (!els.setWorkflow) return;
  const id = els.setWorkflow.value;
  els.setWorkflowApply.disabled = true;
  try {
    const res = await fetch("/api/workflows", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ id }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "could not save the workflow");
    workflowsData = data.workflows || [];
    els.setWorkflow.value = data.active || "";
    const wf = workflowsData.find((w) => w.id === data.active);
    els.setWorkflowMsg.textContent = data.active
      ? `Workflow set to ${wf ? wf.title : data.active} — applies from the next turn.`
      : "Workflow set to Standard — applies from the next turn.";
    addLine("raw", data.active ? `Workflow → ${wf ? wf.title : data.active}` : "Workflow → Standard");
    fetchState();
  } catch (err) {
    els.setWorkflowMsg.textContent = String(err);
  } finally {
    els.setWorkflowApply.disabled = false;
  }
}

async function loadSettingsModels() {
  if (!els.setModel) return;
  const current = (ui.job && ui.job.model) || els.modelChip.textContent.trim();
  let items = [];
  try {
    const res = await fetch("/api/native/models", { cache: "no-store" });
    const data = await res.json();
    items = (data.data || [])
      .map((m) => ({ id: m.id, name: m.displayName || m.id }))
      .filter((m) => m.id);
  } catch { /* the current model below still shows */ }
  if (current && !items.some((m) => m.id === current)) {
    items.unshift({ id: current, name: current + " (current)" });
  }
  els.setModel.innerHTML = items
    .map((m) => `<option value="${escapeHtml(m.id)}">${escapeHtml(m.name)}</option>`)
    .join("");
  if (current) els.setModel.value = current;
  els.setModelCustom.value = current || "";
}

async function applyDirectorModel() {
  const model = (els.setModelCustom.value.trim() || els.setModel.value || "").trim();
  if (!model) return;
  els.setModelApply.disabled = true;
  try {
    const res = await fetch("/api/native/model", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ model }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "model change failed");
    els.modelChip.textContent = model;
    els.setModelMsg.textContent = `next turn uses ${model}`;
    addLine("raw", `Orchestrator model ? ${model}`);
  } catch (err) {
    els.setModelMsg.textContent = String(err);
  } finally {
    els.setModelApply.disabled = false;
  }
}

async function showBuilderChoice() {
  if (!els.setLocalSaved) return;
  try {
    const res = await fetch("/api/builder-model", { cache: "no-store" });
    const data = await res.json();
    const c = data.builder;
    els.setLocalSaved.textContent = c
      ? `Worker uses ${c.model} on ${c.url}`
      : "Worker uses the default: qwen4 on 127.0.0.1:8097";
    els.setLocalSaved.dataset.url = c ? c.url : "";
    els.setLocalSaved.dataset.model = c ? c.model : "";
  } catch {
    els.setLocalSaved.textContent = "";
  }
}

async function pickBuilderModel(url, model, kind, maxModelLen) {
  if (!url || !model) return;
  els.setLocalSaved.textContent = `saving ${model} on ${url}…`;
  try {
    const res = await fetch("/api/builder-model", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url, model, kind: kind || "", max_model_len: maxModelLen || null }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "could not save the Worker model");
    els.setLocalSaved.textContent = `Worker uses ${data.builder.model} on ${data.builder.url}`;
    addLine("raw", `Worker model ? ${model} @ ${url}`);
    detectLocalModels();
  } catch (err) {
    els.setLocalSaved.textContent = String(err);
  }
}

async function clearBuilderModel() {
  try {
    await fetch("/api/builder-model", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ clear: true }),
    });
    addLine("raw", "Worker model ? back to the default (qwen4 on 8097)");
    detectLocalModels();
  } catch (err) {
    els.setLocalSaved.textContent = String(err);
  }
}

async function showVisionChoice() {
  if (!els.setVisionSaved) return;
  try {
    const res = await fetch("/api/vision-model", { cache: "no-store" });
    const data = await res.json();
    els.setVisionSaved.textContent = data.vision
      ? `vision uses ${data.vision.model} on ${data.vision.url}`
      : "no vision model picked — screenshots are only described for an Orchestrator that can see them";
    els.setVisionSaved.dataset.url = data.vision ? data.vision.url : "";
    els.setVisionSaved.dataset.model = data.vision ? data.vision.model : "";
  } catch {
    els.setVisionSaved.textContent = "";
  }
}

async function pickVisionModel(url, model, kind) {
  if (!url || !model) return;
  els.setVisionSaved.textContent = `saving ${model} on ${url}…`;
  try {
    const res = await fetch("/api/vision-model", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url, model, kind: kind || "" }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "could not save the vision model");
    els.setVisionSaved.textContent = `vision uses ${data.vision.model} on ${data.vision.url}`;
    addLine("raw", `vision model → ${model} @ ${url}`);
    detectLocalModels();
  } catch (err) {
    els.setVisionSaved.textContent = String(err);
  }
}

async function clearVisionModel() {
  try {
    await fetch("/api/vision-model", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ clear: true }),
    });
    addLine("raw", "vision model → cleared");
    detectLocalModels();
  } catch (err) {
    els.setVisionSaved.textContent = String(err);
  }
}

async function detectLocalModels() {
  if (!els.setLocalList) return;
  const custom = els.setLocalUrl.value.trim();
  const network = !!(els.setLocalNetwork && els.setLocalNetwork.checked);
  els.setLocalList.innerHTML = `<p class="hint">${network ? "scanning the PC, tailnet and LAN…" : "scanning the PC…"}</p>`;
  const params = new URLSearchParams();
  if (custom) params.set("url", custom);
  if (network) params.set("network", "1");
  const url = "/api/local-models" + (params.toString() ? "?" + params.toString() : "");
  try {
    const res = await fetch(url, { cache: "no-store" });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "detect failed");
    showBuilderChoice();
    showVisionChoice();
    els.setLocalList.innerHTML = "";
    if (els.setVisionList) els.setVisionList.innerHTML = "";
    const found = data.servers || [];
    const reachable = found.filter((s) => s.ok || s.source === "saved");
    const visionCards = [];
    if (!reachable.length) {
      els.setLocalList.innerHTML = '<p class="hint">no model servers answered. Start one (Ollama, LM Studio, vLLM, llama.cpp…), type its url above and press detect.</p>';
      if (els.setVisionList) els.setVisionList.innerHTML = '<p class="hint">no vision model found</p>';
      return;
    }
    for (const server of reachable) {
      const roles = server.roles || {};
      const chatIds = (server.models || []).filter((id) => !roles[id] || roles[id] === "chat");
      const visionIds = (server.models || []).filter((id) => roles[id] === "vision");
      if (visionIds.length) visionCards.push({ server, ids: visionIds });
      const card = document.createElement("div");
      card.className = "local-card" + (server.ok ? " on" : "");
      const head = document.createElement("div");
      head.className = "local-head";
      const where = server.source && server.source !== "pc" ? ` · ${server.source}` : "";
      head.textContent = (server.ok ? "● " : "○ ") + server.url + (server.kind ? ` · ${server.kind}` : "") + where;
      card.appendChild(head);
      if (!server.ok) {
        const err = document.createElement("div");
        err.className = "local-models";
        err.textContent = server.error || "not reachable";
        card.appendChild(err);
      } else if (!chatIds.length) {
        const none = document.createElement("div");
        none.className = "local-models";
        none.textContent = visionIds.length
          ? "vision model only — it is in the vision section below, not a Worker"
          : "server answered, but listed no chat models";
        card.appendChild(none);
      } else {
        const models = document.createElement("div");
        models.className = "local-models";
        for (const id of chatIds) {
          const b = document.createElement("button");
          b.type = "button";
          b.className = "ghost small local-pick";
          const selected = els.setLocalSaved.dataset.url === server.url
            && els.setLocalSaved.dataset.model === id;
          b.textContent = (selected ? "✓ " : "") + id;
          b.title = `use ${id} on ${server.url}`;
          b.addEventListener("click", () => pickBuilderModel(server.url, id, server.kind, server.max_model_len));
          models.appendChild(b);
        }
        card.appendChild(models);
        if (visionIds.length) {
          const note = document.createElement("div");
          note.className = "local-models";
          note.textContent = `+ vision: ${visionIds.join(", ")} (see vision section)`;
          card.appendChild(note);
        }
      }
      els.setLocalList.appendChild(card);
    }
    if (els.setVisionList) {
      if (!visionCards.length) {
        els.setVisionList.innerHTML = '<p class="hint">no vision model found on these servers. Start one (Qwen-VL, llava, moondream…) and detect again.</p>';
      } else {
        for (const { server, ids } of visionCards) {
          const card = document.createElement("div");
          card.className = "local-card on";
          const head = document.createElement("div");
          head.className = "local-head";
          head.textContent = "● " + server.url + (server.kind ? ` · ${server.kind}` : "");
          card.appendChild(head);
          const models = document.createElement("div");
          models.className = "local-models";
          for (const id of ids) {
            const b = document.createElement("button");
            b.type = "button";
            b.className = "ghost small local-pick";
            const selected = els.setVisionSaved.dataset.url === server.url
              && els.setVisionSaved.dataset.model === id;
            b.textContent = (selected ? "✓ " : "") + id;
            b.title = `describe shots with ${id} on ${server.url}`;
            b.addEventListener("click", () => pickVisionModel(server.url, id, server.kind));
            models.appendChild(b);
          }
          card.appendChild(models);
          els.setVisionList.appendChild(card);
        }
      }
      const reset = document.createElement("button");
      reset.type = "button";
      reset.className = "ghost small";
      reset.textContent = "no vision model";
      reset.addEventListener("click", clearVisionModel);
      els.setVisionList.appendChild(reset);
    }
    const foot = document.createElement("p");
    foot.className = "hint";
    foot.textContent = `${reachable.length} server(s) · ${data.seconds || 0}s scanned`;
    const reset = document.createElement("button");
    reset.type = "button";
    reset.className = "ghost small";
    reset.textContent = "use the default";
    reset.addEventListener("click", clearBuilderModel);
    foot.appendChild(reset);
    els.setLocalList.appendChild(foot);
  } catch (err) {
    els.setLocalList.innerHTML = '<p class="hint">detect failed. Start a model server and try again.</p>';
  }
}

function openSettings() {
  els.codexPanel.classList.remove("open");
  els.historyPanel.classList.remove("open");
  els.settingsPanel.classList.add("open");
  loadSettingsModels();
  loadWorkflows();
  showBuilderChoice();
  showVisionChoice();
  detectLocalModels();
  loadSavings();
  loadFarmStatus();
  scheduleFarmPoll(true);
  checkForUpdate(false);
}

// ------------------------------------------------------------------ updates
let updateInfo = null;

async function checkForUpdate(force = false) {
  if (!els.setUpdateMsg) return;
  els.setUpdateMsg.textContent = "Checking GitHub for updates...";
  els.setUpdateMsg.className = "hint";
  if (els.setUpdateBtn) els.setUpdateBtn.hidden = true;
  if (els.setUpdateLink) els.setUpdateLink.hidden = true;
  try {
    const res = await fetch("/api/update/check" + (force ? "?refresh=1" : ""), { cache: "no-store" });
    if (!res.ok) throw new Error("HTTP " + res.status);
    const info = await res.json();
    updateInfo = info;
    const cur = String(info.current || "").replace(/^v/, "");
    if (info.error) {
      els.setUpdateMsg.textContent = "Could not check for updates (" + info.error + "). You have v" + cur + ".";
      return;
    }
    if (info.update_available) {
      const latest = String(info.latest || "").replace(/^v/, "");
      els.setUpdateMsg.textContent = "New release available: v" + latest + " — you have v" + cur + ".";
      els.setUpdateMsg.className = "hint text-mint-400";
      if (els.setUpdateBtn) {
        els.setUpdateBtn.hidden = false;
        els.setUpdateBtn.disabled = false;
        els.setUpdateBtn.textContent = info.portable ? "Update & restart" : "Download release";
      }
      if (els.setUpdateLink && info.url) els.setUpdateLink.hidden = false;
    } else {
      els.setUpdateMsg.textContent = "You are on the latest version (v" + cur + ").";
      els.setUpdateMsg.className = "hint";
    }
  } catch (err) {
    els.setUpdateMsg.textContent = "Could not check for updates.";
  }
}

function waitForServerRestart() {
  const started = Date.now();
  const tick = async () => {
    if (Date.now() - started > 45000) {
      els.setUpdateMsg.textContent = "Update installed. Reload the page if the server did not come back.";
      return;
    }
    try {
      const res = await fetch("/api/state", { cache: "no-store" });
      if (res.ok) { location.reload(); return; }
    } catch (_) { /* still restarting */ }
    setTimeout(tick, 1000);
  };
  setTimeout(tick, 1500);
}

async function applyUpdate() {
  if (!els.setUpdateBtn || els.setUpdateBtn.disabled) return;
  if (updateInfo && !updateInfo.portable && updateInfo.url) {
    window.open(updateInfo.url, "_blank", "noopener");
    return;
  }
  els.setUpdateBtn.disabled = true;
  els.setUpdateMsg.textContent = "Downloading and installing the update...";
  els.setUpdateMsg.className = "hint text-mint-400";
  try {
    const res = await fetch("/api/update/apply", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: "{}",
    });
    const data = await res.json();
    if (data.ok && data.restarting) {
      const ver = String(data.installed || "").replace(/^v/, "");
      els.setUpdateMsg.textContent = "Updated to v" + ver + ". Restarting the server...";
      if (els.setUpdateBtn) els.setUpdateBtn.hidden = true;
      if (els.setUpdateLink) els.setUpdateLink.hidden = true;
      waitForServerRestart();
      return;
    }
    if (!data.portable && data.url) window.open(data.url, "_blank", "noopener");
    els.setUpdateMsg.textContent = data.error || "Update failed.";
    els.setUpdateMsg.className = "hint text-amber-400";
    els.setUpdateBtn.disabled = false;
  } catch (err) {
    els.setUpdateMsg.textContent = "Update failed. Try again or download from GitHub.";
    els.setUpdateMsg.className = "hint text-amber-400";
    els.setUpdateBtn.disabled = false;
  }
}

function closeSettings() {
  els.settingsPanel.classList.remove("open");
  scheduleFarmPoll(false);
}

// ------------------------------------------------------------------ setup wizard
const setup = {
  step: 0,
  health: null,
  profiles: [],
  models: null,
  modelsError: "",
  selectedProfile: "",
  newProfile: false,
  newName: "orca-director",
  newModel: "",
  builderMsg: "",
  testResult: null,
  busy: false,
};

const SETUP_STEPS = ["Codex", "Director", "Worker", "Workspace", "Test"];

function setupMsg(text, cls) {
  if (!els.setupMsg) return;
  els.setupMsg.textContent = text || "";
  els.setupMsg.className = "setup-msg" + (cls ? " " + cls : "");
}

function setupProgressRender() {
  if (!els.setupProgress) return;
  els.setupProgress.innerHTML = SETUP_STEPS.map((name, i) =>
    `<span class="setup-step ${i === setup.step ? "on" : i < setup.step ? "done" : ""}">${i + 1} · ${escapeHtml(name)}</span>`
  ).join("");
}

async function setupLoadHealth() {
  const res = await fetch("/api/setup/health", { cache: "no-store" });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || "health check failed");
  setup.health = data;
  setup.profiles = data.profiles || [];
  if (!setup.selectedProfile || !setup.profiles.some((p) => p.name === setup.selectedProfile)) {
    const known = setup.profiles.some((p) => p.name === data.profile);
    setup.selectedProfile = known ? data.profile : ((setup.profiles[0] && setup.profiles[0].name) || "");
  }
  return data;
}

async function setupLoadModels() {
  if (setup.models) return;
  try {
    const res = await fetch("/api/native/models", { cache: "no-store" });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "could not list models");
    setup.models = (data.data || []).map((m) => ({ id: m.id, name: m.displayName || m.id, provider: m.provider || "" }));
  } catch (err) {
    setup.models = [];
    setup.modelsError = String(err.message || err);
  }
}

function setupCodexBody() {
  const c = setup.health.codex || {};
  const lines = [];
  if (!c.found) {
    lines.push("<p>Codex CLI was not found on PATH. Install it, then press Recheck:</p>");
    lines.push("<p><code>npm install -g @openai/codex</code></p>");
  } else {
    lines.push(`<p>Found <code>${escapeHtml(c.path)}</code><br>${escapeHtml(c.version || "")}</p>`);
    if (c.logged_in) {
      lines.push(`<div class="setup-status ok">● ${escapeHtml(c.detail || "Logged in")}</div>`);
    } else {
      lines.push(`<div class="setup-status bad">○ Not logged in${c.detail ? " — " + escapeHtml(c.detail) : ""}</div>`);
      lines.push("<p>Sign in from a terminal, then press Recheck here:</p>");
      lines.push("<p><code>codex login</code></p>");
      lines.push('<p class="hint">The harness never handles your password or tokens.</p>');
    }
  }
  lines.push('<div class="setup-row"><button type="button" id="setupRecheck" class="ghost small">Recheck</button></div>');
  return lines.join("");
}

function setupDirectorBody() {
  const profiles = setup.profiles || [];
  const bits = [];
  bits.push("<p>Pick the Codex profile the Orchestrator uses, or create a minimal one from a model your account can use.</p>");
  for (const p of profiles) {
    const on = !setup.newProfile && setup.selectedProfile === p.name;
    bits.push(`<button type="button" class="setup-card ${on ? "on" : ""}" data-profile="${escapeHtml(p.name)}">
      <b>${escapeHtml(p.name)}</b>
      <span>${escapeHtml(p.model || "no model set")}${p.provider ? " · " + escapeHtml(p.provider) : ""} · ${escapeHtml(p.file || "")}</span>
    </button>`);
  }
  bits.push(`<button type="button" class="setup-card ${setup.newProfile ? "on" : ""}" id="setupNewProfileCard">
    <b>+ Create a new profile</b>
    <span>Writes &lt;name&gt;.config.toml in your Codex home with the model you choose.</span>
  </button>`);
  if (setup.newProfile) {
    const opts = (setup.models || []).map((m) =>
      `<option value="${escapeHtml(m.id)}" ${m.id === setup.newModel ? "selected" : ""}>${escapeHtml(m.name)}${m.provider ? " — " + escapeHtml(m.provider) : ""}</option>`).join("");
    bits.push(`<div class="setup-row">
      <input type="text" id="setupNewName" value="${escapeHtml(setup.newName)}" placeholder="profile name, e.g. orca-director" spellcheck="false">
    </div>
    <div class="setup-row">
      <select id="setupNewModelSelect">${opts || '<option value="">(no models listed — type one below)</option>'}</select>
      <input type="text" id="setupNewModel" value="${escapeHtml(setup.newModel)}" placeholder="model id, e.g. gpt-5-codex" spellcheck="false">
    </div>`);
    if (setup.modelsError) bits.push(`<p class="hint">model list failed: ${escapeHtml(setup.modelsError)} — type the id instead.</p>`);
  }
  return bits.join("");
}

function setupWorkerBody() {
  const b = setup.health && setup.health.builder;
  const bits = [];
  bits.push("<p>Pick the local model that does the coding. It must speak the OpenAI Responses API (vLLM, Ollama 0.13.3+).</p>");
  if (b) bits.push(`<div class="setup-status ok">● Worker uses <b>${escapeHtml(b.model)}</b> on ${escapeHtml(b.url)}</div>`);
  else if (setup.health && setup.health.builder_ready) bits.push('<div class="setup-status ok">● Using the default Worker (qwen4 on 127.0.0.1:8097)</div>');
  else bits.push('<div class="setup-status bad">○ No local Worker model selected yet</div>');
  bits.push(`<div class="setup-row">
    <input type="text" id="setupLocalUrl" placeholder="or type a server url, e.g. http://127.0.0.1:11434/v1" spellcheck="false">
    <button type="button" id="setupScan" class="primary small">Scan this PC</button>
    <label class="hint"><input type="checkbox" id="setupNetwork"> scan network</label>
  </div>`);
  bits.push('<div class="local-list" id="setupLocalList"><p class="hint">click Scan this PC to find model servers</p></div>');
  if (setup.builderMsg) bits.push(`<p class="hint">${escapeHtml(setup.builderMsg)}</p>`);
  return bits.join("");
}

function setupWorkspaceBody() {
  const ws = (setup.health && setup.health.workspace) || "";
  return `<p>Choose the folder the Orchestrator will work in. Each job runs inside it.</p>
    <div class="setup-row">
      <input type="text" id="setupWorkspace" value="${escapeHtml(ws)}" spellcheck="false" autocomplete="off">
    </div>
    <p class="hint">Use a small test project for your first run.</p>`;
}

function setupTestBody() {
  const t = setup.testResult;
  const bits = ["<p>Check both sides before finishing.</p>"];
  bits.push('<div class="setup-row"><button type="button" id="setupRunTest" class="primary small">Run checks</button></div>');
  if (t) {
    for (const [label, item] of [["Director", t.director], ["Worker", t.worker]]) {
      const ok = item && item.ok;
      bits.push(`<div class="setup-status ${ok ? "ok" : "bad"}">${ok ? "●" : "○"} ${label}: ${escapeHtml((item && item.detail) || "no result")}</div>`);
    }
  }
  bits.push('<p class="hint">Finish saves the setup. You can rerun this wizard from Settings any time.</p>');
  return bits.join("");
}

function setupRender() {
  if (!setup.health) return;
  setupProgressRender();
  const body = [setupCodexBody, setupDirectorBody, setupWorkerBody, setupWorkspaceBody, setupTestBody][setup.step];
  els.setupBody.innerHTML = body ? body() : "";
  els.setupBack.disabled = setup.step === 0 || setup.busy;
  els.setupNext.disabled = setup.busy;
  els.setupNext.textContent = setup.step === 4 ? "Finish" : "Next";
  if (setup.step === 0) {
    const c = setup.health.codex || {};
    if (!(c.found && c.logged_in)) els.setupNext.disabled = true;
  }
  if (setup.step === 1) {
    if (!setup.newProfile && !setup.selectedProfile) els.setupNext.disabled = true;
    if (setup.newProfile && (!setup.newName.trim() || !(setup.newModel || "").trim())) els.setupNext.disabled = true;
  }
  if (setup.step === 2) {
    if (!setup.health.builder && !setup.health.builder_ready) els.setupNext.disabled = true;
  }
  wireSetupBody();
}

function wireSetupBody() {
  const body = els.setupBody;
  if (!body) return;
  body.querySelectorAll(".setup-card[data-profile]").forEach((b) => {
    b.addEventListener("click", () => {
      setup.newProfile = false;
      setup.selectedProfile = b.dataset.profile;
      setupMsg("");
      setupRender();
    });
  });
  const recheck = $("setupRecheck");
  if (recheck) recheck.addEventListener("click", async () => {
    setupMsg("checking Codex…");
    try { await setupLoadHealth(); setupMsg(""); } catch (err) { setupMsg(String(err.message || err), "bad"); }
    setupRender();
  });
  const newCard = $("setupNewProfileCard");
  if (newCard) newCard.addEventListener("click", async () => {
    setup.newProfile = true;
    setupMsg("loading models…");
    await setupLoadModels();
    if (!setup.newModel && setup.models && setup.models.length) setup.newModel = setup.models[0].id;
    setupMsg("");
    setupRender();
  });
  const nameInput = $("setupNewName");
  if (nameInput) nameInput.addEventListener("input", () => { setup.newName = nameInput.value; els.setupNext.disabled = !(setup.newName.trim() && (setup.newModel || "").trim()); });
  const modelInput = $("setupNewModel");
  if (modelInput) modelInput.addEventListener("input", () => { setup.newModel = modelInput.value; els.setupNext.disabled = !(setup.newName.trim() && setup.newModel.trim()); });
  const modelSelect = $("setupNewModelSelect");
  if (modelSelect) modelSelect.addEventListener("change", () => {
    if (modelSelect.value) { setup.newModel = modelSelect.value; if (modelInput) modelInput.value = modelSelect.value; els.setupNext.disabled = !setup.newName.trim(); }
  });
  const scan = $("setupScan");
  if (scan) scan.addEventListener("click", () => setupScanLocal());
  const test = $("setupRunTest");
  if (test) test.addEventListener("click", () => setupRunTest());
}

async function setupScanLocal() {
  const list = $("setupLocalList");
  if (!list) return;
  const custom = ($("setupLocalUrl") || {}).value || "";
  const network = !!($("setupNetwork") && $("setupNetwork").checked);
  list.innerHTML = `<p class="hint">${network ? "scanning the PC, tailnet and LAN…" : "scanning the PC…"}</p>`;
  const params = new URLSearchParams();
  if (custom.trim()) params.set("url", custom.trim());
  if (network) params.set("network", "1");
  try {
    const res = await fetch("/api/local-models" + (params.toString() ? "?" + params.toString() : ""), { cache: "no-store" });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "scan failed");
    const found = (data.servers || []).filter((s) => s.ok || s.source === "saved");
    list.innerHTML = "";
    if (!found.length) {
      list.innerHTML = '<p class="hint">no model servers answered. Start one (Ollama, LM Studio, vLLM, llama.cpp…), type its url above and scan again.</p>';
      return;
    }
    for (const server of found) {
      const roles = server.roles || {};
      const chatIds = (server.models || []).filter((id) => !roles[id] || roles[id] === "chat");
      const card = document.createElement("div");
      card.className = "local-card" + (server.ok ? " on" : "");
      const head = document.createElement("div");
      head.className = "local-head";
      head.textContent = (server.ok ? "● " : "○ ") + server.url + (server.kind ? ` · ${server.kind}` : "");
      card.appendChild(head);
      if (!server.ok) {
        const err = document.createElement("div"); err.className = "local-models";
        err.textContent = server.error || "not reachable"; card.appendChild(err);
      } else if (!chatIds.length) {
        const none = document.createElement("div"); none.className = "local-models";
        none.textContent = "server answered, but listed no chat models"; card.appendChild(none);
      } else {
        const models = document.createElement("div"); models.className = "local-models";
        for (const id of chatIds) {
          const b = document.createElement("button");
          b.type = "button"; b.className = "ghost small local-pick";
          const sel = setup.health.builder && setup.health.builder.url === server.url && setup.health.builder.model === id;
          b.textContent = (sel ? "✓ " : "") + id;
          b.addEventListener("click", () => setupPickBuilder(server.url, id, server.kind, server.max_model_len));
          models.appendChild(b);
        }
        card.appendChild(models);
      }
      list.appendChild(card);
    }
  } catch (err) {
    list.innerHTML = `<p class="hint">scan failed: ${escapeHtml(String(err.message || err))}</p>`;
  }
}

async function setupPickBuilder(url, model, kind, maxModelLen) {
  setupMsg("saving Worker model…");
  try {
    const res = await fetch("/api/builder-model", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url, model, kind: kind || "", max_model_len: maxModelLen || null }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "could not save the Worker model");
    await setupLoadHealth();
    setup.builderMsg = `saved ${data.builder.model} on ${data.builder.url}`;
    setupMsg("");
    setupRender();
    setupScanLocal();
  } catch (err) {
    setupMsg(String(err.message || err), "bad");
  }
}

async function setupRunTest() {
  setup.testResult = null;
  setupRender();
  setupMsg("running checks…");
  try {
    const res = await fetch("/api/setup/test", { cache: "no-store" });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "checks failed");
    setup.testResult = data;
    const ok = data.director && data.director.ok && data.worker && data.worker.ok;
    setupMsg(ok ? "both sides answered" : "some checks failed", ok ? "ok" : "bad");
    setupRender();
  } catch (err) {
    setupMsg(String(err.message || err), "bad");
  }
}

async function setupNextStep() {
  if (setup.busy) return;
  setupMsg("");
  try {
    if (setup.step === 0) {
      await setupLoadHealth();
      if (!(setup.health.codex.found && setup.health.codex.logged_in)) { setupRender(); return; }
      setupMsg("loading models…");
      await setupLoadModels();
      setupMsg("");
      setup.step = 1;
      setupRender();
      return;
    }
    if (setup.step === 1) {
      setup.busy = true;
      els.setupNext.disabled = true;
      setupMsg("saving profile…");
      let payload;
      if (setup.newProfile) {
        const name = setup.newName.trim();
        const model = (setup.newModel || "").trim();
        payload = { create_profile: { name, model }, profile: name, model };
      } else {
        const p = (setup.profiles || []).find((x) => x.name === setup.selectedProfile) || {};
        payload = { profile: setup.selectedProfile, model: p.model || "" };
        if (!payload.model) throw new Error("that profile has no model set — create a new profile or edit its file");
      }
      const res = await fetch("/api/setup", {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "could not save the profile");
      setup.health = data.health;
      setup.profiles = data.health.profiles || [];
      setup.selectedProfile = data.health.profile || setup.selectedProfile;
      setupMsg("");
      setup.step = 2;
      setupRender();
      return;
    }
    if (setup.step === 2) {
      setup.step = 3;
      setupRender();
      return;
    }
    if (setup.step === 3) {
      const path = (($("setupWorkspace") || {}).value || "").trim();
      if (!path) throw new Error("enter a folder path");
      setupMsg("saving workspace…");
      const res = await fetch("/api/setup", {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ workspace: path }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "could not use that folder");
      els.workspace.value = data.health.workspace;
      setup.health = data.health;
      setupMsg("");
      setup.step = 4;
      setupRender();
      return;
    }
    if (setup.step === 4) {
      setup.busy = true;
      els.setupNext.disabled = true;
      setupMsg("saving setup…");
      const res = await fetch("/api/setup", {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ done: true }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "could not finish setup");
      closeSetupWizard();
      fetchState();
      return;
    }
  } catch (err) {
    setupMsg(String(err.message || err), "bad");
  } finally {
    setup.busy = false;
    if (els.setupOverlay && !els.setupOverlay.hidden) {
      setupRender();
      if (els.setupMsg && els.setupMsg.classList.contains("bad")) {
        els.setupMsg.className = "setup-msg bad";
      }
    }
  }
}

function setupBackStep() {
  if (setup.step > 0) {
    setup.step -= 1;
    setupMsg("");
    setupRender();
  }
}

async function openSetupWizard(step = 0) {
  if (!els.setupOverlay) return;
  setup.step = step;
  setup.testResult = null;
  setup.builderMsg = "";
  setup.models = null;
  setup.modelsError = "";
  els.setupOverlay.hidden = false;
  setupProgressRender();
  els.setupBody.innerHTML = '<p class="hint">checking Codex…</p>';
  try {
    await setupLoadHealth();
    setupMsg("");
    setupRender();
  } catch (err) {
    els.setupBody.innerHTML = `<div class="setup-status bad">Could not check setup: ${escapeHtml(String(err.message || err))}</div>`;
    setupMsg(String(err.message || err), "bad");
  }
}

function closeSetupWizard() {
  if (els.setupOverlay) els.setupOverlay.hidden = true;
}

if (els.setupNext) els.setupNext.addEventListener("click", setupNextStep);
if (els.setupBack) els.setupBack.addEventListener("click", setupBackStep);
if (els.setupSkip) els.setupSkip.addEventListener("click", closeSetupWizard);
if (els.setupClose) els.setupClose.addEventListener("click", closeSetupWizard);
if (els.setUpdateBtn) els.setUpdateBtn.addEventListener("click", applyUpdate);
if (els.setUpdateLink) els.setUpdateLink.addEventListener("click", () => {
  const url = (updateInfo && updateInfo.url) || "https://github.com/leonfresh/orca-harness/releases/latest";
  window.open(url, "_blank", "noopener");
});
if (els.openSetup) els.openSetup.addEventListener("click", () => { closeSettings(); openSetupWizard(0); });

// ------------------------------------------------------------------ wire
// Top-bar panels. These three buttons lost their handlers (a concurrent rewrite of this
// file left them inert, Leon 2026-12-14 02:55: "clicking on history, codex, preview does
// nothing now"), so they are wired here, next to the settings one they mirror.
els.codexToggle.addEventListener("click", () => {
  const open = els.codexPanel.classList.contains("open");
  els.historyPanel.classList.remove("open");
  els.historyToggle.setAttribute("aria-expanded", "false");
  closeSettings();
  if (open) { closeCodex(); els.codexToggle.setAttribute("aria-expanded", "false"); }
  else { openCodex(ui.cxTab); els.codexToggle.setAttribute("aria-expanded", "true"); }
});
els.historyToggle.addEventListener("click", () => {
  const open = els.historyPanel.classList.contains("open");
  els.codexPanel.classList.remove("open");
  els.codexToggle.setAttribute("aria-expanded", "false");
  closeSettings();
  if (open) { closeHistoryPanel(); els.historyToggle.setAttribute("aria-expanded", "false"); }
  else {
    els.historyPanel.classList.add("open");
    els.historyToggle.setAttribute("aria-expanded", "true");
    loadHistory();
  }
});
els.previewToggle.addEventListener("click", () => {
  if (els.drawer.classList.contains("open")) closeDrawer();
  else openDrawer();
});

// The composer and builder buttons. These listeners had gone missing from this file
// along with the top-bar ones (Leon 2026-12-14: "maybe other stuff too") - restored.
els.previewClose.addEventListener("click", () => closeDrawer(true));
els.previewReload.addEventListener("click", () => refreshPreview());
els.previewExternal.addEventListener("click", () => {
  if (!ui.preview) return;
  const p = ui.preview;
  window.open(p.url.startsWith("/") ? p.url : "about:blank", "_blank", "noopener");
});
els.followupClear.addEventListener("click", clearFollowUp);
els.historyClose.addEventListener("click", closeHistoryPanel);
els.historyLive.addEventListener("click", backToLive);
els.codexClose.addEventListener("click", closeCodex);
els.cxRefreshStatus.addEventListener("click", loadCxStatus);
els.cxRefreshSessions.addEventListener("click", loadCxSessions);
els.cxRefreshSkills.addEventListener("click", loadCxSkills);
els.cxRefreshTools.addEventListener("click", loadCxTools);
els.cxRefreshModels.addEventListener("click", loadCxModels);
els.cxSkillSave.addEventListener("click", saveCxSkill);
els.cxCompact.addEventListener("click", async () => {
  try {
    const res = await fetch("/api/native/compact", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: "{}",
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "compact failed");
    addLine("raw", "compaction started");
  } catch (err) { addLine("error", String(err)); }
});
els.cxReloadMcp.addEventListener("click", async () => {
  try {
    const res = await fetch("/api/native/mcp/reload", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: "{}",
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "reload failed");
    addLine("raw", "MCP servers reloaded");
    loadCxTools();
  } catch (err) { addLine("error", String(err)); }
});
els.attachBtn.addEventListener("click", () => els.fileInput.click());
els.fileInput.addEventListener("change", () => {
  const files = [...(els.fileInput.files || [])];
  els.fileInput.value = "";
  if (files.length) uploadFiles(files);
});
els.reportClose.addEventListener("click", () => showReport(""));
els.followBtn.addEventListener("click", () => {
  ui.follow = true;
  els.workerLog.scrollTop = els.workerLog.scrollHeight;
});
els.clearWorker.addEventListener("click", () => resetWorker(""));
els.stopBuilder.addEventListener("click", stopJob);
els.watchBuilder.addEventListener("click", async () => {
  try {
    const res = await fetch("/api/builder/watch", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ job: ui.pinnedJob || (ui.job && ui.job.id) || "" }),
    });
    const data = await res.json();
    if (!res.ok || data.ok === false) addLine("error", data.error || "could not open a terminal");
  } catch (err) { addLine("error", "terminal: " + err); }
});
if (els.previewPicker) {
  els.previewPicker.addEventListener("change", () => {
    const value = els.previewPicker.value;
    if (!value) { setPreview(null); return; }
    const isImage = /\.(png|jpe?g|webp|gif|svg)$/i.test(value);
    ui.previewSelectedAt = Date.now();
    setPreview({ rel: value, url: "/ws/" + value, kind: isImage ? "image" : "page" },
               { force: true });
  });
}
// Pasting a screenshot and dropping files: both lost their listeners along with the
// rest of the wiring block (Leon 2026-12-14: "pasting an image doesnt work right now").
els.brief.addEventListener("paste", (e) => {
  const items = [...(((e.clipboardData || {}).items) || [])];
  const files = items.filter((i) => i.kind === "file")
                     .map((i) => i.getAsFile()).filter(Boolean);
  if (!files.length) return;          // a plain text paste stays a text paste
  e.preventDefault();
  uploadFiles(files);
});
els.composer.addEventListener("dragover", (e) => {
  e.preventDefault();
  if (e.dataTransfer) e.dataTransfer.dropEffect = "copy";
  els.composer.classList.add("dragging");
});
els.composer.addEventListener("dragleave", () => els.composer.classList.remove("dragging"));
els.composer.addEventListener("drop", (e) => {
  e.preventDefault();
  els.composer.classList.remove("dragging");
  const files = [...(((e.dataTransfer || {}).files) || [])];
  if (files.length) uploadFiles(files);
});

// ------------------------------------------------------------ GPU farm setting
// Settings > GPU farm: loads ComfyUI on both GPUs of the 3090 box (RTX 5080 on
// :8188, RTX 3090 on :8190) and keeps both SSH tunnels open. The toggle lives in
// state.json; while it is on the server also loads the farm when it starts.
let farmPollTimer = null;

function setFarmMsg(text) {
  if (els.setFarmMsg) els.setFarmMsg.textContent = text || "";
}

function scheduleFarmPoll(on) {
  if (farmPollTimer) { clearInterval(farmPollTimer); farmPollTimer = null; }
  if (on) farmPollTimer = setInterval(loadFarmStatus, 3000);
}

function renderFarm(data) {
  if (els.setFarm) els.setFarm.checked = !!(data && data.enabled);
  const starting = !!(data && data.starting);
  if (els.setFarmStart) {
    els.setFarmStart.disabled = starting;
    els.setFarmStart.textContent = starting ? "starting..." : "start now";
  }
  if (starting) {
    setFarmMsg("Starting ComfyUI on the RTX 5080 (:8188) and RTX 3090 (:8190)...");
    scheduleFarmPoll(true);
    return;
  }
  const gpus = (data && data.gpus) || [];
  const rows = gpus.map((g) => {
    const on = g.up && g.match;
    const why = g.error ? " (" + String(g.error).slice(0, 60) + ")" : "";
    return "RTX " + g.label + " (:" + g.port + "): " + (on ? "ready" : (g.up ? "wrong GPU" : "down" + why));
  });
  let msg = rows.join("  \u00b7  ");
  if (data && data.error) msg = (msg ? msg + "  \u2014  " : "") + data.error;
  setFarmMsg(msg || "Click start now to check both GPUs.");
}

async function loadFarmStatus() {
  if (!els.setFarm) return;
  try {
    const res = await fetch("/api/farm/status", { cache: "no-store" });
    if (!res.ok) return;
    const data = await res.json();
    renderFarm(data);
    if (!data.starting && !els.settingsPanel.classList.contains("open")) scheduleFarmPoll(false);
  } catch (err) { /* leave the text as it is */ }
}

async function saveFarmSetting() {
  const enabled = !!(els.setFarm && els.setFarm.checked);
  setFarmMsg(enabled ? "Starting..." : "");
  try {
    const res = await fetch("/api/farm/setting", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ enabled }),
    });
    const data = await res.json();
    if (!res.ok || data.error) { setFarmMsg(data.error || ("HTTP " + res.status)); return; }
    renderFarm(data);
    if (enabled) scheduleFarmPoll(true);
  } catch (err) {
    setFarmMsg(String(err));
  }
}

async function startFarmNow() {
  if (!els.setFarmStart || els.setFarmStart.disabled) return;
  els.setFarmStart.disabled = true;
  els.setFarmStart.textContent = "starting...";
  setFarmMsg("Starting ComfyUI on the RTX 5080 (:8188) and RTX 3090 (:8190)...");
  scheduleFarmPoll(true);
  try {
    const res = await fetch("/api/farm/start", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: "{}",
    });
    const data = await res.json();
    if (!res.ok || data.error) setFarmMsg(data.error || ("HTTP " + res.status));
    else {
      const note = (data.detail || []).join(" \u00b7 ");
      if (note) addLine("raw", "GPU farm \u2192 " + note);
    }
  } catch (err) {
    setFarmMsg(String(err));
  }
  await loadFarmStatus();
}

els.stopBtn.addEventListener("click", stopJob);
els.settingsToggle.addEventListener("click", () => {
  const open = els.settingsPanel.classList.contains("open");
  els.codexPanel.classList.remove("open");
  els.historyPanel.classList.remove("open");
  els.codexToggle.setAttribute("aria-expanded", "false");
  els.historyToggle.setAttribute("aria-expanded", "false");
  if (open) { closeSettings(); els.settingsToggle.setAttribute("aria-expanded", "false"); }
  else { openSettings(); els.settingsToggle.setAttribute("aria-expanded", "true"); }
});
els.settingsClose.addEventListener("click", closeSettings);
els.setSkins.addEventListener("click", (e) => {
  const btn = e.target.closest(".skin-opt");
  if (btn) applySkin(btn.dataset.skin);
});
if (els.setFlow) els.setFlow.addEventListener("change", () => applyFlow(!!els.setFlow.checked));
if (els.setBuilderTerminal) els.setBuilderTerminal.addEventListener("change",
  () => applyBuilderTerminal(!!els.setBuilderTerminal.checked));
els.setModel.addEventListener("change", () => { els.setModelCustom.value = els.setModel.value; });
els.setModelApply.addEventListener("click", applyDirectorModel);
if (els.setWorkflow) els.setWorkflow.addEventListener("change", showWorkflowDesc);
if (els.setWorkflowApply) els.setWorkflowApply.addEventListener("click", applyWorkflow);
els.setModelCustom.addEventListener("keydown", (e) => {
  if (e.key === "Enter") { e.preventDefault(); applyDirectorModel(); }
});
els.setLocalProbe.addEventListener("click", detectLocalModels);
if (els.setLocalNetwork) els.setLocalNetwork.addEventListener("change", detectLocalModels);
els.setLocalUrl.addEventListener("keydown", (e) => {
  if (e.key === "Enter") { e.preventDefault(); detectLocalModels(); }
});
applySkin(localStorage.getItem("orch.skin") || "midnight", false);
applyFlow(localStorage.getItem("orch.flow") !== "0", false);
applyBuilderTerminal(builderTerminalOn(), false);
els.composer.addEventListener("submit", (e) => { e.preventDefault(); submitComposer(); });
els.brief.addEventListener("keydown", (e) => {
  const menuOpen = !els.slashMenu.hidden && els.slashMenu.children.length > 0;
  if (menuOpen) {
    const count = els.slashMenu.children.length;
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      ui.slashIndex = (ui.slashIndex + (e.key === "ArrowDown" ? 1 : count - 1)) % count;
      renderSlashMenu();
      return;
    }
    if (e.key === "Tab" || (e.key === "Enter" && !e.shiftKey)) {
      e.preventDefault();
      acceptSlash(ui.slashIndex);
      return;
    }
    if (e.key === "Escape") { e.preventDefault(); closeSlashMenu(); return; }
  }
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    submitComposer();
  } else if (e.key === "Escape" && (ui.running || ui.steerThread)) {
    const text = els.brief.value.trim();
    if (text) { e.preventDefault(); sendNow(text); }
  }
});
els.brief.addEventListener("input", () => { ui.slashIndex = 0; renderSlashMenu(); });
els.brief.addEventListener("blur", () => setTimeout(closeSlashMenu, 120));
els.brief.addEventListener("focus", () => renderSlashMenu());
els.setWs.addEventListener("click", setWorkspace);
els.workspace.addEventListener("keydown", (e) => { if (e.key === "Enter") setWorkspace(); });

// Global Esc to stop a running job (respects modals and focused inputs with text)
document.addEventListener("keydown", (e) => {
  if (e.key !== "Escape") return;
  const help = document.querySelector(".settings-panel.open .savings-help:not(.dismissed):is(:hover, :focus-within)");
  if (help) {
    help.classList.add("dismissed");
    return;
  }
  // Close any open settings panel first
  // Close the setup wizard first
  if (els.setupOverlay && !els.setupOverlay.hidden) {
    closeSetupWizard();
    return;
  }
  const openSettings = document.querySelector(".settings-panel.open");
  if (openSettings) {
    closeSettings();
    els.settingsToggle.setAttribute("aria-expanded", "false");
    return;
  }
  // Don't interfere if other panels are open (drawer, history, codex)
  const openPanel = document.querySelector(".drawer.open, .history-panel.open, .codex-panel.open");
  if (openPanel) return;
  // Don't steal Esc from an input that has content (composer handles that)
  if (document.activeElement && (document.activeElement.tagName === "INPUT" || document.activeElement.tagName === "TEXTAREA")) {
    if (document.activeElement.value && document.activeElement.value.trim()) return;
  }
  if (ui.running) {
    e.preventDefault();
    stopJob();
  }
});

// ------------------------------------------------- right-click menu (WebView2)
// pywebview disables WebView2's native context menu and text selection; the
// desktop wrapper turns selection on and this gives right-click Copy/Paste back.
let CTX_MENU = null;
let CTX_TARGET = null;

function hideCtxMenu() {
  if (CTX_MENU) { CTX_MENU.remove(); CTX_MENU = null; }
  CTX_TARGET = null;
}

function ctxEditable(node) {
  if (!node || !node.closest) return null;
  const el = node.closest("input, textarea, [contenteditable='true']");
  if (!el) return null;
  if (el.tagName === "INPUT" && /^(button|submit|reset|checkbox|radio|file|range|color)$/i.test(el.type)) return null;
  return el;
}

function ctxCopySelection() {
  const sel = window.getSelection();
  const text = sel ? sel.toString() : "";
  if (!text) return;
  try {
    if (document.execCommand("copy")) return;
  } catch (err) { /* fall through to clipboard API */ }
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(text).catch(() => {});
  }
}

function ctxPaste(target) {
  if (!target) return;
  target.focus();
  const insert = (text) => {
    if (!text) return;
    if (target.isContentEditable) {
      document.execCommand("insertText", false, text);
      return;
    }
    const start = target.selectionStart;
    const end = target.selectionEnd;
    if (typeof start === "number" && typeof end === "number") {
      target.setRangeText(text, start, end, "end");
      target.dispatchEvent(new Event("input", { bubbles: true }));
    } else {
      document.execCommand("insertText", false, text);
    }
  };
  if (navigator.clipboard && navigator.clipboard.readText) {
    navigator.clipboard.readText().then(insert).catch(() => {
      try { document.execCommand("paste"); } catch (err) { /* denied */ }
    });
  } else {
    try { document.execCommand("paste"); } catch (err) { /* denied */ }
  }
}

function ctxSelectAll(target) {
  if (target && target.tagName && /^(INPUT|TEXTAREA)$/.test(target.tagName)) {
    target.focus();
    target.select();
    return;
  }
  if (target && target.isContentEditable) {
    target.focus();
    document.execCommand("selectAll");
    return;
  }
  const block = target && target.closest &&
    target.closest(".msg, .md, .cmd, pre, .briefcard, .briefmsg, .toolcard");
  if (block) {
    const range = document.createRange();
    range.selectNodeContents(block);
    const sel = window.getSelection();
    sel.removeAllRanges();
    sel.addRange(range);
    return;
  }
  document.execCommand("selectAll");
}

function showCtxMenu(x, y, editable) {
  hideCtxMenu();
  const sel = window.getSelection();
  const hasSelection = Boolean(sel && sel.toString().length);
  const items = [];
  if (editable) {
    items.push(["Cut", () => { editable.focus(); document.execCommand("cut"); }]);
    items.push(["Copy", ctxCopySelection]);
    items.push(["Paste", () => ctxPaste(editable)]);
    items.push(["Select all", () => ctxSelectAll(editable)]);
  } else {
    items.push(["Copy", ctxCopySelection, !hasSelection]);
    items.push(["Select all", () => ctxSelectAll(CTX_TARGET)]);
  }
  const menu = document.createElement("div");
  menu.className = "ctx-menu";
  menu.setAttribute("role", "menu");
  for (const [label, action, disabled] of items) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "ctx-item";
    btn.setAttribute("role", "menuitem");
    btn.textContent = label;
    if (disabled) btn.disabled = true;
    btn.addEventListener("mousedown", (e) => e.preventDefault());
    btn.addEventListener("click", (e) => {
      e.preventDefault();
      e.stopPropagation();
      action();
      hideCtxMenu();
    });
    menu.appendChild(btn);
  }
  menu.style.left = "0px";
  menu.style.top = "0px";
  menu.style.visibility = "hidden";
  document.body.appendChild(menu);
  const rect = menu.getBoundingClientRect();
  const left = Math.min(Math.max(4, x), window.innerWidth - rect.width - 4);
  const top = Math.min(Math.max(4, y), window.innerHeight - rect.height - 4);
  menu.style.left = left + "px";
  menu.style.top = top + "px";
  menu.style.visibility = "";
  CTX_MENU = menu;
}

document.addEventListener("contextmenu", (e) => {
  if (e.target.closest && e.target.closest(".ctx-menu")) return;
  e.preventDefault();
  CTX_TARGET = e.target;
  showCtxMenu(e.clientX, e.clientY, ctxEditable(e.target));
});
document.addEventListener("mousedown", (e) => {
  const inside = e.target && e.target.closest && e.target.closest(".ctx-menu");
  if (CTX_MENU && !inside) hideCtxMenu();
}, true);
document.addEventListener("keydown", (e) => { if (e.key === "Escape" && CTX_MENU) hideCtxMenu(); }, true);
window.addEventListener("scroll", hideCtxMenu, true);
window.addEventListener("resize", hideCtxMenu);

fetch("/api/setup/health", { cache: "no-store" })
  .then((r) => r.json())
  .then((h) => { if (h && h.needs_setup) openSetupWizard(0); })
  .catch(() => {});

fetchState().then(async (st) => {
  connect();
  if (!st?.workspace || st.running) return;
  if (st.job && st.job.thread_id) {
    try {
      if (await openThreadHistory(st.job.thread_id, st.workspace, st.job.id)) return;
    } catch (err) {
      console.warn("could not restore the session", err);
    }
  }
  try {
    const res = await fetch("/api/jobs", { cache: "no-store" });
    if (!res.ok) return;
    const { jobs } = await res.json();
    const latest = (jobs || []).find((job) => job.workspace === st.workspace);
    if (latest) await openHistoryJob(latest.id, st.workspace);
  } catch (err) {
    console.warn("could not restore saved history", err);
  }
});


// -------------------------------------------------------------------- panes
// Two columns on a desktop screen; one pane at a time under 900px, where the
// pane-tabs buttons switch them. The Builder pane had no switch at all, so it stayed
// hidden on desktop (2026-12-14, found while adding its job tabs).
function showPane(which) {
  const builder = which === "worker";
  els.paneBuilder.hidden = !builder;
  els.paneDirector.hidden = builder;
  els.paneTabBuilder.setAttribute("aria-selected", String(builder));
  els.paneTabDirector.setAttribute("aria-selected", String(!builder));
  els.paneTabBuilder.tabIndex = builder ? 0 : -1;
  els.paneTabDirector.tabIndex = builder ? -1 : 0;
}

function applyPaneLayout() {
  if (!window.matchMedia("(max-width: 900px)").matches) {
    els.paneBuilder.hidden = false;
    els.paneDirector.hidden = false;
    return;
  }
  showPane(els.paneBuilder.hidden ? "orch" : "worker");
}

if (els.setFarm) els.setFarm.addEventListener("change", saveFarmSetting);
if (els.setFarmStart) els.setFarmStart.addEventListener("click", startFarmNow);
loadFarmStatus();

if (els.paneTabDirector) {
  els.paneTabDirector.addEventListener("click", () => showPane("orch"));
  els.paneTabBuilder.addEventListener("click", () => showPane("worker"));
  window.addEventListener("resize", () => {
    if (!window.matchMedia("(max-width: 900px)").matches) applyPaneLayout();
  });
  applyPaneLayout();
}
