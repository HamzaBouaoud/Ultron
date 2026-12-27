"use strict";
/* The settings window: sections on the left, one row for each setting on the right.
   Every row shows what is really on, and every choice is saved on this PC. */

/* ---------- Choices such as "On  Off" ---------- */

const ON_OFF = { on: "On", off: "Off" };
const CHOICES = {
  "hands-free": [ON_OFF, (now) => setHandsFree(now === "on")],
  mute: [ON_OFF, (now) => setMuted(now === "off")],
  opening: [{ full: "With voice", quiet: "Quiet", off: "Off" }, (now) => setOpening(now)],
  deep: [ON_OFF, async (now) => { $("deep-note").textContent = await setDeep(now === "on"); }],
  cards: [ON_OFF, (now) => setCards(now === "on")],
  adaptive: [ON_OFF, (now) => setAdaptive(now === "on")],
  shade: [{ clear: "Clear", soft: "Soft", dark: "Dark", solid: "Solid" }, (now) => setShade(now)],
  through: [ON_OFF, (now) => setThrough(now === "on")],
  motion: [{ full: "Full", calm: "Calm", off: "Off" }, (now) => setMotionLevel(now)],
  saving: [ON_OFF, (now) => setSaving(now === "on")],
  "phone-away": [ON_OFF, (now) => showPhone(now === "on").catch(showProblem)],
};

/** A row of words. The one that is on is bright. */
function choiceButtons(box, words, pick) {
  box.replaceChildren(...Object.entries(words).map(([key, word]) => {
    const button = el("button", "", word);
    button.type = "button";
    button.dataset.key = key;
    button.onclick = () => pick(key);
    return button;
  }));
}

function showChoice(id, now) {
  for (const button of $(id).children) button.setAttribute("aria-pressed", button.dataset.key === now);
}
const showSwitch = (id, on) => showChoice(id, on ? "on" : "off");

/* ---------- About you ---------- */

const ABOUT = { "you-name": 40, "you-work": 160, "you-city": 60 };
const about = (id) => (localStorage.getItem(id) ?? "").trim().slice(0, ABOUT[id]);

/** What the brain may know about you. It goes with each question, because it remembers nothing itself. */
function aboutYou() {
  const [name, work, city] = Object.keys(ABOUT).map(about);
  const facts = [name && `I address you as "${name}"`, work && `about you: ${work}`, city && `you live in ${city}, so I use it for the weather and local questions when you name no other place`].filter(Boolean);
  return facts.length ? [{ you: "Remember this about me for every answer.", ultron: `I remember: ${facts.join("; ")}.`.slice(0, 390) }] : [];
}
const callYou = () => (about("you-name") ? `, ${about("you-name")}` : "");

/* ---------- Is everything ready? ---------- */

async function showReady() {
  const now = await invoke("status").catch(() => ({}));
  const parts = [["Voice and hearing", "Understands you and speaks.", now.service], ["Brain", "Groq answers your questions.", now.brain], ["Backup brain", "Answers on this PC if Groq cannot.", now.backup]];
  const rows = parts.map(([name, what, ok]) => {
    const row = el("li"), text = el("div", "", name);
    text.append(el("small", "", what));
    row.append(text, el("b", ok ? "good" : "bad", ok ? "Ready" : "Not ready"));
    return row;
  });
  for (const problem of now.problems ?? []) rows.push(el("li", "bad", problem));
  $("ready-rows").replaceChildren(...rows);
}

/* ---------- Keys that work in every program ---------- */

const KEYS = [
  ["talk", "Ctrl+Alt+V", "Talk to me. Press it again when you have finished."],
  ["type", "Ctrl+Alt+Space", "Type to me."],
  ["toggle", "Ctrl+Alt+H", "Open me, or make me the mini orb."],
  ["quiet", "Ctrl+Alt+X", "Close everything and stop speaking."],
  ["yes", "Ctrl+Alt+Y or N", "Say yes or no when I ask for permission."],
  ["stop", "Ctrl+Alt+End", "Emergency stop, until you type \"resume\"."],
];

async function showKeys() {
  const taken = await invoke("taken_keys").catch(() => []);
  $("key-rows").replaceChildren(...KEYS.map(([id, keys, what]) => {
    const row = el("li"), lost = taken.includes(id) || (id === "yes" && taken.includes("no"));
    row.append(el("kbd", "", id === "type" && lost && !taken.includes("type2") ? "Ctrl+Alt+I" : keys), el("span", lost && (id !== "type" || taken.includes("type2")) ? "bad" : "", lost && (id !== "type" || taken.includes("type2")) ? "Another program uses this key." : what));
    return row;
  }));
}

let askedAt = 0;               // when the permission question appeared

/** Rust tells which key was pressed, also while another program is in front. */
async function takeKey(key) {
  if (key === "yes" || key === "no") {
    // Only for a question that you could already read.
    if (!$("ask-permission").open || small || performance.now() - askedAt < 700) return;
    const yes = ["yes", "once"].map((k) => $("permission-choices").querySelector(`[data-key="${k}"]`)).find(Boolean);
    if (key === "no") $("ask-permission").close("deny"); else yes?.click();
    return;
  }
  if (key === "quiet") { closeAll(); stopEverything(); return makeSmall(); }
  if (key === "toggle") return small ? openWindow() : makeSmall();
  if ($("ask-permission").open) return openWindow();
  if (key === "talk" && state !== "idle") return $("mic").click();
  closeAll();
  const was = small;
  await openWindow();
  for (let i = 0; i < 30 && small; i += 1) await new Promise((next) => setTimeout(next, 50));
  if (was) await new Promise((next) => setTimeout(next, 350));          // hands-free of the orb ends first
  if (key === "talk") { if (state === "idle") $("mic").click(); } else $("text").focus();
}
const closeAll = () => document.querySelectorAll("dialog[open]").forEach((d) => d.close());

/* ---------- Performance ---------- */

const STAGES = [
  ["heard", "Hearing", "Whisper turns your voice into text, on this PC."],
  ["thought", "Thinking", "Document search, tools and the language model together."],
  ["voice", "Voice", "Until the first sound arrives from Fish Audio."],
  ["total", "You wait", "From the end of your recording to the first sound. Only for spoken questions."],
];
let times = [];
try { times = JSON.parse(localStorage.getItem("times")) ?? []; } catch { /* start again */ }

/** Keep only the measured seconds and who answered, never your words. */
function keepTimes(reply, { heard, thought, voice }) {
  const by = { command: "This PC, without AI", rules: "Safety rule", web: "Groq, web search" }[reply.model] ?? (reply.used_backup ? "Backup brain, this PC" : "Groq");
  const total = heard !== undefined && voice !== undefined ? heard + thought + voice : undefined;
  times = [...times, { at: Date.now(), by, heard, thought, voice, total }].slice(-50);
  localStorage.setItem("times", JSON.stringify(times));
}

function showTimes() {
  const average = (key) => {
    // Plain commands need no thinking, so they would make the brain look faster than it is.
    const all = times.filter((t) => typeof t[key] === "number" && (key !== "thought" || !["This PC, without AI", "Safety rule"].includes(t.by))).map((t) => t[key]);
    return all.length ? { value: all.reduce((sum, v) => sum + v, 0) / all.length, count: all.length } : null;
  };
  const found = STAGES.map(([key]) => average(key)), most = Math.max(0.1, ...found.map((f) => f?.value ?? 0));
  $("stage-rows").replaceChildren(...STAGES.map(([, name, what], i) => {
    const row = el("li"), text = el("div", "", name), bar = el("i", "share");
    text.append(el("small", "", what), bar);
    bar.style.width = `${(found[i]?.value ?? 0) / most * 100}%`;
    row.append(text, el("span", "", found[i] ? `${seconds(found[i].value)} (${found[i].count})` : "Not measured yet"));
    return row;
  }));
  const who = Object.entries(Object.groupBy(times, (t) => t.by)).map(([by, list]) => [by, list.length]).sort((a, b) => b[1] - a[1]);
  $("who-rows").replaceChildren(...(who.length ? who : [["No answers yet", ""]]).map(([by, count]) => { const row = el("li"); row.append(el("div", "", by), el("span", "", String(count))); return row; }));
  $("time-rows").replaceChildren(...times.slice(-8).reverse().map((t) => {
    const row = el("li"), text = el("div", "", new Date(t.at).toLocaleTimeString("en-GB"));
    text.append(el("small", "", t.by));
    row.append(text, el("span", "", STAGES.slice(0, 3).filter(([key]) => typeof t[key] === "number").map(([key, name]) => `${name} ${seconds(t[key])}`).join(", ")));
    return row;
  }));
  $("clear-times").hidden = !times.length;
}

/* ---------- Hints ---------- */

/** Ultron draws its own hints. The ones of Windows are separate windows, which do not go well
    with a see-through window. */
function startHints() {
  const hint = el("div");
  hint.id = "hint";
  hint.setAttribute("aria-hidden", "true");
  document.body.append(hint);
  let wait = 0;
  const hide = () => { clearTimeout(wait); hint.classList.remove("on"); };
  document.addEventListener("pointerover", (event) => {
    hide();
    const node = event.target.closest?.("[data-tip]");
    if (!node?.dataset.tip || small || node.closest("dialog")) return;
    wait = setTimeout(() => {
      if (!node.isConnected || small) return;
      const at = node.getBoundingClientRect(), half = 130;
      hint.textContent = node.dataset.tip;
      hint.style.left = `${Math.min(innerWidth - half - 16, Math.max(half + 16, at.left + at.width / 2))}px`;
      const below = at.top < innerHeight / 2;
      hint.classList.toggle("below", below);
      hint.style.top = `${below ? at.bottom + 10 : at.top - 10}px`;
      hint.classList.add("on");
    }, 600);
  });
  document.addEventListener("pointerdown", hide);
  document.documentElement.addEventListener("pointerleave", hide);
}

/* ---------- The window ---------- */

const FILL = {
  start: () => Promise.all([showReady(), showKeys()]),
  panels: () => showPanelList(),
  files: () => showPermissions(),
  abilities: () => showSkills(),
  speed: () => showTimes(),
  phone: () => showPhone(),
  history: () => showHistory(),
  actions: () => showRecord(),
};
let page = "start";

function openSettings(name = page) {
  page = name;
  for (const button of $("sections").children) {
    const here = button.dataset.page === name;
    if (here) button.setAttribute("aria-current", "page"); else button.removeAttribute("aria-current");
    if (here) $("sections").style.setProperty("--at", `${button.offsetTop}px`);
  }
  document.querySelectorAll(".sheet").forEach((sheet) => { sheet.hidden = sheet.id !== `s-${name}`; });
  if (!$("settings").open) { $("settings").showModal(); followCore(); sendParts(); }
  $("sections").style.setProperty("--at", `${$("sections").querySelector("[aria-current]").offsetTop}px`);
  $("sheets").scrollTop = 0;
  Promise.resolve(FILL[name]?.()).catch((problem) => { $("settings").close(); showProblem(problem); });
}

function startSettings() {
  startHints();
  for (const [id, [words, pick]] of Object.entries(CHOICES)) choiceButtons($(id), words, pick);
  for (const button of $("sections").children) button.onclick = () => openSettings(button.dataset.page);
  for (const id of Object.keys(ABOUT)) {
    $(id).value = about(id);
    $(id).maxLength = ABOUT[id];
    $(id).oninput = () => localStorage.setItem(id, $(id).value);
  }
  $("controls").onclick = () => openSettings();
  $("permissions").onclick = () => openSettings("files");
  $("history").onclick = $("all-chats").onclick = () => openSettings("history");
  $("panels").onclick = () => openSettings("panels");
  $("settings").addEventListener("close", () => { followCore(); sendParts(); });
  $("close-settings").onclick = () => $("settings").close();
  $("settings").onclick = (event) => { if (event.target === $("settings")) $("settings").close(); };      // a click on the orb
  $("clear-times").onclick = () => { times = []; localStorage.removeItem("times"); showTimes(); };
  showSwitch("hands-free", false);          // app.js switches it on if you chose that before
  showSwitch("mute", true);
  showSwitch("saving", saving());
  window.__TAURI__.event.listen("key", ({ payload }) => takeKey(payload));
}
