"use strict";
const $ = (id) => document.getElementById(id),
  esc = (s) =>
    String(s ?? "").replace(
      /[&<>"']/g,
      (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c],
    );
const paths = {
  info: "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0 M12 11v6m0-10v.4",
  grid: "M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z",
  mail: "M3 5h18v14H3z M3 6l9 7 9-7",
  list: "M3 4h18v16H3z M3 9h18M3 14h18M9 4v16",
  down: "M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5",
  up: "M12 16V3M7 8l5-5 5 5M4 15v5h16v-5",
  date: "M3 5h18v16H3zM3 10h18M8 3v4m8-4v4",
  settings: "M3 7h4m4 0h10M3 17h10m4 0h4M7 5h4v4H7zM13 15h4v4h-4z",
  next: "M9 6l6 6-6 6",
  right: "M4 12h16M14 6l6 6-6 6",
  close: "M6 6l12 12M6 18 18 6",
  check: "M4 13l5 5L20 6",
  alert: "M12 3 2 20h20zM12 9v4m0 3v.1",
  clock: "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M12 6v6l4 2",
  ai: "M10 3l2.4 6.6L19 12l-6.6 2.4L10 21l-2.4-6.6L1 12l6.6-2.4zM19 2v6m-3-3h6",
  copy: "M8 8h13v13H8zM4 16H3V3h13v1",
  reply: "M9 5l-7 7 7 7v-4c6 0 10 1 13 5-1-8-4-11-13-11z",
  compare: "M3 4h7v16H3zM14 4h7v16h-7z",
  shield: "M12 2l9 4v6q-1 6-9 10-8-4-9-10V6zM8 12l3 3 5-6",
  file: "M5 2h10l5 5v15H5zM14 2v6h6M8 12h9M8 16h7",
  people: "M5 8a4 4 0 1 1 8 0 4 4 0 1 1-8 0M2 20c0-7 14-7 14 0M16 5q6 3 0 6M18 15q4 1 4 5",
};
const icon = (k, size = 17) =>
  '<svg aria-hidden="true" width="' +
  size +
  '" height="' +
  size +
  '" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round" fill="none"><path d="' +
  paths[k] +
  '"/></svg>';
const btn = (a, t, k = "", c = "", v = "", disable = false) =>
  '<button type="button" data-action="' +
  a +
  '" data-value="' +
  esc(v) +
  '" class="btn ' +
  c +
  '" ' +
  (disable ? "disabled" : "") +
  ">" +
  (k ? icon(k) : "") +
  esc(t) +
  "</button>";
const link = (a, t, v = "", k = "") =>
  '<button class="link" data-action="' +
  a +
  '" data-value="' +
  esc(v) +
  '">' +
  esc(t) +
  (k && k !== "right" ? icon(k, 15) : "") +
  "</button>";
const labels = {
  friendly: "Friendly",
  firm: "Firm",
  escalate: "Escalate",
  held: "On hold",
  wait: "Waiting",
  invalid: "Invalid",
  no_due_date: "No date",
  not_due: "Not due",
  received: "Received",
  cancelled: "Cancelled",
  approved: "Approved",
  skipped: "Skipped",
};
const chip = (s, t) => '<span class="chip ' + esc(s) + '"><i></i>' + esc(t || labels[s] || s) + "</span>";
const day = (v) =>
  v
    ? new Intl.DateTimeFormat("en-GB", {
        day: "numeric",
        month: "short",
        year: "numeric",
        timeZone: "UTC",
      }).format(new Date(v + "T00:00:00Z"))
    : "No date";
const plural = (n, t) => n + " " + t + (n === 1 ? "" : "s");
const tabs = [
  ["Overview", "grid"],
  ["Draft inbox", "mail"],
  ["Item register", "list"],
];
const stages = ["friendly", "firm", "escalate", "wait", "invalid"];
let S,
  tab = 0,
  chosen = "",
  queueFilter = "all",
  query = "",
  itemFilter = "all",
  itemQuery = "",
  facet = null,
  busy = false,
  timer,
  receipt = null,
  editing = new Map(),
  draftSenders = new Map();
const late = () => S.items.filter((i) => i.is_overdue);
const group = (k) => S.groups.find((g) => g.key === k),
  item = (id) => S.items.find((i) => String(i.id) === String(id));
const items = (g) => g.items.map(item),
  status = (g) => (g.skipped ? "skipped" : g.held ? "held" : g.approval ? "approved" : g.stage);
const groupRows = (arr, field) => {
  const m = new Map();
  for (const i of arr) {
    const n = String(i[field] || "Unassigned");
    if (!m.has(n)) m.set(n, []);
    m.get(n).push(i);
  }
  return [...m].sort((a, b) => b[1].length - a[1].length || a[0].localeCompare(b[0]));
};
const options = (list, v) =>
  list
    .map(
      ([x, t]) =>
        '<option value="' + esc(x) + '" ' + (v === x ? "selected" : "") + ">" + esc(t) + "</option>",
    )
    .join("");

function toast(msg, bad = false, reversible = false) {
  clearTimeout(timer);
  const t = $("toast");
  t.hidden = false;
  t.className = bad ? "error" : "";
  t.innerHTML =
    icon(bad ? "alert" : "done", 18) +
    "<span>" +
    esc(msg) +
    "</span>" +
    (S?.undo && reversible && !bad ? link("undo", "Undo") : "") +
    (bad && /stale|Refresh the page/.test(msg) ? link("sync", "Refresh") : "");
  timer = setTimeout(() => (t.hidden = true), bad ? 8800 : 4700);
}
function modal(title, body, wide = false) {
  const d = $("dialog");
  d.className = wide ? "wide" : "";
  d.setAttribute("aria-label", title);
  d.innerHTML =
    '<div class="split top"><h2>' +
    esc(title) +
    '</h2><button aria-label="Close" class="btn icon plain" data-action="close">' +
    icon("close", 22) +
    "</button></div>" +
    body +
    '<p role="alert" id="modalError" class="bad"></p>';
  if (!d.open) d.showModal();
  d.scrollTop = 0;
}
function fail(e) {
  if ($("dialog").open) $("modalError").textContent = e.message;
  else toast(e.message, true);
}
async function api(path, payload) {
  const file = payload instanceof ArrayBuffer;
  const response = await fetch(
    "/api/" + path,
    payload === undefined
      ? {}
      : {
          method: "POST",
          headers: file
            ? { "Content-Type": "application/octet-stream", "X-Register-Revision": String(S.revision) }
            : { "Content-Type": "application/json" },
          body: file ? payload : JSON.stringify({ ...payload, revision: S.revision }),
        },
  );
  const data = await response.json();
  if (!response.ok) throw Error(data.error || "Operation failed.");
  return data;
}
let undoMail = null;
function undoLabel() {
  const who = S.history.at(-1)?.person;
  return S.undo.label + (who ? " · " + who : "");
}
function commitDecision(s) {
  if (s.revision !== S.revision && s.undo)
    undoMail = {
      revision: s.revision,
      editing: new Map(editing),
      draftSenders: new Map(draftSenders),
      chosen,
    };
  adopt(s);
}
function adopt(s) {
  if (!s.undo) {
    undoMail = null;
    if ($("toast")?.querySelector("[data-action=undo]")) $("toast").hidden = true;
  }
  S = s;
  for (const [key, edit] of editing) {
    if (group(key)?.draft?.generated_at !== edit.source || group(key)?.approval) editing.delete(key);
  }
}
async function load(payload, filename) {
  if (
    S.loaded &&
    !confirm("Replace this session? This clears the manual review queue. Export first to keep workbook changes.")
  )
    return;
  const next = await api("load", payload);
  manualReplies.clear();
  backToReply = undefined;
  if (!$("dialog").open) $("dialog").replaceChildren();
  rememberSource(payload.sample ? "Supplied workbook.xlsx" : filename);
  editing.clear();
  draftSenders.clear();
  adopt(next);
  tab = 0;
  facet = receipt = null;
  query = chosen = itemQuery = "";
  itemFilter = queueFilter = "all";
  render();
  toast(
    payload.sample
      ? "Supplied workbook loaded."
      : (filename || "Excel workbook") + " loaded. " + S.items.length + " rows checked.",
  );
}
Object.assign(paths, {
  eye: "M2 12Q12 -3 22 12Q12 27 2 12 M15 12a3 3 0 1 1-6 0a3 3 0 1 1 6 0",
  bell: "M5 10a7 7 0 0 1 14 0v5l2 3H3l2-3zM10 21h4",
  mail: "M4 5h16a1 1 0 0 1 1 1v12a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1M3 6l9 7 9-7",
  inbox: "M3 12l3-8h12l3 8v7H3zM3 12h5l2 3h4l2-3h5",
  building: "M4 21V4l11-2v19M15 9h5v12M2 21h20M8 8h3M8 12h3M8 16h3",
  search: "M17 17l5 5M19 11a8 8 0 1 1-16 0 8 8 0 0 1 16 0",
  history: "M3 11a9 9 0 1 1 2 7M3 5v6h6M12 7v5l3 2",
  undo: "M9 5 3 11l6 6M3 11h11a6 6 0 0 1 6 6v2",
  sliders: "M3 6h5m4 0h9M3 12h12m4 0h2M3 18h1m4 0h13M8 4h4v4H8zM15 10h4v4h-4zM4 16h4v4H4z",
  flag: "M5 21V4m0 0c6-5 8 4 15 0v11c-7 4-9-5-15 0",
  slash: "M12 3a9 9 0 1 0 .01 0M8 12h8",
  split: "M5 5h14M5 12h14M5 19h14",
  rows: "M9 6h12M9 12h12M9 18h12M3 6h1M3 12h1M3 18h1",
  keyboard: "M2 5h20v14H2zM6 9h.2M10 9h.2M14 9h.2M18 9h.2M6 12h.2M10 12h.2M14 12h.2M18 12h.2M8 15h8",
  more: "M5 12a1 1 0 1 0 0 .1M12 12a1 1 0 1 0 0 .1M19 12a1 1 0 1 0 0 .1",
  grid: "M4 3h5q1 0 1 1v5q0 1-1 1H4q-1 0-1-1V4q0-1 1-1zM15 3h5q1 0 1 1v5q0 1-1 1h-5q-1 0-1-1V4q0-1 1-1zM4 14h5q1 0 1 1v5q0 1-1 1H4q-1 0-1-1v-5q0-1 1-1zM15 14h5q1 0 1 1v5q0 1-1 1h-5q-1 0-1-1v-5q0-1 1-1z",
  chart: "M3 4v16h18M7 15v-5m5 5V4m5 11V8",
  file: "M6 2h8l5 5v14H5V2zM14 2v6h5M9 12h6M9 16h4",
  sort: "M4 6h16M4 12h11M4 18h6",
  focus: "M9 3H3v6M15 3h6v6m0 6v6h-6M3 15v6h6M8 12l3 3 6-6",
  done: "M12 2a10 10 0 1 0 10 10M8 11l4 4L21 5",
  target: "M12 3a9 9 0 1 1-.1 0M12 7a5 5 0 1 1-.1 0M12 11v2",
  clip: "M8 4H5v17h14V4h-3M8 2h8v5H8zM9 12h6m-6 4h4",
  tick: "M12 4a8 8 0 1 0 .1 0M9 12l2 2 4-4",
  horizontal: "M4 12h16",
  reload: "M21 10a9 9 0 0 0-16-4L3 8M3 3v5h5M3 14a9 9 0 0 0 16 4l2-2m0 5v-5h-5",
  lock: "M5 10h14v11H5zM8 10V7a4 4 0 1 1 8 0v3M12 14v3",
  pencil: "M4 16L17 3l4 4L8 20l-5 1zM14 6l4 4",
});
let sortPeople = "priority",
  registerSort = "default",
  srcName = "",
  checkTimer,
  seq = 0,
  commandIndex = 0,
  runningBatch = false,
  stopBatch = false,
  currentValidation = null;
const canReview = (g) => g && !g.held && !g.approval && !g.skipped;
const readyGroups = () => S.groups.filter(canReview);
const priority = (g) => (g ? { escalate: 4, firm: 3, friendly: 2 }[g.stage] || 1 : 0);
const oldest = (rows) => Math.max(0, ...rows.map((i) => i.days_overdue || 0));
const score = (g) =>
  (g.skipped || g.approval ? 0 : g.held ? 100 : 1000) + priority(g) * 100 + oldest(items(g));
const rank = (list) => [...list].sort((a, b) => score(b) - score(a) || a.person.localeCompare(b.person));
const projectsAll = () => groupRows(S.items, "project").sort((a, b) => a[0].localeCompare(b[0]));
const building = (n) =>
  '<img class="miniature" width="38" height="38" alt="" src="/mini' +
  (Math.max(
    0,
    projectsAll().findIndex((x) => x[0] === n),
  ) %
    5) +
  '.svg">';
const flagRows = () => S.items.filter((i) => i.issues.length);
const brand = () =>
  '<button data-action="home" class="brand"><img src="/identity.svg" alt="">Chaseboard</button>';
const iconBtn = (a, label, k, v = "", off = false) =>
  '<button class="iconbutton" title="' +
  esc(label) +
  '" aria-label="' +
  esc(label) +
  '" data-action="' +
  a +
  '" data-value="' +
  esc(v) +
  '" ' +
  (off ? "disabled" : "") +
  ">" +
  icon(k, 18) +
  "</button>";
const nextDate = (i) => {
  if (!i.last_reminder) return "";
  const d = new Date(i.last_reminder + "T00:00:00Z");
  if (!Number.isFinite(d.getTime())) return "";
  d.setUTCDate(d.getUTCDate() + S.settings.days_between_reminders);
  return day(d.toISOString().slice(0, 10));
};
const shortDate = (v) => day(v).replace(/ \d{4}$/, "");
const words = (v, n) => (String(v).length > n ? String(v).slice(0, n - 1) + "…" : String(v));
function avatar(n) {
  const name = String(n ?? "");
  let h = 0;
  for (const c of name) h = (h * 33 + c.charCodeAt(0)) % 13;
  return (
    '<span aria-hidden="true" class="avatar hue' +
    (h % 7) +
    '">' +
    esc(
      name
        .split(/\s+/)
        .slice(0, 2)
        .map((x) => x[0])
        .join(""),
    ) +
    "</span>"
  );
}
function shell() {
  const top = [
    ["Overview", "grid"],
    ["Draft inbox", "inbox", readyGroups().length],
    ["Item register", "list", S.items.length],
  ];
  const sideButton = (a, k, l, v, c, active) =>
    '<button class="navline ' +
    (active ? "active" : "") +
    '" data-action="' +
    a +
    '" data-value="' +
    esc(v) +
    '">' +
    icon(k, 18) +
    "<span>" +
    l +
    "</span>" +
    (c != null ? "<b>" + c + "</b>" : "") +
    "</button>";
  const f = tab === 2 ? itemFilter : "";
  return `<div id="shade" data-action="drawer"></div>
 <aside id="rail"><div class="railhead">${brand()}${iconBtn("drawer", "Close navigation", "close")}</div>
 <nav role="tablist" aria-label="Workspace" id="nav">${top.map(([l, k, c], i) => '<button class="navline" role="tab" aria-selected="' + (tab === i && !((f === "issues" || f === "upcoming" || facet) && tab === 2)) + '" data-action="tab" data-value="' + i + '">' + icon(k, 18) + "<span>" + l + "</span>" + (c != null ? "<b>" + c + "</b>" : "") + "</button>").join("")}</nav>
 ${sideButton("filter", "flag", "Flagged rows", "issues", S.counts.issues, f === "issues")}${sideButton("filter", "date", "Due soon", "upcoming", S.items.filter(upcoming).length, f === "upcoming")}
 ${sideButton("impact", "network", "Dependencies", "", null, false)}<hr><div class="overline">Projects</div><div class="projectNav">
 ${projectsAll()
   .map(
     ([n, rows]) =>
       '<button data-action="side-project" data-value="' +
       esc(n) +
       '" class="navline ' +
       (tab === 2 && facet?.key === "project" && facet.value === n ? "active" : "") +
       '">' +
       building(n) +
       "<span>" +
       esc(n) +
       "</span><b>" +
       rows.filter((i) => i.is_overdue).length +
       "</b></button>",
   )
   .join("")}</div>
 <div class="railBottom"><button class="navline" data-action="manualQueue">${icon("inbox",18)}<span>Manual review</span><b data-manual-count>${manualReplies.size}</b></button>${sideButton("activity", "history", "Activity", "", null, false)}${sideButton("settings", "settings", "Reminder settings", "", null, false)}
 <div class="local"><span class="dot"></span><div><strong>Local workspace</strong><small>Drafts only · No sending</small></div></div></div></aside>
 <div class="topbar"><div class="topInner">${iconBtn("drawer", "Open navigation", "split")}<button class="searchField" data-action="searchAll">${icon("search", 17)}<span>Search people, items, projects</span><kbd>⌘ K</kbd></button><div class="right actions">${S.undo ? iconBtn("undo", undoLabel(), "undo") : ""}<span class="filename" title="${esc(srcName || S.source)}">${icon("file", 16)}${esc(words(srcName || S.source, 28))}</span>${btn("open", "Import", "up", "plain")}${btn("export", "Export register", "down", "secondary")}</div></div></div>
 <nav class="mobileNav" aria-label="Mobile navigation">${top.map(([l, k], i) => '<button data-action="tab" data-value="' + i + '" class="' + (tab === i ? "active" : "") + '">' + icon(k, 19) + l + "</button>").join("")}<button data-action="drawer">${icon("more", 19)}More</button></nav>`;
}
function render() {
  document.body.classList.toggle("loaded", S.loaded);
  document.body.classList.remove("menuOpen");
  document.body.dataset.screen = tab;
  $("shell").innerHTML = S.loaded
    ? shell()
    : '<div class="introNav">' + brand() + "<span>" + icon("shield", 16) + " Local workspace</span></div>";
  $("screen").innerHTML = !S.loaded ? welcome() : tab === 0 ? overview() : tab === 1 ? inbox() : register();
  if (tab === 1 && S.loaded) {
    fillQueue();
    alignQueue();
  }
  if (tab === 2 && S.loaded) fillRows();
}
function welcome() {
  return `<div class="splash"><section class="startPanel">
 <div class="overline">Construction management</div>
 <h1>Project follow-ups,<br>in one place.</h1>
 <p>See what’s overdue across projects, draft one reminder per person and track what comes back.</p>
 <div class="drop" id="dropzone"><div class="fileBadge">${icon("up", 23)}</div><h2>Drop an Excel register here</h2><span>Register, Contacts and Settings · .xlsx up to 8 MB</span>${btn("open", "Choose workbook", "", "primary")}</div>
 <button id="sample" class="btn sample" data-action="sample">${icon("list", 18)}Load supplied workbook</button>
 <div class="privateInfo">${icon("lock", 15)}Fictional data only. No emails are sent.</div></section>
 <div class="scene"><img src="/buildings.svg" alt="Isometric drawing of an apartment development under construction"><div class="sceneFooter"><span>Project register</span><span>Review workspace</span></div></div></div>`;
}
function titleBar(title, sub, actions) {
  return (
    '<div class="title"><div><h1>' +
    esc(title) +
    "</h1><p>" +
    sub +
    '</p></div><div class="actions">' +
    actions +
    "</div></div>"
  );
}
// A dependency is a project and the exact workbook "Blocking" value.
// No inferred links, schedule impact or completion status.
Object.assign(paths, {
  network: "M4 5h6v5H4zM14 14h6v5h-6zM4 14h6v5H4zM7 10v4M7 12h10v2",
  compass: "M12 2l9 19-9-4-9 4zM12 7v10",
  arrowNE: "M5 19 19 5M6 5h13v13",
  shift: "M5 5h14v14H5zM9 19V5M9 10h10",
});
function sameParty(a, b) {
  return (
    String(a || "")
      .trim()
      .toLowerCase() ===
    String(b || "")
      .trim()
      .toLowerCase()
  );
}
const openFor = (person) => S.items.filter((i) => sameParty(person, i.person) && sameParty(i.status, "open"));
const groupOf = (row) => S.groups.find((g) => g.items.includes(row.id));
const depId = (row) => JSON.stringify([row.project, row.blocking]);
const depGroup = (row) => S.items.filter((i) => depId(i) === depId(row) && sameParty(i.status, "open"));
function dependencies() {
  const all = new Map();
  for (const i of S.items) {
    if (!i.blocking || !sameParty(i.status, "open")) continue;
    const k = depId(i);
    if (!all.has(k))
      all.set(k, { project: i.project, title: i.blocking, id: k, rows: [], late: [], people: new Set() });
    const d = all.get(k);
    d.rows.push(i);
    if (i.is_overdue) d.late.push(i);
    d.people.add(i.person);
  }
  return [...all.values()].sort(
    (a, b) =>
      b.late.length - a.late.length ||
      b.people.size - a.people.size ||
      oldest(b.late) - oldest(a.late) ||
      a.title.localeCompare(b.title),
  );
}
function focusCard() {
  const d = dependencies()[0];
  if (!d?.late.length) return "";
  const n = new Set(d.late.map((i) => i.person)).size;
  return `<button class="focusCard" data-action="impact" data-value="${esc(d.id)}">
  <span class="focusArt" aria-hidden="true"></span>
  <span class="focusBody"><span class="focusLabel"><span class="focusWide">Most overdue inputs</span><span class="focusCompact">${plural(d.late.length, "overdue item")}</span> <i></i> ${esc(d.project)}</span><b>${esc(d.title)}</b></span>
  <span class="focusMeta"><span class="stackedAvatars">${[...new Set(d.late.map((i) => i.person))].slice(0, 3).map(avatar).join("")}</span>
  <span><strong>${plural(d.late.length, "overdue item")}</strong><small>${n} ${n === 1 ? "person" : "people"} involved</small></span></span>
  <span class="focusCTA">View dependencies ${icon("right", 16)}</span>
 </button>`;
}
function dependencyPanel(id) {
  const ds = dependencies();
  if (!ds.length) {
    modal("Dependencies", "<p>No open items have a recorded dependency.</p>");
    return;
  }
  const d = ds.find((x) => x.id === id) || ds[0];
  const groups = groupRows(d.rows, "person");
  const due = d.rows.filter((x) => x.priority === "High").length;
  const ready = new Set(d.rows.map(groupOf).filter(canReview)).size;
  const graph = groups
    .map(([name, rows]) => {
      const g = rows.map(groupOf).find(Boolean);
      const extra = g ? g.items.length - rows.filter((i) => g.items.includes(i.id)).length : 0;
      const label = g
        ? g.held
          ? "Review hold"
          : g.approval
            ? "Approved email"
            : g.skipped
              ? "Review skip"
              : g.draft
                ? "Open draft"
                : "Review reminder"
        : "View rows";
      return `<div class="branch">
     <div class="branchParty"><div class="flex">${avatar(name)}<div><b>${esc(name)}</b><small>${esc(rows[0].organisation || rows[0].party_type)}</small></div></div></div>
     <div class="branchInputs">${rows.map((i) => `<button class="branchRow" data-action="item" data-value="${i.row}"><span><b>${esc(i.item)}</b><small>${esc(i.id)} · Due ${shortDate(i.due)}${i.is_overdue ? " · " + i.days_overdue + "d overdue" : ""}</small></span>${chip(i.stage)}</button>`).join("")}</div>
     <div class="branchAction">${g ? btn("jump", label, "mail", "compact", g.key) : btn("dependencyRows", label, "list", "compact", d.id)}
     <small>${g ? (extra ? "Also covers " + plural(extra, "other item") : plural(g.items.length, "item") + " in one group") : "No reminder due"}</small></div>
   </div>`;
    })
    .join("");
  modal(
    "Project dependencies",
    `<div class="depLayout">
 <aside><h3>Open work <span class="countTag">${ds.length}</span></h3>
 <div class="depList">${ds.map((x) => `<button data-action="impact" data-value="${esc(x.id)}" aria-pressed="${x === d}"><span><small>${esc(x.project)}</small><b>${esc(x.title)}</b></span><span class="countTag">${x.rows.length}</span></button>`).join("")}</div></aside>
 <div class="depMain"><div class="depLead"><span class="overline">${esc(d.project)}</span><h2>${esc(d.title)}</h2>
 <p>${plural(d.rows.length, "open item")} · ${d.late.length} overdue · ${due} high priority</p></div>
 <div class="split depHead"><h3>${groups.length} ${groups.length === 1 ? "person" : "people"} involved</h3><small>${ready} ready for review</small></div>
 <div class="branches">${graph}</div>
 <div class="depFoot"><span>${icon("file", 15)} Register · Blocking column</span>${link("dependencyRows", "View all source rows", d.id, "right")}</div></div></div>`,
    true,
  );
  $("dialog").classList.add("impactDialog");
  const list = $("dialog").querySelector(".depList"),
    pick = list?.querySelector("[aria-pressed=true]");
  if (list && pick) {
    list.scrollTop = Math.max(0, pick.offsetTop - 16);
    list.scrollLeft = Math.max(0, pick.offsetLeft - 16);
  }
}
function coverage(g) {
  const others = openFor(g.person).filter((i) => !g.items.includes(i.id));
  const diff = new Set(items(g).map((i) => i.stage)).size > 1;
  if (!others.length && !diff) return "";
  return `<div class="coverage">${diff ? `<div class="coverageRule">${icon("network", 16)} <span><b>${plural(g.items.length, "item")} · One ${g.stage === "escalate" ? "escalation" : "reminder"}</b> The highest eligible stage sets the tone.</span></div>` : ""}
 ${others
   .map((i) => {
     const reason =
       i.stage === "wait"
         ? "Wait until " + nextDate(i)
         : i.stage === "not_due"
           ? "Due " + day(i.due)
           : i.stage === "no_due_date"
             ? "No due date"
             : i.issues.join(" · ") || labels[i.stage];
     return `<button class="excluded" data-action="item" data-value="${i.row}">${icon("info", 15)}<span><b>Excluded · ${esc(i.id)}</b> ${esc(reason)}</span>${icon("next", 14)}</button>`;
   })
   .join("")}</div>`;
}
function coverageSummary(g, rows) {
  if (!g || g.items.length === rows.length) return "";
  const other = rows.filter((r) => !g.items.includes(r.id));
  return (
    g.items.length +
    " included · " +
    other.length +
    (other.some((r) => r.stage === "invalid") ? " invalid" : " waiting")
  );
}
function correctionCard(i) {
  const allowed = i.correctable || [];
  if (!allowed.length) return "";
  const count = S.items.filter((x) => sameParty(x.person, i.person)).length;
  return `<section class="repair"><h3>Correct the source</h3><p>Use confirmed fictional details only. Leave unknown values unchanged.</p>
 ${allowed.includes("email") ? `<label>Recipient email<input id="correctEmail" type="email" placeholder="name@company.example" autocomplete="off" maxlength="180"></label><small>Updates Contacts and ${plural(count, "register row")} for ${esc(i.person)}.</small>` : ""}
 <div class="pair">${["requested", "due"]
   .filter((k) => allowed.includes(k))
   .map(
     (k) =>
       `<label>${k === "due" ? "Due date" : "Requested on"}<input type="date" id="correct${k}" value="${esc(i[k] || "")}"></label>`,
   )
   .join("")}</div>
 <div class="fixActions">${btn("correct", "Save correction", "check", "primary", i.id)}<small>Any affected draft will need a new review.</small></div></section>`;
}
async function correctSource(id) {
  const i = item(id),
    p = { id };
  const email = $("correctEmail")?.value.trim();
  if (email) p.email = email;
  for (const k of ["requested", "due"]) {
    const t = $("correct" + k)?.value;
    if (t && t !== i[k]) p[k] = t;
  }
  if (Object.keys(p).length === 1) throw Error("Enter a correction first.");
  const result = await api("correct", p);
  commitDecision(result.state);
  $("dialog").close();
  receipt = null;
  if (tab === 2 && facet?.key === "issue" && !S.items.some((i) => i.issues.includes(facet.value)))
    facet = null;
  render();
  toast("Correction saved. " + plural(S.counts.issues, "flagged row") + " remaining.", false, true);
}
function receiptPanel(r) {
  const i = item(r.id),
    rows = i.blocking ? depGroup(i) : [],
    remaining = S.groups.find((g) => sameParty(i.person, g.person));
  const next = remaining && !remaining.held && !remaining.skipped;
  return `<div class="empty receipt"><div class="seal">${icon("check", 30)}</div><h2>${esc(i.id)} received</h2><p>${esc(i.item)} · ${day(S.today)}</p>
 <div class="balance"><small>Overdue items</small><b>${r.before} → ${S.counts.overdue}</b></div>
 <div class="afterReceipt"><p>${remaining ? esc(i.person) + " still has " + plural(remaining.items.length, "eligible item") + ". The previous draft no longer applies." : esc(i.person) + " has no more reminders due."}</p>
 ${i.blocking ? `<div>${building(i.project)}<span><b>${esc(i.blocking)}</b><small>${esc(i.project)} · ${rows.length ? plural(rows.length, "open input") + " remaining" : "No other open inputs in the register"}</small></span>${rows.length ? link("impact", "View", depId(i)) : ""}</div>` : ""}</div>
 <div class="actions">${next ? btn("jump", "Review remaining items", "mail", "primary", remaining.key) : btn("next", "Continue review", "", "primary")}${S.undo ? btn("undo", S.undo.label, "undo") : ""}</div></div>`;
}

function overview() {
  const a = late(),
    projects = groupRows(a, "project"),
    people = groupRows(a, "person"),
    c = S.counts,
    m = projects[0]?.[1].length || 1;
  const active = readyGroups().length;
  const metrics = [
    ["Register", c.total, "Items in workbook", "list", "all"],
    [
      "Overdue",
      c.overdue,
      people.length +
        " " +
        (people.length === 1 ? "person" : "people") +
        " · " +
        plural(projects.length, "project"),
      "clock",
      "late",
    ],
    [
      "Eligible items",
      c.actionable_items,
      (c.by_stage.wait || 0) + " waiting · " + a.filter((i) => i.stage === "invalid").length + " invalid",
      "target",
      "eligible",
    ],
    ["Draft groups", c.groups, active + " ready · " + c.held_groups + " held", "mail", "groups"],
    ["Flagged rows", c.issues, "Check source data", "flag", "issues"],
  ];
  const buckets = new Map();
  for (const i of flagRows()) {
    for (const reason of new Set(i.issues)) {
      const entries = buckets.get(reason) || [];
      entries.push(i);
      buckets.set(reason, entries);
    }
  }
  const datefull = new Intl.DateTimeFormat("en-US", {
    weekday: "long",
    month: "long",
    day: "numeric",
    year: "numeric",
    timeZone: "UTC",
  }).format(new Date(S.today + "T00:00:00Z"));
  return (
    titleBar(
      "Follow-up overview",
      datefull + "<i></i>" + plural(S.settings.days_between_reminders,"day") + " between reminders",
      btn("review", "Review drafts", "inbox", "primary"),
    ) +
    `<div class="metrics">${metrics.map(([t, v, h, i, a]) => '<button class="metric" data-action="filter" data-value="' + a + '"><span class="metricLabel"><i>' + icon(i, 16) + "</i>" + t + '</span><b class="metric-value">' + v + "</b><small>" + h + "</small></button>").join("")}</div>
 ${focusCard()}<div class="columns"><div class="leftStack"><section class="card projects"><div class="inset"><h2>Overdue by project</h2><span class="countTag">${plural(projects.length, "project")}</span></div>
 <div class="chart">${
   projects
     .map(([n, rows]) => {
       const segs = stages
         .map((s) => ({ s, v: rows.filter((i) => i.stage === s).length }))
         .filter((x) => x.v);
       return (
         '<button class="project" data-action="project" data-value="' +
         esc(n) +
         '" title="' +
         esc(segs.map((x) => x.v + " " + labels[x.s].toLowerCase()).join(", ")) +
         '">' +
         building(n) +
         "<span>" +
         esc(n) +
         '</span><span class="track"><span class="bargraph" style="width:' +
         (rows.length / m) * 100 +
         '%">' +
         segs
           .map(
             ({ s, v }) =>
               '<span class="' + s + '" style="flex:' + v + '" title="' + v + " " + labels[s] + '"></span>',
           )
           .join("") +
         "</span></span><b>" +
         rows.length +
         "</b></button>"
       );
     })
     .join("") || '<div class="empty">No overdue items.</div>'
 }</div>
 <div class="legend">${stages.map((s) => '<button class="' + s + '" data-action="filter" data-value="' + s + '"><i></i>' + labels[s] + " <b>" + a.filter((i) => i.stage === s).length + "</b></button>").join("")}</div></section>
 <section class="card exceptions"><div class="inset"><h2>Needs attention</h2>${link("filter", "All flags", "issues")}</div>
 ${[...buckets].map(([reason, entries]) => '<button class="attention" data-action="flag-focus" data-value="' + esc(reason) + '"><i>' + icon(reason.includes("escalation") ? "people" : reason.includes("email") ? "mail" : "date", 17) + "</i><span><b>" + esc(reason.replace("Missing or invalid escalation contact", "Check escalation contact").replace("Missing or invalid recipient email", "Check recipient email").replace("Requested date is after due date", "Check date order")) + "</b><small>" + esc([...new Set(entries.map((i) => i.person || i.id))].join(" · ")) + '</small></span><span class="right">' + plural(entries.length, "row") + "</span></button>").join("") || '<div class="empty">All source rows passed.</div>'}</section></div>
 <section class="card personCard"><div class="inset"><div><h2>Overdue by person <span class="countTag">${people.length}</span></h2></div><select aria-label="Sort people" id="peopleSort">${options(
   [
     ["priority", "Priority"],
     ["oldest", "Oldest first"],
     ["count", "Most items"],
     ["az", "Name A–Z"],
   ],
   sortPeople,
 )}</select></div>
 <div class="personHead personGrid"><span>Recipient</span><span>Items</span><span>Oldest</span><span>Reminder</span></div>
 <div class="people" id="people">${peopleList(people)}</div><footer><span>${plural(a.length, "item")} past due</span>${link("filter", "View overdue items", "late")}</footer></section></div>
 <div class="footline">${icon("shield", 15)}Synthetic workbook · Decisions stay in this session until export.${link("evidence", "Test reply AI")}</div>`
  );
}
function peopleList(people) {
  const gp = (n) => S.groups.find((g) => g.person === n);
  const order = {
    priority: (a, b) => scoreOrNone(gp(b[0])) - scoreOrNone(gp(a[0])),
    oldest: (a, b) => oldest(b[1]) - oldest(a[1]),
    count: (a, b) => b[1].length - a[1].length,
    az: (a, b) => a[0].localeCompare(b[0]),
  };
  function scoreOrNone(g) {
    return g ? score(g) : 0;
  }
  return (
    people
      .sort((a, b) => order[sortPeople](a, b) || a[0].localeCompare(b[0]))
      .map(([n, rows]) => {
        const g = gp(n),
          s = g ? status(g) : rows.find((i) => i.stage === "invalid") ? "invalid" : "wait";
        return `<div class="personGrid personRow"><button class="person" data-action="person" data-value="${esc(n)}">${avatar(n)}<span><b>${esc(n)}</b><small>${esc(coverageSummary(g, rows) || rows[0].organisation || rows[0].project)}</small></span></button><b>${rows.length}</b><span class="age">${oldest(rows)}d</span><button class="stageAction" title="${g ? "Review the reminder" : "See register rows"}" data-action="${g ? "jump" : "person"}" data-value="${esc(g?.key || n)}">${chip(s)}</button></div>`;
      })
      .join("") || '<div class="empty">No reminders needed.</div>'
  );
}

function upcoming(i) {
  return (
    i.stage === "not_due" &&
    typeof i.due_in_days === "number" &&
    i.due_in_days >= 0 &&
    i.due_in_days <= S.settings.heads_up_window
  );
}
function inbox() {
  const done = S.groups.filter((g) => g.approval).length,
    ready = readyGroups().length;
  const total = S.groups.length;
  return (
    titleBar(
      "Draft inbox",
      `<span>${S.counts.overdue} overdue</span><i></i>${ready} ready<i></i>${S.counts.held_groups} held<i></i>${done} approved`,
      btn("compare", "Compare drafts", "compare") + btn("bulk", "Draft ready emails", "ai", "primary"),
    ) +
    `<div class="workspace"><aside class="card listPane"><div class="filterbox"><div class="field">${icon("search")}<input id="find" type="search" placeholder="Find person or item" aria-label="Find a person or item" value="${esc(query)}"></div><div class="split"><select id="queueFilter" aria-label="Filter draft groups">${options([["all", "All recipients"], ["ready", "Ready for review"], ["held", "On hold"], ["approved", "Approved"], ["skipped", "Skipped"], ...[...new Set(S.groups.flatMap((g) => g.requesters))].sort().map((x) => ["from:" + x, "From " + x]), ...stages.slice(0, 3).map((s) => [s, labels[s]])], queueFilter)}</select><span class="small" id="listSize"></span></div></div><div id="draftList" class="queue"></div>
 <div class="shortcutHint"><kbd>J</kbd><kbd>K</kbd> Move <kbd>G</kbd> Draft ${iconBtn("shortcuts", "Keyboard shortcuts", "keyboard")}</div></aside><section class="card composer" id="composer"></section></div>`
  );
}
function alignQueue() {
  const list = $("draftList"),
    row = list?.querySelector(".selected");
  if (!row) return;
  const a = row.getBoundingClientRect(),
    b = list.getBoundingClientRect();
  if (a.top < b.top || a.bottom > b.bottom) list.scrollTop += a.top - b.top - 60;
}
function fillQueue() {
  const list = rank(
    S.groups.filter(
      (g) =>
        (queueFilter === "all" ||
          (queueFilter === "ready"
            ? canReview(g)
            : queueFilter.startsWith("from:")
              ? g.draft
                ? g.draft.sender === queueFilter.slice(5)
                : g.requesters.includes(queueFilter.slice(5))
              : queueFilter === status(g))) &&
        [g.person, ...items(g).flatMap((i) => [i.organisation, i.project, i.item, i.id])]
          .join(" ")
          .toLowerCase()
          .includes(query.trim().toLowerCase()),
    ),
  );
  if (!list.some((g) => g.key === chosen)) chosen = list[0]?.key || "";
  $("listSize").textContent = list.length + " of " + S.groups.length;
  $("draftList").innerHTML =
    list
      .map(
        (g) =>
          `<button aria-pressed="${!receipt && chosen === g.key}" data-action="choose" data-value="${esc(g.key)}" class="draft-row ${!receipt && chosen === g.key ? "selected" : ""}">${avatar(g.person)}<span><b>${esc(g.person)}</b><small>${plural(g.items.length, "item")}${g.draft && !g.approval ? " · drafted" : g.needs_sender_confirmation && !g.approval ? " · choose sender" : " · " + oldest(items(g)) + "d late"}</small></span>${chip(status(g))}</button>`,
      )
      .join("") || '<div class="empty">No matches. ' + link("resetQueue", "Clear filters") + "</div>";
  currentValidation = null;
  seq++;
  $("composer").innerHTML = compose(group(chosen));
  if ($("draftBody") && editing.has(chosen)) validateText();
}
function sourceRows(rows) {
  return `<div class="source"><div class="split"><h3>Source items <span class="countTag">${rows.length}</span></h3><small>${plural(new Set(rows.map((i) => i.project)).size, "project")}</small></div>
 ${rows.map((i) => `<div class="source-row"><div class="sourceInfo"><button class="rowlink" data-action="item" data-value="${i.row}"><small>${esc(i.id)}</small> ${esc(i.item)}</button><p>${esc(i.project)} · Due ${shortDate(i.due)} · ${plural(i.reminders, "reminder")} · ${esc(i.requester)}</p></div>${chip(i.stage)}${btn("receive", "Mark received", "check", "compact", i.id)}</div>`).join("")}</div>`;
}
// The browser offers choices. Only the server can accept the final assembled wording.
function managerEdits(review) {
  return review?.changed?.map((k) => k === "signoff" ? "sign-off" : k).join(", ") || "";
}
function reviewOrigin(d, review) {
  const edits = managerEdits(review);
  const opening = review?.opening_source === "Manager choice" ? "Manager opening"
    : d.draft_mode === "guided" ? "Guided opening" : "AI opening";
  return opening + (edits ? " · Edited " + edits : "") + " · Check meaning";
}
function wordingDialog(g) {
  const d = g.draft;
  const review = editing.has(g.key) ? currentValidation?.review : d.validation.review;
  const selected = review?.selected;
  const controls = [["opening", "Opening"], ["request", "Follow-up request"], ["signoff", "Sign-off"]];
  const fields = controls.map(([k,label]) => {
    const choices = d.wording[k];
    const index = Math.max(0, choices.indexOf(selected?.[k]));
    return `<label>${label}<select id="variant-${k}">${options(choices.map((s,i) => [String(i),s || "Opening already asks for an update"]),String(index))}</select></label>`;
  }).join("");
  modal("Edit wording", `<div class="stack variants">
    <p>Choose wording for ${esc(g.person)}. The sender, copied contact and item details stay tied to the register.</p>
    ${!selected ? '<div class="note warn">Your current edits are outside the allowed options or still being checked. Applying these choices replaces your unsaved text.</div>' : ""}
    ${fields}<div class="variantPreview" id="variantPreview"></div>
    <div class="split">${btn("close","Cancel","","plain")}${btn("applyWording",selected ? "Apply wording" : "Replace edits","check","primary")}</div></div>`);
  for (const [k] of controls) $("variant-"+k).onchange = () => updateWording(g);
  updateWording(g);
}
function updateWording(g) {
  const d = g.draft;
  const pick = k => d.wording[k][Number($("variant-"+k).value)];
  const paragraphs = d.body.split("\n\n");
  const facts = paragraphs.slice(2, 2 + g.items.length);
  const opening = [pick("opening"),d.copy_note].filter(Boolean).join(" ");
  const end = pick("signoff")+"\n"+d.sender;
  $("variantPreview").textContent = [opening, "⁝  "+plural(g.items.length, "register item")+" unchanged",
    pick("request"), end].filter(Boolean).join("\n\n");
  return [paragraphs[0],opening,...facts,pick("request"),end].filter(Boolean).join("\n\n");
}
function applyWording(g) {
  const body = updateWording(g);
  $("dialog").close();
  $("draftBody").value = body;
  $("draftBody").dispatchEvent(new Event("input", { bubbles: true }));
  focusEditor();
}
function focusEditor() {
  const box = $("draftBody");
  if (!box) return;
  box.focus({preventScroll:true});
  box.scrollIntoView({block:"center"});
}
document.addEventListener("focusin", (event) => {
  const control = event.target;
  // A pointer press must finish before the page moves its target.
  if (!control.matches(":focus-visible")) return;
  if (!control.closest("#composer") || innerWidth > 900) return;
  const b = control.getBoundingClientRect();
  if (b.top < 66 || b.bottom > innerHeight - 78) control.scrollIntoView({block:"center"});
});
function markReview(state, label, validation = null) {
  const g=group(chosen);
  if (!g?.draft || !$("checkLabel")) return;
  const approve=$("composer").querySelector('[data-action=approve]');
  if (approve) approve.disabled = state !== "ready";
  $("checkLabel").textContent=label;
  $("checks").disabled=state === "pending";
  $("checks").classList.toggle("bad",state === "blocked");
  $("originNote").textContent=state === "ready" ? reviewOrigin(g.draft,validation?.review || g.draft.validation.review)
    : state === "blocked" ? "Unapproved change" : "Review pending";
}

function compose(g) {
  if (receipt) return receiptPanel(receipt);
  if (!g) return '<div class="empty">Choose a recipient to review their items.</div>';
  const d = g.draft,
    rows = items(g),
    sender = g.approval
      ? d.sender
      : (draftSenders.get(g.key) ?? d?.sender ?? (g.needs_sender_confirmation ? "" : g.suggested_sender)),
    changed = !!d && sender !== d.sender,
    edited = editing.has(g.key);
  let content = "";
  if (g.held && !g.skipped) {
    content = `<div class="note warn"><b>Review hold</b>${esc(g.issues.join(" · "))}. Resolve before drafting.</div>`;
    if (g.issues.some((s) => s.toLowerCase().includes("escalation contact"))) {
      content += `<div class="resolution"><h3>Add an escalation contact</h3><div class="pair"><label>Name<input id="ccName" placeholder="Full name" aria-label="CC name"></label><label>Work email<input id="ccEmail" type="email" placeholder="contact@company.example" aria-label="CC email"></label></div><div class="flex">${btn("resolve", "Save contact", "check", "primary")}<small>Use a fictional .example address.</small></div></div>`;
    } else {
      const fixable = rows.find((i) => i.correctable?.includes("email"));
      content += fixable
        ? btn("fix", "Correct recipient", "pencil", "secondary", String(fixable.row))
        : '<p class="small">Correct the source workbook and reimport it to clear the hold.</p>';
    }
  } else if (g.skipped)
    content = '<div class="note">Skipped this session. Restore the group to start a new draft.</div>';
  else if (!d) {
    const most = rows.find((i) => i.stage === g.stage);
    const context =
      g.stage === "friendly"
        ? "No previous reminder. Include the original due date and ask for an update."
        : plural(most.reminders, "reminder") +
          " already recorded. Last reminder on " +
          shortDate(most.last_reminder) +
          ". " +
          (g.stage === "firm"
            ? "Request a delivery date."
            : "Copy the recorded contact and explain what is blocked.");
    content = `<div class="plan"><div class="planBadge">${icon("ai", 20)}</div><div><h3>${g.needs_sender_confirmation ? "Choose who signs this reminder" : g.stage === "escalate" ? "Escalation with a copy to " + esc(g.cc_name) : g.stage === "firm" ? "Request a delivery date" : "Friendly check-in"}</h3>
 <p>${g.needs_sender_confirmation ? "One email covers " + rows.length + " items across " + plural(new Set(rows.map((i) => i.project)).size, "project") + ". Use the highest stage and include every eligible item." : esc(context)}</p></div></div>`;
  } else {
    const body = editing.get(g.key)?.body ?? d.body;
    const lines = body.split("\n").reduce((n, t) => n + Math.max(1, Math.ceil(t.length / 85)), 0);
    content = `<div class="subject"><small>Subject</small><span>${esc(d.subject)}</span><button class="link fullPreview" aria-label="Preview email" title="Preview email" data-action="preview" ${changed ? "disabled" : ""}>${icon("eye", 17)}<span>Preview</span></button></div>
 <div class="wordingBar"><span>${icon("file",14)} Items and dates from Excel</span>
 ${g.approval ? "" : '<button type="button" class="link" data-action="wording" '+(changed ? "disabled" : "")+'>'+icon("pencil",14)+' Edit wording</button>'}</div>
 <textarea aria-describedby="originNote editWarnings" spellcheck="false" class="letter" aria-label="Draft email" id="draftBody" rows="${Math.min(15, Math.max(9, lines))}" ${g.approval ? "readonly" : ""}>${esc(body)}</textarea>
 <div class="proof"><button class="link ${d.retry_count ? "retry" : ""}" data-action="checks" id="checks" ${changed || edited ? "disabled" : ""}>${icon("shield", 16)}${d.retry_count ? "AI retry · " : ""}<span id="checkLabel">${changed ? "Regeneration needed" : edited ? "Checking edits…" : "Register matched"}</span></button>
 <div class="right actions"><button data-action="revertText" id="revert" class="link" ${edited ? "" : "hidden"}>Reset edits</button><small>${esc(d.model)}</small></div></div>
 <div id="originNote" class="originNote" aria-live="polite">${edited || changed ? "Review pending" : esc(reviewOrigin(d,d.validation.review))}</div>
 <div id="editWarnings" class="note warn" hidden aria-live="polite"></div>
 ${changed ? '<p class="note warn">The sender changed. Regenerate before approval.</p>' : ""}
 ${g.approval ? '<div class="note success">' + icon("done", 18) + " Approved locally · From " + esc(d.sender) + ". Nothing was sent.</div>" : ""}`;
  }
  const acts = g.skipped
    ? btn("restore", "Restore draft group", "reload")
    : g.approval
      ? btn("copy", "Copy approved text", "copy") +
        '<div class="right actions">' +
        (S.undo?.label === "Undo approval" && S.history.at(-1)?.person === g.person
          ? btn("undo", "Undo approval", "undo", "plain")
          : "") +
        btn("advance", "Next draft", "", "primary") +
        "</div>"
      : (d ? btn("generate", "Regenerate AI draft", "reload", "plain") : "") +
        btn("skip", "Skip", "", "plain") +
        '<div class="right actions">' +
        (d
          ? btn("approve", "Approve draft", "check", "primary", "", changed || edited)
          : btn("generate", "Generate AI draft", "ai", "primary", "", g.held)) +
        "</div>";
  return `<div class="recipient"><div class="flex">${avatar(g.person)}<div><h2>${esc(g.person)} ${chip(g.stage)}</h2><div class="small">${esc(rows[0].organisation || rows[0].party_type)}</div></div></div><div class="actions">${btn("reply", "Paste a reply", "reply", "compact")}</div></div>
 <div class="metadata"><div><small>To</small>${esc(g.email || "Missing address")}</div><label><small>From</small><select id="sender" aria-label="From" class="${sender ? "" : "prompt"}" ${g.approval || g.skipped || g.held ? "disabled" : ""}>${options([...(g.needs_sender_confirmation ? [["", "Choose requester…"]] : []), ...g.requesters.map((n) => [n, n])], sender)}</select></label>
 ${g.stage === "escalate" ? "<div><small>CC</small>" + esc(g.cc ? g.cc_name + " · " + g.cc : "Missing") + "</div>" : ""}</div>
 ${coverage(g)}${content}<div class="controls">${acts}</div>${sourceRows(rows)}`;
}
async function validateText() {
  const el = $("draftBody"),
    g = group(chosen),
    turn = ++seq;
  if (!el || !g || g.approval) return;
  const body = el.value,
    sender = $("sender").value;
  if (sender !== g.draft.sender) {
    $("checks").disabled = true;
    $("checkLabel").textContent = "Regeneration needed";
    return;
  }
  if (!editing.has(chosen)) {
    currentValidation = null;
    $("editWarnings").hidden = true;
    markReview("ready","Register matched");
    return;
  }
  try {
    $("checks").disabled = true;
    const { validation } = await api("check", { key: chosen, sender, body });
    if (turn !== seq || el !== $("draftBody") || el.value !== body) return;
    currentValidation = validation;
    markReview(validation.ok ? "ready" : "blocked", validation.ok
      ? "Structure checks passed · Edited"
      : "Approval blocked", validation);
    $("editWarnings").hidden = validation.ok;
    $("editWarnings").textContent = validation.errors.join(" ");
    $("checks").classList.toggle("bad", !validation.ok);
  } catch (e) {
    if (turn === seq && el === $("draftBody")) {
      $("editWarnings").hidden = false;
      $("editWarnings").textContent = e.message;
      markReview("pending","Recheck edits");
    }
  }
}
function advance() {
  const list = rank(readyGroups()),
    next = list.find((g) => g.key !== chosen);
  if (next) return jump(next.key);
  if (list.length) return jump(list[0].key);
  if (S.groups.some((g) => g.held && !g.skipped)) return jump("", "held");
  tab = 0;
  receipt = null;
  render();
  toast("Review complete. Export the register to keep your decisions.");
}
function moveQueue(delta) {
  const buttons = [...document.querySelectorAll(".draft-row")];
  if (!buttons.length) return;
  const idx = buttons.findIndex((e) => e.classList.contains("selected"));
  chosen = buttons[Math.max(0, Math.min(buttons.length - 1, idx + delta))].dataset.value;
  receipt = null;
  fillQueue();
  alignQueue();
}
function historyPanel() {
  const log = [...(S.history || [])].reverse();
  modal(
    "Activity",
    `<div class="stack"><div class="split"><p>Current session · Latest first</p>${S.undo ? btn("undo", undoLabel(), "undo", "compact") : ""}</div>
 ${log.length ? '<div class="timeline">' + log.map((r) => `<div class="event"><i>${icon(r.label === "Received" ? "done" : r.label.startsWith("Undo") ? "undo" : r.label === "Drafted" ? "ai" : "history", 17)}</i><div><h3>${esc(r.label)}${r.person ? " · " + esc(r.person) : ""}</h3><span>${esc(r.ids.join(", "))}</span><p>${esc(r.detail)}</p></div></div>`).join("") + "</div>" : '<div class="empty">New drafts, decisions and receipts will appear here.</div>'}<small>Shows up to 100 recent events. A new draft or workbook ends the previous undo window.</small></div>`,
  );
}
function settings() {
  modal(
    "Reminder settings",
    `<div class="stack"><div class="note">As of ${day(S.today)} · Escalate after ${plural(S.settings.reminders_before_escalation,"reminder")} · ${S.settings.heads_up_window}-day heads-up</div><label>Days between reminders<input type="number" min="1" max="365" value="${S.settings.days_between_reminders}" id="interval"></label><div id="forecast" aria-live="polite"></div><p>Changing the interval clears current approvals, skips and drafts. Export first to keep a copy.</p><div class="actions">${btn("apply", "Update interval", "check", "primary")}${btn("close", "Cancel", "", "plain")}</div></div>`,
  );
  forecast();
}
async function forecast() {
  const input = $("interval");
  if (!input) return;
  const val = Number(input.value);
  if (!Number.isInteger(val) || val < 1 || val > 365) {
    $("forecast").textContent = "Enter 1 to 365 whole days.";
    return;
  }
  try {
    const r = await api("preview-interval", { days_between: val });
    if ($("interval") !== input || Number(input.value) !== val) return;
    const c = r.counts;
    $("forecast").innerHTML =
      `<div class="projections"><div><small>Eligible items</small><b>${S.counts.actionable_items} to ${c.actionable_items}</b></div><div><small>Routable groups</small><b>${S.counts.ready_groups} to ${c.ready_groups}</b></div></div><div class="changes">${r.changes.map((x) => '<div class="split"><span>' + esc(x.id) + " · " + esc(x.person) + "</span>" + chip(x.after) + "</div>").join("") || "<small>No stage changes.</small>"}</div>`;
  } catch (e) {
    if ($("interval") === input && Number(input.value) === val) $("forecast").textContent = e.message;
  }
}
function searchAll() {
  modal(
    "Find in this workbook",
    '<div class="field omnibox">' +
      icon("search", 20) +
      '<input type="search" id="command" aria-label="Search across workbook" placeholder="Search names, projects, IDs or deliverables" autocomplete="off"></div><div id="found" role="list"></div><p class="small commandFoot">Use the up and down keys to move. Press Enter to open.</p>',
  );
  $("command").focus();
  findAll("");
}
function findAll(str) {
  const tokens = str.toLowerCase().trim().split(/\s+/);
  const has = (s) => tokens.every((w) => s.toLowerCase().includes(w));
  const hit = (a, v, k, t, l) =>
    '<button data-action="' +
    a +
    '" data-value="' +
    esc(v) +
    '">' +
    icon(k, 17) +
    "<span>" +
    esc(t) +
    "</span><small>" +
    esc(l) +
    "</small></button>";
  const gs = rank(S.groups)
    .filter((g) => has(g.person + " " + items(g)[0].organisation))
    .slice(0, 5);
  const ps = projectsAll()
    .filter(([n]) => has(n))
    .slice(0, str ? 5 : 2);
  const rows = S.items
    .filter((i) => has([i.id, i.project, i.item, i.person, i.blocking, i.organisation].join(" ")))
    .slice(0, 12);
  $("found").innerHTML =
    gs.map((g) => hit("jump", g.key, "mail", g.person, labels[status(g)])).join("") +
      ps.map(([n]) => hit("side-project", n, "building", n, "Project")).join("") +
      rows.map((i) => hit("item", i.row, "file", i.item, i.id)).join("") ||
    '<div class="empty">No matching items or people.</div>';
  commandIndex = 0;
  highlightHit();
}
function highlightHit() {
  const hits = [...document.querySelectorAll("#found button")];
  hits.forEach((b, n) => b.classList.toggle("pointed", n === commandIndex));
  hits[commandIndex]?.scrollIntoView({ block: "nearest" });
}

function register() {
  return `<div class="title"><div><h1>${itemFilter === "upcoming" ? "Due soon" : itemFilter === "issues" ? "Flagged rows" : "Item register"}</h1><p>${S.items.length} total &nbsp;·&nbsp; ${S.counts.overdue} overdue &nbsp;·&nbsp; ${day(S.today)}</p></div><div class="actions">${facet ? btn("clearFacet", (facet.key === "dependency" ? JSON.parse(facet.value)[1] : facet.value) + " ×", "", "quiet") : ""}${btn("filter", "Flagged rows · " + S.counts.issues, "alert", "", "issues")}</div></div>
 <div class="card"><div class="filters"><input id="search" type="search" placeholder="Search ID, project, person or item" aria-label="Search register" value="${esc(itemQuery)}"><select id="itemFilter" aria-label="Register filter">${options([["all", "All items"], ["late", "Overdue"], ["eligible", "Eligible for reminders"], ["issues", "Flagged rows"], ["upcoming", "Due soon"], ...Object.entries(labels).filter(([s]) => !["held", "approved", "skipped"].includes(s))], itemFilter)}</select>
 <select id="registerSort" aria-label="Sort register">${options(
   [
     ["default", "Workbook order"],
     ["late", "Most overdue"],
     ["date", "Earliest due"],
     ["project", "Project A–Z"],
     ["person", "Person A–Z"],
   ],
   registerSort,
 )}</select>${link("filter", "Reset", "all")}<span class="right small" id="shown"></span></div>
 <div class="table"><table><thead><tr><th>Item &amp; project</th><th>Person</th><th>Due date</th><th>Stage</th><th>Review</th></tr></thead><tbody id="rows"></tbody></table></div></div>`;
}
function fillRows() {
  const arr = S.items.filter(
    (i) =>
      (!facet ||
        (facet.key === "dependency"
          ? depId(i) === facet.value
          : facet.key === "issue"
            ? i.issues.includes(facet.value)
            : String(i[facet.key] || "Unassigned") === facet.value)) &&
      [i.person, i.project, i.id, i.item, i.organisation, i.requester]
        .join(" ")
        .toLowerCase()
        .includes(itemQuery.trim().toLowerCase()) &&
      (itemFilter === "all" ||
        (itemFilter === "late" && i.is_overdue) ||
        (itemFilter === "issues" && i.issues.length) ||
        (itemFilter === "upcoming" && upcoming(i)) ||
        (itemFilter === "eligible" && stages.slice(0, 3).includes(i.stage)) ||
        itemFilter === i.stage),
  );
  if (registerSort === "date") arr.sort((a, b) => String(a.due || "z").localeCompare(String(b.due || "z")));
  if (registerSort === "project" || registerSort === "person")
    arr.sort((a, b) => String(a[registerSort]).localeCompare(String(b[registerSort])));
  if (registerSort === "late") arr.sort((a, b) => (b.days_overdue || -1) - (a.days_overdue || -1));
  $("shown").textContent = arr.length + " of " + S.items.length + " rows";
  $("rows").innerHTML =
    arr
      .map((i) => {
        const g = S.groups.find((x) => x.items.includes(i.id));
        return `<tr><td><button class="rowlink" data-action="item" data-value="${i.row}">${esc(i.item || "Untitled item")}</button><span class="fine">${esc(i.id)} · ${esc(i.project)} · Row ${i.row}</span>${i.issues.length ? '<span class="fine bad">' + esc(i.issues.join(" · ")) + "</span>" : ""}</td><td>${esc(i.person)}<span class="fine">${esc(i.party_type)}</span></td>
 <td class="nowrap">${esc(i.due || "Unknown")}<span class="fine ${i.is_overdue ? "bad" : ""}">${i.is_overdue ? plural(i.days_overdue, "day") + " late" : esc(i.status)}</span></td><td>${chip(i.stage)}<span class="fine">${i.stage === "wait" ? "Last " + esc(i.last_reminder) : i.stage === "received" ? esc(i.received) : plural(i.reminders, "reminder")}</span></td><td><div class="actions">${i.correctable?.length ? link("fix", "Fix", "" + i.row) : ""}${g ? link("jump", g.held ? "Review hold" : g.approval ? "Approved" : g.skipped ? "Skipped" : "Draft", g.key) : ""}${String(i.status).toLowerCase() === "open" ? btn("receive", "Received", "check", "compact", i.id) : ""}</div></td></tr>`;
      })
      .join("") ||
    '<tr><td colspan="5" class="empty">No matching rows. ' +
      link("filter", "Show all items", "all") +
      "</td></tr>";
}
function viewItem(row) {
  const i = S.items.find((i) => String(i.row) === row),
    g = S.groups.find((x) => x.items.includes(i.id));
  const keys = [
    ["Project", "project"],
    ["Item", "item"],
    ["Person", "person"],
    ["Requested by", "requester"],
    ["Requested", "requested"],
    ["Due", "due"],
    ["Reminders", "reminders"],
    ["Last reminder", "last_reminder"],
    ["Blocking", "blocking"],
    ["Priority", "priority"],
    ["Internal notes", "notes"],
    ["Received", "received"],
  ];
  modal(
    String(i.id || "Missing ID") + " · Register row " + row,
    `<div class="stack"><div class="flex">${chip(i.stage)}${esc(i.issues.join(" · "))}</div><dl class="detail">${keys.map(([t, k]) => "<dt>" + t + "</dt><dd>" + esc(i[k] ?? "—") + "</dd>").join("")}</dl>
 ${correctionCard(i)}${i.blocking && sameParty(i.status, "open") ? link("impact", "Trace dependency", depId(i), "network") : ""}${i.stage === "wait" ? '<div class="note">Next eligible on ' + nextDate(i) + ".</div>" : ""}<div class="actions">${g ? btn("jump", "Review draft", "mail", "primary", g.key) : ""}${String(i.status).toLowerCase() === "open" ? btn("receive", "Mark received", "check", "", i.id) : ""}</div></div>`,
  );
}
let pairNames = [];
function compare() {
  const candidate = (stage) =>
    S.groups.filter(
      (g) => g.stage === stage && !g.skipped && !g.held && (g.draft || !g.needs_sender_confirmation),
    );
  const pair = ["friendly", "firm"].map(
    (stage) =>
      candidate(stage).find((g) => g.key === chosen && g.draft) || candidate(stage).find((g) => g.draft),
  );
  if (pair.some((g) => !g)) {
    const all = ["friendly", "firm"].map((stage, i) => pair[i] || candidate(stage)[0]);
    const drafts = S.groups.filter((g) => g.draft);
    if (all.every((x) => x)) {
      pairNames = all.map((g) => g.key);
      modal(
        "Compare drafts",
        '<div class="stack"><p>Review a first reminder alongside a firmer follow-up. Only missing drafts will be generated.</p>' +
          all
            .map(
              (g) =>
                '<div class="flex optionRow">' +
                avatar(g.person) +
                "<b>" +
                esc(g.person) +
                '</b><div class="right">' +
                chip(g.stage) +
                "</div></div>",
            )
            .join("") +
          btn("pair", "Prepare comparison", "compare", "primary") +
          "</div>",
      );
      return;
    }
    if (drafts.length < 2) {
      modal("Compare drafts", "<p>Generate two emails to compare. Held and skipped groups are excluded.</p>");
      return;
    }
    pairNames = drafts.slice(0, 2).map((g) => g.key);
  } else pairNames = pair.map((g) => g.key);
  comparison();
}
async function preparePair() {
  const prepare = $("dialog").querySelector("[data-action=pair]");
  $("modalError").textContent = "";
  $("dialog").setAttribute("aria-busy", "true");
  try {
    for (const k of pairNames) {
      const g = group(k);
      if (g.draft) continue;
      if (!$("dialog").open) break;
      prepare.textContent = "Drafting for " + g.person + "…";
      const res = await api("generate", { key: k, sender: g.suggested_sender });
      adopt(res.state);
    }
  } finally {
    prepare.textContent = "Prepare comparison";
    $("dialog").removeAttribute("aria-busy");
    render();
  }
  if ($("dialog").open) comparison();
}
function comparison() {
  const pair = pairNames.map(group);
  modal(
    "Compare drafts",
    `<div id="comparePanel"><p>Review how previous reminders change the tone and request.</p><div class="pair">${pair
      .map((g, i) => {
        const d = g.draft,
          rows = items(g);
        const choices = S.groups
          .filter((x) => x.draft && x.key !== pairNames[1 - i])
          .map((x) => [x.key, x.person]);
        return `<div class="compareLetter"><div class="split head"><select aria-label="Recipient ${i + 1}" data-compare="${i}">${options(choices, g.key)}</select>${chip(g.stage)}</div>
 <p class="small">${plural(Math.max(...rows.map((i) => i.reminders)), "previous reminder")} · ${esc(g.email)}</p>${editing.has(g.key) ? '<div class="note warn">Unsaved wording · Review before approval</div>' : managerEdits(d.validation.review) ? '<p class="small">' + esc(reviewOrigin(d, d.validation.review)) + '</p>' : ''}<div class="subject">${esc(d.subject)}</div><div class="letter">${esc(editing.get(g.key)?.body ?? d.body)}</div>
 <div class="split">${btn("jump", "Review " + g.person, "mail", "quiet", g.key)}<small>${editing.has(g.key) ? "Unsaved edits" : g.approval ? "Approved" : "Draft"}</small></div></div>`;
      })
      .join("")}</div></div>`,
    true,
  );
}
function shortcuts() {
  modal(
    "Keyboard shortcuts",
    '<div class="stack">' +
      [
        ["Search the workbook", "⌘ / Ctrl K"],
        ["Next recipient", "J"],
        ["Previous recipient", "K"],
        ["Generate a new draft", "G"],
        ["Open a reply", "R"],
        ["Close dialog", "Esc"],
      ]
        .map(([d, k]) => '<div class="split optionRow">' + d + "<kbd>" + k + "</kbd></div>")
        .join("") +
      "</div>",
  );
}
function scheduleChecks() {
  const edit = editing.has(chosen);
  $("checks").disabled = edit || $("sender").value !== group(chosen).draft.sender;
  $("revert").hidden = !edit;
  currentValidation = null;
  const switched = $("sender").value !== group(chosen).draft.sender;
  markReview(switched || edit ? "pending" : "ready",
    switched ? "Regeneration needed" : edit ? "Checking edits…" : "Register matched");
  $("checks").classList.remove("bad");
  $("editWarnings").hidden = true;
  seq++;
  clearTimeout(checkTimer);
  if (edit) checkTimer = setTimeout(validateText, 260);
}
function rememberSource(n) {
  srcName = n;
  try {
    sessionStorage.setItem("sourceTitle", srcName);
  } catch (e) {}
}
document.addEventListener("keydown", (e) => {
  if (e.isComposing) return;
  if (e.key === "Escape") {
    document.body.classList.remove("menuOpen");
    return;
  }
  if (e.target.id === "command") {
    const n = document.querySelectorAll("#found button").length;
    if (!n) return;
    if (e.key === "Enter") {
      e.preventDefault();
      document.querySelectorAll("#found button")[commandIndex]?.click();
      return;
    }
    if (["ArrowDown", "ArrowUp"].includes(e.key)) {
      e.preventDefault();
      commandIndex = (commandIndex + (e.key === "ArrowDown" ? 1 : -1) + n) % n;
      highlightHit();
    }
    return;
  }
  if (busy || !S?.loaded || $("dialog").open) return;
  if (e.key.toLowerCase() === "k" && (e.metaKey || e.ctrlKey)) {
    e.preventDefault();
    searchAll();
    return;
  }
  if (
    /INPUT|SELECT|TEXTAREA/.test(e.target.tagName) ||
    e.metaKey ||
    e.altKey ||
    e.ctrlKey ||
    e.defaultPrevented
  )
    return;
  if (e.key === "?") {
    shortcuts();
    return;
  }
  if (tab !== 1 || receipt) return;
  if (e.key === "j" || e.key === "k") moveQueue(e.key === "j" ? 1 : -1);
  if (e.key === "g" && !group(chosen)?.draft) document.querySelector("[data-action=generate]")?.click();
  if (e.key === "r") document.querySelector("[data-action=reply]")?.click();
});

function previewMessage(g) {
  const d = g.draft;
  const body = $("draftBody").value;
  const cc = g.stage === "escalate" && g.cc;
  const edited = editing.has(g.key);
  const warning = edited && (!currentValidation || !currentValidation.ok);
  modal(
    "Email preview",
    `<article class="mailPreview">
 <div class="split"><h3>${esc(d.subject)}</h3>${chip(g.stage)}</div>
 <dl><dt>From</dt><dd>${esc(d.sender)}</dd>
 <dt>To</dt><dd>${esc(g.person)} <span>&lt;${esc(g.email)}&gt;</span></dd>
 ${cc ? "<dt>CC</dt><dd>" + esc(g.cc_name) + " <span>&lt;" + esc(g.cc) + "&gt;</span></dd>" : ""}
 </dl><div class="previewOrigin">${warning ? "Unapproved text · Resolve edits before approval" : esc(reviewOrigin(d,edited ? currentValidation.review : d.validation.review))}</div>
 <div class="letterText">${esc(body)}</div>
 <div class="previewFoot"><span>${icon("lock", 15)} Local preview only</span><span>${g.approval ? "Approved" : warning ? "Review edits before approval" : edited ? "Unsaved edits" : "Draft"} · ${plural(g.items.length, "item")}</span></div>
 </article>`,
  );
  $("dialog").classList.add("mailView");
}
function emphasizeRejection(d, phrase) {
  const row = item(d.focus?.[0]),
    block = row?.blocking;
  if (!block || !phrase) return esc(phrase);
  const i = phrase.toLowerCase().lastIndexOf(block.toLowerCase());
  if (i < 0) return esc(phrase);
  const start = i - (phrase.substring(0, i).match(/(?:and\s+(?:the\s+)?)$/i) || [""])[0].length;
  return (
    esc(phrase.slice(0, start)) +
    "<mark>" +
    esc(phrase.slice(start, i + block.length)) +
    "</mark>" +
    esc(phrase.slice(i + block.length))
  );
}
// Keep just the open reply while checking a claim or looking at test results.
// Retain the original nodes, never serialize quotations into a second template.
let backToReply;
function keepReply(trigger) {
  const d = $("dialog");
  const nodes = [...d.childNodes],
    scroll = d.scrollTop,
    label = d.getAttribute("aria-label");
  backToReply = () => {
    backToReply = undefined;
    d.replaceChildren(...nodes);
    d.className = "replyView";
    d.setAttribute("aria-label", label);
    d.scrollTop = scroll;
    refreshManualCount();
    trigger.focus({ preventScroll: true });
  };
}
$("dialog").addEventListener("close", () => {
  backToReply = undefined;
});
// Bring the user back to the registered deliverable before a reply can affect it.
function verifyReport(id, el) {
  const i = item(id);
  const quote = el.closest(".matchRow")?.querySelector(".quote").textContent;
  if (!i || !quote) return;
  const caseId = i.id;
  keepReply(el);
  modal(
    "Check the actual file",
    `<div class="stack proofForm">
 <p>This is a sender claim. Open the file separately and check the item, project and version before recording receipt.</p>
 <div class="pairedEvidence"><div><small>Unverified reply · ${esc(i.person)}</small><b>${esc(quote)}</b></div>
 <div><small>${esc(caseId)} · ${esc(i.project)} · Register row ${i.row}</small><b>${esc(i.item)}</b></div></div>
 <label class="verifyFile"><input type="checkbox" id="verifiedFile"><span>I opened the file and verified the correct item and version.</span></label>
 <div class="split">${btn("backReply", "Leave open", "", "plain")}${btn("receive", "Mark received", "check", "primary", caseId, true)}</div>
 </div>`,
  );
  const check = $("verifiedFile"),
    action = $("dialog").querySelector('[data-action="receive"]');
  check.onchange = () => (action.disabled = !check.checked);
  check.focus({preventScroll:true});
}
function checks(d) {
  const focus = item(d.focus?.[0]);
  const v = currentValidation || d.validation;
  const rejects = d.rejected_attempts || [];
  const proof = focus
    ? `<div class="pairedEvidence">
 <div><small>${esc(focus.id)} · Requested item</small><b>${esc(focus.item)}</b></div>
 <div><small>What it holds up</small><b>${esc(focus.blocking || "None recorded")}</b></div></div>`
    : "";
  const editedFields = managerEdits(v.review);
  modal(
    "Draft checks",
    `<div class="stack"><p>${esc(d.model)} · ${d.retry_count ? "Corrected on retry" : "First pass"} · Register row ${esc(focus?.row ?? "—")}</p>
 ${proof}
 ${rejects
   .map(
     (
       r,
     ) => `<div class="note warn"><b>Rejected AI opening</b><p class="evidence">“${emphasizeRejection(d, r.excerpt)}”</p>${esc(r.reason)}</div>
 <div class="note success"><b>Second pass · item only</b><p class="evidence">“${esc(d.original_opening || d.body.split("\n")[2])}”</p>The dependency stays on the source line.</div>`,
   )
   .join("")}
 <div class="reviewTrace">
 <span><b>Register</b>${esc(d.focus?.length ? "Recipient, items, dates and dependencies" : "Item details")}</span>
 <span><b>Original opening</b>${esc(d.original_opening)}</span>
 <span><b>Manager edits</b>${!v.ok ? "Unapproved text. Resolve edits first." : esc(editedFields || "None")}</span>
 </div>
 <details ${!v.ok || !rejects.length ? "open" : ""} class="checkDetails"><summary>${v.ok ? "Structure and wording checks" : "Resolve before approval"}</summary>
 <div class="checks">${v.checks.map((c) => `<div><b class="${c.passed ? "good" : "bad"}">${icon(c.passed ? "check" : "alert")} ${esc(c.name)}</b><small>${esc(c.detail)}</small></div>`).join("")}</div></details>
 <p class="small">The register supplies the source lines. Review the generated language, recipients and meaning yourself.</p></div>`,
  );
  $("dialog").classList.add("checksView");
}
function replyAudit(m, b, total) {
  const miss = m.errors.find((e) => e.predicted === "reported_received") || m.errors[0];
  const names = {
    review: "human review",
    delayed: "delay",
    promised: "promise",
    reported_received: "delivery",
  };
  return `<div class="calloutGrid">
 <div class="quality"><b>${m.correct} / ${total}</b>correct labels</div>
 <div class="quality"><b>${m.correct_suggestions} / ${m.suggestions}</b>correct suggestions</div>
 <div class="quality"><b>${m.false_delivery}</b>wrong delivery label${m.false_delivery === 1 ? "" : "s"}</div></div>
 <table><thead><tr><th>Correct labels</th><th>Model + checks</th><th>Keywords</th></tr></thead><tbody>${Object.entries(
   { reported_received: "Delivery reported", delayed: "Delay", promised: "Promise", review: "Unclear" },
 )
   .map(
     ([k, t]) =>
       `<tr><td>${t}</td><td>${m.by_class[k].correct} / ${m.by_class[k].total}</td><td>${b.by_class[k].correct} / ${b.by_class[k].total}</td></tr>`,
   )
   .join("")}
 <tr><td>Overall</td><td><b>${m.correct} / ${total}</b></td><td>${b.correct} / ${total}</td></tr></tbody></table>
 ${miss ? `<div class="note warn"><b>One missed or incorrect update</b>“${esc(miss.text)}”<br>Predicted ${names[miss.predicted]} · Expected ${names[miss.expected]}</div>` : ""}
 <p class="small">The model deferred ${total - m.suggestions} replies. Keywords deferred ${total - b.suggestions} and made ${b.false_delivery} incorrect delivery predictions. File verification stays with the reviewer.</p>`;
}
async function evidence(el) {
  const fromReply = Boolean(el.closest("#dialog") && $("replyText"));
  const { total, training, model, baseline, floor_plan: prior, comments: study } = await api("evaluate");
  if (fromReply) {
    if (!$("dialog").open || !el.isConnected) return;
    keepReply(el);
  }
  const missed = study.model.errors.filter(e => e.predicted === "review").length;
  const actionable = study.total - study.model.by_class.review.total;
  modal(
    "Reply AI · measured limits",
    `<div class="stack"><p>${study.total} synthetic replies about a request for submission comments. ${study.matches_frozen ? "A separate AI wrote these before seeing the code. Reply logic was frozen before scoring." : "The code or the examples have changed. This is a replay."}</p>
    <div class="studyLimit">${missed} of ${actionable} actionable updates were left for a person to interpret.</div>
    ${replyAudit(study.model,study.baseline,study.total)}
    <details class="regression"><summary>Regression test · ${total} previously seen replies</summary>
      <div class="stack"><p>One grading plan. Ten cases per label. Training used ${training} synthetic examples.</p>
      ${replyAudit(model,baseline,total)}</div></details>
    <details class="priorFloor"><summary>Earlier test · ${prior.total} previously seen floor plan replies</summary>
      <div class="stack">${replyAudit(prior.model,prior.baseline,prior.total)}</div></details>
    ${fromReply ? btn("backReply", "Back to reply", "", "compact") : ""}</div>`,
  );
  $("dialog").classList.add("replyView");
}
// Unverified replies live in this page only. One entry per submitted message,
// independent of the register, drafts, approvals, history and undo stack.
const manualReplies = new Map();
let manualNumber = 0;
function refreshManualCount() {
  const count = manualReplies.size;
  document.querySelectorAll("[data-manual-count]").forEach(el => el.textContent = count);
  document.querySelectorAll("[data-manual-ref]").forEach(el => {
    const kept = manualReplies.has(el.dataset.manualRef);
    el.textContent = kept ? "Saved in this tab" : "Reviewed · register unchanged";
  });
}
function holdForReview(g, source, parts, spans) {
  if (!parts.some(p => p.intent === "review")) return "";
  // Rechecking an identical paste should not grow the review queue. A
  // repeated phrase inside that paste still owns its own source range.
  const prior = [...manualReplies.values()].find(r => r.key === g.key && r.source === source);
  const ref = prior?.ref ?? String(++manualNumber);
  manualReplies.set(ref, {ref, key:g.key, person:g.person, source, parts, spans});
  refreshManualCount();
  return ref;
}
function reviewQueue(trigger) {
  if (trigger) {
    if ($("dialog").open && $("replyText") && trigger.closest("#dialog")) keepReply(trigger);
    else backToReply = undefined;
  }
  const entries = [...manualReplies.values()].reverse();
  modal("Manual review", `<div class="stack">
    <p>Unverified messages in this tab. Read the full text before following up. Reviewing a message only removes it from this list. Reloading or importing clears it. Nothing here goes into Excel.</p>
    ${backToReply ? btn("backReply","Back to reply","","quiet") : ""}
    ${entries.length ? entries.map(r => {
      const pending = r.parts.filter(p => p.intent === "review");
      return `<section class="reviewEntry" aria-label="Message ${r.ref} from ${esc(r.person)}">
        <div class="split"><h3>${esc(r.person)}</h3><small>Message ${r.ref} · Unverified</small></div>
        <div class="reviewSource">${esc(r.source)}</div>
        <ol class="reviewReasons">${r.parts.map((p,index) => p.intent !== "review" ? "" :
          `<li value="${index+1}">${esc(p.reason)}</li>`).join("")}</ol>
        <div class="split"><small>${pending.length} of ${r.parts.length} for review</small>
          ${btn("ackReview","Reviewed · keep open","check","quiet",r.ref)}</div></section>`;
    }).join("") : '<p role="status">No messages waiting for manual review.</p>'}
  </div>`);
  $("dialog").classList.add("replyView");
  $("dialog").querySelector('[data-action="backReply"], [data-action="ackReview"], [data-action="close"]')?.focus({preventScroll:true});
}
function retainedResult(r, t) {
  if (r?.source !== t || !r.parts?.length || !r.spans?.length) return false;
  let pos = 0, expected = 0;
  const chars = Array.from(t);
  for (const s of r.spans) {
    if (s.start !== pos || !Number.isInteger(s.end) || s.end <= pos || s.end > chars.length) return false;
    if (s.part !== null) {
      const part = r.parts[s.part];
      if (s.part !== expected++ || !part) return false;
      const original = chars.slice(pos,s.end).join("");
      if ((r.mode === "whole" ? original : original.trim()) !== part.quote) return false;
      if (!["review","reported_received","delayed","promised"].includes(part.intent)) return false;
    }
    pos = s.end;
  }
  return pos === chars.length && expected === r.parts.length;
}
function reply(g) {
  const arr = openFor(g.person);
  modal(
    "Reply from " + g.person,
    `<div class="stack"><p>Use fictional text and one item per sentence. Analyze up to 500 characters. Longer messages stay intact for manual review.</p>
 <div class="matchSummary">${arr.map((i) => `<div><b>${esc(i.id)}</b><span>${esc(i.item)}</span></div>`).join("")}</div>
 <textarea id="replyText" rows="3" aria-label="Reply text" placeholder="Paste a fictional reply…"></textarea>
 <div class="split replyActions">${btn("analyze", "Check reply", "ai", "primary")}<button id="openReview" data-action="manualQueue" class="link">Manual review <b data-manual-count>${manualReplies.size}</b></button>${link("evidence", "Test reply AI")}</div><div id="suggestion" aria-live="polite"></div></div>`,
  );
  $("dialog").classList.add("replyView");
  $("replyText").focus();
}
async function analyze(g) {
  const input = $("replyText"), t = input.value;
  if (!t.trim()) {
    $("suggestion").textContent = "Paste a reply first.";
    input.focus();
    return;
  }
  let r;
  try {
    r = await api("reply", { key: g.key, text: t });
    if (!retainedResult(r, t)) throw Error("Unmatched text");
  } catch (error) {
    r = {source:t, spans:[{start:0,end:Array.from(t).length,part:0}], mode:"whole",
      parts:[{quote:t, intent:"review", id:null,
        reason:"Analysis unavailable or the register changed. Check the original and refresh if necessary."}]};
  }
  const parts = r.parts, ref = holdForReview(g,t,parts,r.spans);
  if (input !== $("replyText") || input.value !== t) return;
  const labels = {reported_received:"Delivery reported", delayed:"Possible delay",
    promised:"Future commitment", review:"Needs clarification"};
  const draw = (part) => {
    const i = part.id ? item(part.id) : null;
    return `<section class="note matchRow ${part.intent}"><span class="intentIcon">${icon({ reported_received: "file", promised: "date", delayed: "clock", review: "alert" }[part.intent], 17)}</span>
    <div><b>${esc(labels[part.intent])}${i ? " · " + esc(i.id) : ""}</b>
    <div class="quote">“${esc(part.quote)}”</div>
    ${i ? "<small>" + esc(i.item) + "</small>" : ""}
    ${!i || part.intent === "review" || part.reason?.startsWith("Inferred") ? "<small>" + esc(part.reason) + "</small>" : ""}
    ${part.intent === "reported_received" ? '<small class="claimOnly">Sender claim · File unverified</small>' :
       part.intent === "review" ? "" : "<small>Unverified suggestion · No status change</small>"}
    </div>${part.intent === "reported_received" && i ? btn("verifyReport", "Verify file", "check", "compact", i.id) : ""}
    </section>`;
  };
  const manual = parts.filter(p => p.intent === "review"), suggested = parts.filter(p => p.intent !== "review");
  const unit = r.mode === "whole" ? "Full message" : plural(parts.length,"statement");
  $("suggestion").innerHTML =
    `<div class="split replyHeadline"><h3>${unit} · ${suggested.length} suggested</h3><small>Nothing changed</small></div>
 <div class="replyMatches">${suggested.map(draw).join("")}</div>
 ${ref ? `<div class="split manualHeading"><strong>Manual review · ${manual.length}</strong><small data-manual-ref="${ref}">Saved in this tab</small></div>
 <div class="replyMatches">${manual.map(draw).join("")}</div>` : ""}
 <div class="modelFoot">${icon("shield", 16)} <small>${r.model ? esc(r.model) + " with source matching. " : ""}Read the full reply. Verify files yourself.</small></div>`;
}

function jump(key, filter = "all") {
  tab = 1;
  receipt = null;
  chosen = key;
  query = "";
  queueFilter = filter;
  render();
  window.scrollTo(0, 0);
}
function filter(v, key = null) {
  if (v === "groups") return jump("");
  if (v === "all") registerSort = "default";
  tab = 2;
  itemQuery = "";
  facet = key ? { key, value: v } : null;
  itemFilter = key ? "late" : v;
  render();
  window.scrollTo(0, 0);
}
async function mutate(path, payload) {
  const r = await api(path, payload);
  commitDecision(r.state);
  $("dialog").close();
  render();
}
async function bulk() {
  const ready = S.groups.filter(
    (g) => !g.draft && !g.held && !g.skipped && !g.needs_sender_confirmation && !g.approval,
  );
  if (!ready.length) {
    toast("No new single-requester drafts. Check held or mixed-requester groups.");
    return;
  }
  let ok = 0,
    errors = [];
  try {
    runningBatch = true;
    stopBatch = false;
    for (const g of ready) {
      if (stopBatch) break;
      $("loading").hidden = false;
      $("loading").innerHTML =
        '<div><span class="spinner"></span><b>Drafting ' +
        (ok + errors.length + 1) +
        " of " +
        ready.length +
        " · " +
        esc(g.person) +
        '</b><button id="cancelBatch">Stop after this draft</button></div>';

      try {
        const r = await api("generate", { key: g.key, sender: g.suggested_sender });
        adopt(r.state);
        ok++;
      } catch (e) {
        errors.push(g.person + " — " + e.message);
        if (/stale|unavailable/i.test(e.message)) break;
      }
    }
  } finally {
    runningBatch = false;
    $("loading").hidden = true;
    render();
  }
  toast(ok + " drafts created. Mixed requesters need a selection. Nothing sent.");
  if (errors.length) modal("Some groups need review", "<p>" + errors.map(esc).join("<br>") + "</p>");
}
async function action(a, v, el) {
  const g = group(chosen),
    key = chosen,
    sender = $("sender")?.value;
  const fromClaim = a === "receive" && !!el.closest(".proofForm");
  if (fromClaim && !$("verifiedFile")?.checked) throw Error("Confirm the file and version first.");
  if (["jump", "bulk", "receive", "close"].includes(a)) $("dialog").close();
  switch (a) {
    case "drawer":
      document.body.classList.toggle("menuOpen");
      return;
    case "advance":
      advance();
      return;
    case "pair":
      return preparePair();
    case "shortcuts":
      return shortcuts();
    case "resetQueue":
      return jump("");
    case "sync":
      adopt(await api("state"));
      receipt = null;
      undoMail = null;
      draftSenders.clear();
      rememberSource("");
      render();
      toast("Current register loaded.");
      return;
    case "undo": {
      const previous = undoMail,
        revision = S.revision;
      const r = await api("undo", {});
      if (previous?.revision === revision) {
        for (const [k, e] of previous.editing)
          if (
            !editing.has(k) &&
            (!group(k)?.draft || group(k)?.approval || group(k)?.draft.generated_at !== e.source)
          )
            editing.set(k, e);
        for (const [k, n] of previous.draftSenders) if (!draftSenders.has(k)) draftSenders.set(k, n);
        if (tab === 1) {
          chosen = previous.chosen;
          queueFilter = "all";
          query = "";
        }
      }
      adopt(r.state);
      receipt = null;
      $("dialog").close();
      render();
      toast("Last decision undone.");
      return;
    }
    case "impact":
      return dependencyPanel(v);
    case "dependencyRows":
      $("dialog").close();
      tab = 2;
      itemQuery = "";
      itemFilter = "all";
      facet = { key: "dependency", value: v };
      render();
      window.scrollTo(0, 0);
      return;
    case "fix":
      viewItem(v);
      $("dialog").querySelector(".repair input")?.focus();
      return;
    case "correct":
      return correctSource(v);
    case "activity":
      return historyPanel();
    case "searchAll":
      return searchAll();
    case "flag-focus":
      tab = 2;
      itemQuery = "";
      facet = { key: "issue", value: v };
      itemFilter = "issues";
      render();
      window.scrollTo(0, 0);
      return;
    case "side-project":
      $("dialog").close();
      return filter(v, "project");
    case "revertText":
      editing.delete(chosen);
      fillQueue();
      return;
    case "close":
      return;
    case "home":
    case "tab":
      tab = Number(v || 0);
      if (tab === 2) {
        facet = null;
        itemQuery = "";
        itemFilter = "all";
      }
      window.scrollTo(0, 0);
      receipt = null;
      render();
      return;
    case "open":
      $("upload").click();
      return;
    case "sample":
      return load({ sample: true });
    case "export": {
      if (
        editing.size &&
        !confirm(
          "Unapproved edits are still in the browser. Export saved drafts and decisions without those edits?",
        )
      )
        return;
      const x = document.createElement("a");
      x.href = "/api/export";
      x.download = "reviewed-register.xlsx";
      x.click();
      toast("Export requested · register and review history included.");
      return;
    }
    case "settings":
      return settings();
    case "apply":
      await mutate("settings", { days_between: Number($("interval").value) });
      toast("Reminder policy updated. Queue recalculated.", false, true);
      return;
    case "filter":
      return filter(v);
    case "project":
    case "person":
      return filter(v, a);
    case "clearFacet":
      facet = null;
      render();
      return;
    case "review":
      return jump(rank(readyGroups())[0]?.key || "");
    case "jump":
      return jump(v);
    case "held":
      return jump("", "held");
    case "choose":
      receipt = null;
      chosen = v;
      fillQueue();
      if (window.innerWidth <= 770) $("composer").scrollIntoView({ block: "start" });
      return;
    case "next":
      advance();
      return;
    case "item":
      return viewItem(v);
    case "wording":
      return wordingDialog(g);
    case "applyWording":
      return applyWording(g);
    case "preview":
      return previewMessage(g);
    case "checks":
      return checks(g.draft);
    case "compare":
      return compare();
    case "manualQueue":
      return reviewQueue(el);
    case "ackReview":
      manualReplies.delete(v);
      refreshManualCount();
      reviewQueue(null);
      return;
    case "verifyReport":
      return verifyReport(v, el);
    case "reply":
      return reply(g);
    case "analyze":
      return analyze(g);
    case "evidence":
      return evidence(el);
    case "backReply":
      return backToReply?.();
    case "bulk":
      return bulk();
    case "generate":
      if (!sender) $("sender")?.focus();
      if (!sender) throw Error("Choose a recorded sender before generating this draft.");
      if (editing.has(key) && !confirm("Replace your unsaved edits with a fresh draft?")) return;
      el.textContent = "Writing & checking…";
      el.classList.add("loading");
      try {
        await mutate("generate", { key, sender });
      } finally {
        el.textContent = g.draft ? "Regenerate AI draft" : "Generate AI draft";
        el.classList.remove("loading");
      }
      return;
    case "approve":
      await mutate("approve", { key, sender, body: $("draftBody").value });
      toast("Draft approved locally. Nothing was sent.", false, true);
      return;
    case "copy":
      await navigator.clipboard.writeText(g.draft.body);
      toast("Approved text copied.");
      return;
    case "skip":
    case "restore":
      await mutate(a, { key });
      toast(a === "skip" ? "Group skipped. Restore it any time." : "Group restored.", false, true);
      return;
    case "resolve":
      await mutate("escalation", { key, name: $("ccName").value.trim(), email: $("ccEmail").value.trim() });
      toast("Escalation contact updated. Check before approving.", false, true);
      return;
    case "receive": {
      const i = item(v),
        before = S.counts.overdue;
      const r = await api("receive", { id: v, ...(fromClaim ? {via:"reply", attested:true} : {}) });
      commitDecision(r.state);
      if (tab === 1) receipt = { id: v, item: i?.item, before };
      render();
      if (tab === 1) $("composer").scrollIntoView({ block: "nearest" });
      toast("Item " + v + " marked received." + (tab === 1 ? " Overdue list refreshed." : ""), false, true);
      return;
    }
  }
}
async function run(fn, el) {
  if (busy) {
    if (el?.dataset.action === "close" && $("dialog").open) {
      $("dialog").close();
      return;
    }
    if (!runningBatch && !$("dialog").open) toast("Finishing the previous action. Please wait.");
    return;
  }
  busy = true;
  clearTimeout(timer);
  $("toast").hidden = true;
  if (el) el.disabled = true;
  try {
    await fn();
  } catch (e) {
    fail(e);
  } finally {
    busy = false;
    if (el) el.disabled = false;
  }
}
document.addEventListener("click", (e) => {
  if (e.target.id === "cancelBatch") {
    stopBatch = true;
    e.target.textContent = "Stopping…";
    return;
  }
  const el = e.target.closest("[data-action]");
  if (el && el.dataset.action !== "drawer") document.body.classList.remove("menuOpen");
  if (el && !el.disabled) {
    const keyboard = e.detail === 0;
    run(() => action(el.dataset.action, el.dataset.value || "", el), el).then(() => {
      if (!keyboard || busy) return;
      if ($("dialog").open) {
        if (el.isConnected && el.closest("#dialog") && document.activeElement === document.body)
          el.focus();
        return;
      }
      const a = el.dataset.action;
      if (["generate","revertText","applyWording"].includes(a)) focusEditor();
      else if (a === "approve") document.querySelector('#composer [data-action="copy"]')?.focus();
      else if (a === "choose") document.querySelector('#composer #sender, #composer [data-action="generate"]:enabled, #composer button:enabled')?.focus();
      else if (el.isConnected && document.activeElement === document.body) el.focus();
    });
  }
});
document.addEventListener("input", (e) => {
  const el = e.target;
  if (el.id === "command") findAll(el.value);
  if (el.id === "interval") forecast();
  if (el.id === "search") {
    itemQuery = el.value;
    fillRows();
  }
  if (el.id === "find") {
    query = el.value;
    receipt = null;
    fillQueue();
  }
  if (el.id === "replyText") $("suggestion").innerHTML = "";
  if (el.id === "draftBody") {
    const d = group(chosen).draft;
    if (d.body === el.value) editing.delete(chosen);
    else editing.set(chosen, { source: d.generated_at, body: el.value });
    scheduleChecks();
  }
});
document.addEventListener("change", (e) => {
  const el = e.target;
  if (el.id === "peopleSort") {
    sortPeople = el.value;
    $("people").innerHTML = peopleList(groupRows(late(), "person"));
    $("people").scrollTop = 0;
  }
  if (el.id === "registerSort") {
    registerSort = el.value;
    fillRows();
  }
  if (el.dataset.compare != null) {
    pairNames[Number(el.dataset.compare)] = el.value;
    comparison();
  }
  if (el.id === "upload" && el.files.length) {
    const f = el.files[0];
    el.value = "";
    importFile(f);
  }
  if (el.id === "queueFilter") {
    queueFilter = el.value;
    receipt = null;
    fillQueue();
  }
  if (el.id === "requesterFilter") {
    queueFilter = el.value;
    query = "";
    receipt = null;
    render();
    return;
  }
  if (el.id === "itemFilter") {
    itemFilter = el.value;
    if (facet?.key === "issue" && itemFilter !== "issues") facet = null;
    render();
  }
  if (el.id === "sender") {
    draftSenders.set(chosen, el.value);
    fillQueue();
  }
});
document.addEventListener("dragover", (e) => {
  e.preventDefault();
  $("dropzone")?.classList.add("over");
});
document.addEventListener("dragleave", () => $("dropzone")?.classList.remove("over"));
document.addEventListener("drop", (e) => {
  e.preventDefault();
  $("dropzone")?.classList.remove("over");
  const f = e.dataTransfer.files[0];
  if (f) importFile(f);
});
// A drop can arrive as soon as the document loads, before the first session
// revision returns. Wait for that revision before starting the import.
async function importFile(file) {
  await initialized;
  if (!S) return toast("The workspace could not start. Reload and try again.", true);
  return run(async () => load(await file.arrayBuffer(), file.name));
}
const initialized = run(async () => {
  adopt(await api("state"));
  try {
    srcName = sessionStorage.getItem("sourceTitle") || "";
  } catch (e) {}
  render();
});
