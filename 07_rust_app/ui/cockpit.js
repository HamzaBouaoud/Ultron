"use strict";
// The cockpit around the core: frame, clock, meters, storage and the day plan.
// Everything shown here is measured or saved on this PC. Nothing is decoration with
// invented numbers. The layout follows ITACHI (MIT licence), drawn new for Ultron.

const HOT = "#ffe3da", CORE = "#ff4526", DEEP = "#7a1f10", WARN = "#ffb04a";
const DEPTH = 7;                       // how many past readings the core graph shows
const coreHistory = [];
let planRows = [];

/** Prepare a canvas for sharp lines and return its pen and size. */
function pen(canvas) {
  const width = canvas.clientWidth, height = canvas.clientHeight;
  const sharp = Math.min(2, devicePixelRatio || 1), w = Math.round(width * sharp), h = Math.round(height * sharp);
  if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }      // slow, so only if it changed
  const c = canvas.getContext("2d");
  c.setTransform(sharp, 0, 0, sharp, 0, 0);
  c.clearRect(0, 0, width, height);
  return { c, width, height };
}

function line(c, points, colour, width = 1, glow = 0) {
  c.beginPath();
  points.forEach(([x, y], i) => (i ? c.lineTo(x, y) : c.moveTo(x, y)));
  c.strokeStyle = colour;
  c.lineWidth = width;
  c.shadowColor = CORE;
  c.shadowBlur = glow;
  c.stroke();
  c.shadowBlur = 0;
}

/* ---------- Frame ---------- */

function drawFrame() {
  const { c, width: w, height: h } = pen($("frame"));
  const cut = Math.min(74, w * 0.06), e = 9;
  const plate = Math.min(290, w * 0.3) / 2, mid = w / 2;
  // Outer line with cut corners, and a notch for the clock.
  const outline = [[e, e + cut], [e + cut, e], [mid - plate - 40, e], [mid - plate - 22, 16], [mid + plate + 22, 16], [mid + plate + 40, e],
    [w - e - cut, e], [w - e, e + cut], [w - e, h - e - cut], [w - e - cut, h - e], [e + cut, h - e], [e, h - e - cut], [e, e + cut]];
  setOutline(outline);
  line(c, outline, "rgb(255 69 38 / .55)", 1.2, 6);
  line(c, outline.map(([px, py]) => [mid + (px - mid) * (1 - 10 / w), h / 2 + (py - h / 2) * (1 - 12 / h)]), "rgb(255 69 38 / .18)");
  // Hot bars in the corners and on the edges.
  for (const [sx, sy] of [[1, 1], [-1, 1], [1, -1], [-1, -1]]) {
    const at = (px, py) => [sx > 0 ? px : w - px, sy > 0 ? py : h - py];
    line(c, [at(e + 8, e + cut - 16), at(e + cut - 16, e + 8)], HOT, 2.5, 16);
    if (sy < 0) line(c, [at(e + 9, e + cut + 2), at(e + cut + 2, e + 9)], CORE, 4, 22);
    line(c, [at(w * 0.1, e), at(w * 0.19, e)], HOT, 2.5, 14);
    line(c, [at(w * 0.2, e), at(w * 0.225, e)], CORE, 2, 8);
    line(c, [at(e, h * 0.17), at(e, h * 0.22)], HOT, 2.5, 12);
    for (let i = 0; i < 14; i += 1) line(c, [at(e + 5, h * 0.24 + i * 6), at(e + 9, h * 0.24 + i * 6)], "rgb(255 69 38 / .5)");
  }
  line(c, [[mid - 80, h - e], [mid + 80, h - e]], HOT, 3, 18);
}

/* ---------- Clock ---------- */

function showClock() {
  const now = new Date();
  const time = now.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
  if ($("clock-time").textContent !== time) {
    // Only the digits that changed fall into place.
    const old = $("clock-time").textContent;
    $("clock-time").replaceChildren(...[...time].map((digit, i) => el("span", old && old[i] !== digit ? "fresh" : "", digit)));
  }
  $("clock-line").style.transform = `scaleX(${now.getSeconds() / 59})`;          // the seconds
  $("clock-day").textContent = now.toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long" });
}

/* ---------- Meters ---------- */

const gigabytes = (bytes) => `${Math.round(bytes / 2 ** 30)} GB`;
const speed = (bytes) => bytes < 1024 * 1000 ? `${Math.round(bytes / 1024)} KB/s` : `${(bytes / 1048576).toFixed(1)} MB/s`;

function meter_(id, name, part, value, warn) {
  let row = $(id);
  if (!row) {
    row = el("li");
    row.id = id;
    const bar = el("div", "bar");
    for (let i = 0; i < 30; i += 1) { const cell = el("i"); cell.style.transitionDelay = `${i * 14}ms`; bar.append(cell); }
    row.append(el("span", "", name), el("b"), bar);
    $("meters").append(row);
  }
  row.classList.toggle("warn", warn);
  row.children[0].textContent = name;
  row.children[1].textContent = value;
  [...row.children[2].children].forEach((cell, i) => cell.classList.toggle("on", i < Math.round(part * 30)));
}

/** A box seen from above and the side. */
function box(c, x, y, w, d, h, colour, fill) {
  const dx = d * 0.8, dy = d * 0.42;
  const face = (points, alpha) => {
    c.beginPath();
    points.forEach(([px, py], i) => (i ? c.lineTo(px, py) : c.moveTo(px, py)));
    c.closePath();
    c.globalAlpha = alpha * fill;
    c.fillStyle = colour;
    c.fill();
    c.globalAlpha = 0.25 + 0.75 * fill;
    c.strokeStyle = colour;
    c.lineWidth = 0.8;
    c.stroke();
    c.globalAlpha = 1;
  };
  face([[x, y], [x + w, y], [x + w, y - h], [x, y - h]], 0.5);
  face([[x + w, y], [x + w + dx, y - dy], [x + w + dx, y - dy - h], [x + w, y - h]], 0.25);
  face([[x, y - h], [x + w, y - h], [x + w + dx, y - dy - h], [x + dx, y - dy - h]], 0.9);
}

let coresFrom = [], coresWay = 1, coresDrawn = 0;

/** The bars grow to a new reading instead of jumping. Drawn about 12 times a second, for one second. */
function moveCores(pace) {
  if (coresWay >= 1) return;
  coresWay = Math.min(1, coresWay + pace);
  coresDrawn += pace;
  if (coresDrawn < 0.08 && coresWay < 1) return;
  coresDrawn = 0;
  drawCores();
}

function drawCores() {
  if (!$("cores").offsetParent) return;
  const { c, width, height } = pen($("cores"));
  const count = coreHistory[0]?.length ?? 0;
  if (!count) return;
  const back = width * 0.20, rise = height * 0.34, step = (width - back - 8) / count;
  const tall = height - rise - 10;
  for (let row = coreHistory.length - 1; row >= 0; row -= 1) {      // the oldest are at the back
    const t = row / DEPTH;
    for (let i = 0; i < count; i += 1) {
      const e = coresWay * coresWay * (3 - 2 * coresWay);
      const load = row ? coreHistory[row][i] : (coresFrom[i] ?? 0) + (coreHistory[0][i] - (coresFrom[i] ?? 0)) * e;
      const h = Math.max(2, load * tall);
      box(c, 4 + i * step + t * back, height - 4 - t * rise, step * 0.62, step * 0.34, h, row === 0 ? HOT : CORE, row === 0 ? 0.95 : 0.55 * (1 - t));
    }
  }
}

function drawDrives(drives) {
  if (!$("drives").offsetParent) return;
  const { c, width, height } = pen($("drives"));
  const step = width / drives.length, w = Math.min(34, step * 0.45);
  drives.forEach((drive, i) => {
    const x = step * i + (step - w) / 2 - 6, tall = height - 18, used = 1 - drive.free / drive.total;
    const colour = used > 0.9 ? WARN : CORE;
    box(c, x, height - 4, w, 16, tall, colour, 0.06);
    box(c, x, height - 4, w, 16, tall * used, colour, 0.85);
  });
  $("drive-names").replaceChildren(...drives.map((d) => {
    const cell = el("span", d.free / d.total < 0.1 ? "warn" : "");
    cell.append(el("b", "", d.name), el("small", "", `${gigabytes(d.free)} free`));
    return cell;
  }));
  $("storage-total").textContent = `${gigabytes(drives.reduce((sum, d) => sum + d.free, 0))} free`;
}

async function readMeters() {
  if (document.hidden || innerWidth < 1000) return;
  const now = await invoke("read_pc").catch(() => null);
  if (!now) return;
  meter_("m-cpu", "Processor", now.processor, `${Math.round(now.processor * 100)}%`, now.processor > 0.9);
  meter_("m-ram", "Memory", now.memory / 100, `${now.memory}%`, now.memory > 90);
  $("net-down").textContent = `Down ${speed(now.down)}`;
  $("net-up").textContent = `Up ${speed(now.up)}`;
  $("threads").textContent = `${now.cores.length} threads`;
  coresFrom = coreHistory[0] ?? now.cores;
  coreHistory.unshift(now.cores);
  coreHistory.length = Math.min(coreHistory.length, DEPTH);
  coresWay = document.body.classList.contains("lively") ? 0 : 1;
  drawCores();
  drawDrives(now.drives);
}

/* ---------- Today ---------- */

const SHOWN = 5;

async function showPlan() {
  planRows = await invoke("plan").catch(() => null);
  const list = $("plan");
  if (!planRows) return list.replaceChildren(el("li", "empty", "The day plan is not running yet."));
  if (!planRows.length) return list.replaceChildren(el("li", "empty", "Nothing planned. Say \"remind me at 6 to call Sam\"."));
  const rows = planRows.slice(0, SHOWN).map((task) => {
    const row = el("li", [task.done && "done", task.late && "late"].filter(Boolean).join(" "));
    const at = task.at && new Date(task.at);
    const time = !at ? task.due || "No date" : task.group === "today"
      ? (task.late && at.toDateString() !== new Date().toDateString() ? at.toLocaleDateString("en-GB", { day: "numeric", month: "short" }) : task.timed ? task.at.slice(11, 16) : "Today")
      : at.toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short" }) + (task.timed ? `, ${task.at.slice(11, 16)}` : "");
    const button = el("button");
    button.type = "button";
    button.dataset.tip = task.done ? "Press to open it again" : "Press when it is done";
    button.append(el("small", "", task.late ? `${time}, late` : time), el("span", "", task.title));
    button.onclick = async () => {
      await invoke("change_task", { id: task.id, change: task.done ? "open" : "done" }).catch(showProblem);
      showPlan();
    };
    row.append(button);
    return row;
  });
  const more = planRows.length - SHOWN;
  if (more > 0) rows.push(el("li", "empty", `And ${more} more. Say "show my tasks".`));
  list.replaceChildren(...rows);
}

/* ---------- Activity ---------- */

const TOOL_WORDS = { web_search: "Read the web", get_weather: "Checked the weather", list_tasks: "Looked at your plan", open_file: "Opened a file", pc_control: "Controlled this PC", search_documents: "Searched your documents" };
let asked = 0;

/** Write down something that really happened. The list is kept only until Ultron closes. */
function logActivity(what, detail = "", kind = "") {
  const row = el("li", kind);
  row.append(el("small", "", new Date().toLocaleTimeString("en-GB")), el("span", "", what));
  if (detail) row.append(el("em", "", detail));
  $("activity").querySelector(".empty")?.remove();
  $("activity").prepend(row);
  while ($("activity").children.length > 40) $("activity").lastElementChild.remove();
}

function logQuestion(message, spoken) {
  asked += 1;
  $("asked").textContent = `${asked} ${asked === 1 ? "question" : "questions"}`;
  logActivity(spoken ? "Heard you" : "You asked", message, "you-said");
}

function logAnswer(reply, thought) {
  for (const call of reply.tool_calls ?? []) logActivity(TOOL_WORDS[call.tool] ?? `Used ${call.tool.replaceAll("_", " ")}`);
  logActivity(reply.model === "rules" ? "Stopped by a safety rule" : `Answered in ${seconds(thought)}`);
}

/* ---------- Panels ---------- */

const PANELS = { "p-system": "System status", "p-cores": "Processor cores", "p-voice": "Voice assistant", "p-activity": "Activity", "p-today": "Today", "p-recents": "Recents", "p-storage": "Storage" };
const DOCK = { "d-today": ["p-today"], "d-system": ["p-system", "p-cores"], "d-storage": ["p-storage"] };
const isOpen = (id) => localStorage.getItem(`panel-${id}`) !== "off";

/** Open or close one panel. The choice is remembered. */
function setPanel(id, on, now = false) {
  const panel = $(id);
  localStorage.setItem(`panel-${id}`, on ? "on" : "off");
  panel.classList.remove("closing");
  if (on) panel.hidden = false;
  else if (now || panel.hidden || document.body.classList.contains("still")) panel.hidden = true;
  else {
    panel.classList.add("closing");
    setTimeout(() => { if (!isOpen(id)) { panel.hidden = true; panel.classList.remove("closing"); } }, 260);
  }
  for (const [button, ids] of Object.entries(DOCK)) $(button).setAttribute("aria-pressed", ids.some(isOpen));
}

function showPanelList() {
  $("panel-rows").replaceChildren(...Object.entries(PANELS).map(([id, name]) => {
    const row = el("li"), pick = el("div", "pick");
    pick.setAttribute("role", "group");
    pick.setAttribute("aria-label", name);
    choiceButtons(pick, ON_OFF, (now) => { setPanel(id, now === "on"); if (now === "on") readMeters(); showNow(); });
    const showNow = () => { for (const b of pick.children) b.setAttribute("aria-pressed", (b.dataset.key === "on") === isOpen(id)); };
    showNow();
    row.append(el("div", "", name), pick);
    return row;
  }));
}

/** The line in the voice panel moves with the real loudness. */
const waveValues = new Array(48).fill(0);
function drawWave(level) {
  const { c, width, height } = pen($("wave"));
  waveValues.push(level);
  waveValues.shift();
  waveValues.forEach((value, i) => {
    const h = Math.max(1.5, value * height * 0.9), at = i * width / waveValues.length;
    c.fillStyle = value > 0.02 ? HOT : "rgb(255 69 38 / .55)";
    c.fillRect(at, (height - h) / 2, 2, h);
  });
}

function startCockpit() {
  for (const id of Object.keys(PANELS)) {
    setPanel(id, isOpen(id), true);
    $(id).querySelector(".shut").onclick = () => setPanel(id, false);
  }
  for (const [button, ids] of Object.entries(DOCK)) {
    $(button).onclick = () => {
      // If this mode hides the panel, the button brings it back instead of closing it.
      chooseMode();
      const away = ids.every((id) => !$(id).offsetParent) || mode !== "mission";
      topic = "mission";
      chooseMode();
      const on = away || !ids.some(isOpen);
      ids.forEach((id) => setPanel(id, on));
      readMeters();
    };
  }
  drawWave(0);
  showClock();
  setInterval(showClock, 1000);
  readMeters();
  setInterval(readMeters, 2000);
  showPlan();
  showRecents();
  setInterval(showPlan, 30_000);
  setInterval(() => { if (!document.hidden && (state !== "idle" || waveValues.some((v) => v)) && innerWidth >= 1000 && !document.body.classList.contains("still")) drawWave(loudness()); }, 60);
}
