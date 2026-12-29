"use strict";
/* The screen follows what is happening. Only one mode is active at a time:
   mission (start and briefing), conversation, knowledge (a card), research (web pages),
   execution (acting on this PC), focus (one task), control (a settings window is open)
   and ambient (nobody needs anything: only the clock and a small, slow core). */

const MODE_NAMES = { mission: "Mission", conversation: "Conversation", knowledge: "Knowledge", research: "Research",
  execution: "Execution", focus: "Focus", control: "Control Center", ambient: "Ambient" };
const REST = 90_000;                 // ambient after this long without any use
let adaptive = localStorage.getItem("adaptive") !== "off";
let mode = "mission";
let topic = "mission";               // what the last answer was about
let acting = 0;                      // actions running on this PC
let used = performance.now();        // last key, mouse move or word
let focus = null;                    // { title, end, minutes, card }
let webCards = localStorage.getItem("cards") !== "off";
let deepWanted = false;              // advanced reasoning is switched on

function wake() { used = performance.now(); if (mode === "ambient") chooseMode(); }

function chooseMode() {
  if (state !== "idle") used = performance.now();
  const resting = performance.now() - used > REST && !focus && !handsFreeTalk();
  const next = small ? "ambient" : !adaptive ? "mission"
    : acting || $("ask-permission").open ? "execution"
    : document.querySelector("dialog[open]") ? "control"
    : resting ? "ambient"
    : focus && state === "idle" ? "focus"
    : ["thinking", "listening", "hearing"].includes(state) ? "conversation"
    : topic;
  if (next === mode && document.body.dataset.mode === next) return;
  mode = next;
  document.body.dataset.mode = next;
  showMode();
  followCore();
  if (next === "mission") readMeters();
}
const showMode = () => { $("mode-chip").textContent = MODE_NAMES[mode] + (deepWanted ? ", advanced" : ""); };
const handsFreeTalk = () => state !== "idle" || Boolean(playing);

function setAdaptive(on) {
  adaptive = on;
  localStorage.setItem("adaptive", on ? "on" : "off");
  document.body.classList.toggle("fixed", !on);
  showSwitch("adaptive", on);
  chooseMode();
}

/* ---------- The mini orb ---------- */

let small = false;
let lentEars = false;                // hands-free was switched on only for the orb

/** The window becomes a small orb in the corner. It listens for "Hey Ultron", like hands-free. */
async function makeSmall() {
  if (small || $("ask-permission").open) return;       // a question to you must stay visible
  await invoke("mini_orb", { on: true }).catch(showProblem);
}

/** Open the window again. After "Hey Ultron" the microphone stays on, because you are talking. */
async function openWindow(called = false) {
  if (called) lentEars = false;
  await invoke("mini_orb", { on: false }).catch(showProblem);
}

/** Rust says when the window changed, also if you minimized it from the taskbar. */
async function becameSmall(on) {
  if (small === on) return;
  small = on;
  document.body.classList.toggle("mini", on);
  if (on) {
    document.querySelectorAll("dialog[open]").forEach((d) => d.close());
    if (!handsFree) { await setHandsFree(true); lentEars = handsFree; }
  } else {
    if (lentEars && state === "idle") await setHandsFree(false);
    lentEars = false;
    assembleCore();
    document.body.classList.add("unfolding");
    setTimeout(() => document.body.classList.remove("unfolding"), 900);
  }
  used = performance.now();
  chooseMode();
  followCore();
}

/** Click opens it, dragging moves it. */
function startOrb() {
  const orb = $("mini-orb");
  let from = null;
  orb.onpointerdown = (e) => { from = e.button ? null : [e.screenX, e.screenY]; };
  orb.onpointermove = (e) => {
    if (!from || Math.hypot(e.screenX - from[0], e.screenY - from[1]) < 5) return;
    from = null;
    window.__TAURI__.window.getCurrentWindow().startDragging();
  };
  orb.onclick = (e) => { if (from || !e.detail) openWindow(); from = null; };       // detail 0: opened with the keyboard
}

/* ---------- Clicks for the desktop ---------- */

let throughOn = localStorage.getItem("through") !== "off";
let lastParts = "";

/** Tell Rust where my parts are. Between them, clicks reach the desktop or the program behind me. */
function sendParts() {
  let parts = null;
  if (throughOn && !small && $("settings").open && !document.querySelector("dialog[open]:not(#settings)")) {
    const box = $("settings").getBoundingClientRect(), { x, y } = place();
    parts = [[box.left, box.top, box.right, box.bottom], [x * innerWidth - 85, y * innerHeight - 85, x * innerWidth + 85, y * innerHeight + 85]].map((part) => part.map((v) => v * devicePixelRatio));
  } else if (throughOn && !small && !document.querySelector("dialog[open]")) {
    const edge = 12, w = innerWidth, h = innerHeight, log = $("log").getBoundingClientRect();
    parts = [[0, 0, w, edge], [0, h - edge, w, h], [0, 0, edge, h], [w - edge, 0, w, h]];       // to change the size
    const boxes = new Map();             // each part of the window is asked only once
    const open = (box) => { if (!boxes.has(box)) boxes.set(box, getComputedStyle(box).pointerEvents !== "none"); return boxes.get(box); };
    const add = (node, space = 0, inside = null) => {
      const r = node.getBoundingClientRect();
      if (!r.width || (inside && (r.bottom < inside.top || r.top > inside.bottom))) return;
      const top = Math.max(r.top - space, inside ? inside.top : 0), bottom = Math.min(r.bottom + space, inside ? inside.bottom : h);
      if (bottom > top) parts.push([r.left - space, top, r.right + space, bottom]);
    };
    document.querySelectorAll(".panel, .dock, .line, .tries button, .attached, .clock, h1, #mic, #mic-label").forEach((node) => {
      if (open(node.closest(".side, .dock, #composer, header") ?? node) && node.checkVisibility({ visibilityProperty: true }) && (!node.matches("h1, .clock") || open(node))) add(node, 4);
    });
    if (mode !== "ambient") [...$("log").children].forEach((node) => add(node, 6, log));
    // In steps of 12, because the panels float and this should not change all the time.
    parts = parts.map(([l, t, r, b]) => [Math.floor(l / 12), Math.floor(t / 12), Math.ceil(r / 12), Math.ceil(b / 12)].map((v) => v * 12 * devicePixelRatio));
  }
  const now = JSON.stringify(parts);
  if (now === lastParts) return;
  lastParts = now;
  invoke("click_parts", { parts }).catch(() => {});
}

/* ---------- Background ---------- */

const SHADES = { clear: ["Clear", 0.5], soft: ["Soft", 0.66], dark: ["Dark", 0.86], solid: ["Solid", 1] };

function setShade(name) {
  if (!Object.hasOwn(SHADES, name)) name = "clear";
  localStorage.setItem("shade", name);
  document.documentElement.style.setProperty("--shade", SHADES[name][1]);
  showChoice("shade", name);
}

/* ---------- Advanced reasoning ---------- */

/** Ask for the large model with long thinking. The screen says "advanced" only if it is really on. */
async function setDeep(on) {
  let now;
  try { now = await invoke("reasoning", { on }); } catch (problem) { now = { on: false, reason: String(problem) }; }
  deepWanted = now.on;
  showMode();
  showSwitch("deep", now.on);
  if (!on) return "Standard mode. I answer quickly again.";
  return now.on
    ? "Advanced mode is on. I use the large model and let it think longer, so answers can take a few seconds more."
    : `I stay in standard mode, because ${now.reason || "the large model is not available"}.`;
}

/** After an answer: say what was really used, and go back to standard if the large model cannot be used. */
async function checkDeep(facts) {
  if (!deepWanted) return;
  const now = await invoke("reasoning", { on: null }).catch(() => null);
  if (now?.last.deep) return addFact(facts, "Advanced reasoning");
  addFact(facts, "Standard answer, advanced was not available", "backup");
  if (!now || now.reason) await setDeep(false);
}

/* ---------- Briefing ---------- */

const PART_OF_DAY = [[5, "Good evening"], [12, "Good morning"], [18, "Good afternoon"], [24, "Good evening"]];

/** Only what is really known now: the date, the plan and what does not work. */
async function briefing() {
  const now = new Date(), [tasks, health] = await Promise.all([invoke("plan").catch(() => null), invoke("status").catch(() => ({}))]);
  const open = (tasks ?? []).filter((t) => !t.done), late = open.filter((t) => t.late);
  const today = open.filter((t) => !t.late && t.at && new Date(t.at).toDateString() === now.toDateString());
  const parts = [`${PART_OF_DAY.find(([until]) => now.getHours() < until)[1]}${callYou()}. It is ${now.toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long" })}.`];
  if (!tasks) parts.push("I cannot read your plan yet.");
  else if (!today.length && !late.length) parts.push(open.length ? "Nothing is planned for today." : "Your plan is empty.");
  if (late.length) parts.push(`${late.length === 1 ? "One task is" : `${late.length} tasks are`} late: ${late.slice(0, 2).map((t) => t.title).join(", and ")}.`);
  if (today.length) parts.push(`Today: ${today.slice(0, 3).map((t) => (t.timed ? `${t.title} at ${t.at.slice(11, 16)}` : t.title)).join(", then ")}${today.length > 3 ? `, and ${today.length - 3} more` : ""}.`);
  const broken = [!health.service && "the voice service", !health.brain && "the brain"].filter(Boolean), problems = health.problems ?? [];
  if (broken.length) parts.push(`${broken.join(" and ")} ${broken.length > 1 ? "are" : "is"} not ready.`.replace(/^./, (c) => c.toUpperCase()));
  else if (problems.length) parts.push(`One problem: ${problems[0]}.`);
  else parts.push("All systems are ready.");
  return { answer: parts.join(" "), tasks: [...late, ...today] };
}

/* ---------- Focus ---------- */

function startFocus(title, minutes) {
  endFocus();
  const card = el("section", "card focus"), bar = el("progress"), left = el("b");
  bar.max = minutes * 60;
  const stop = el("button", "replay", "End focus");
  stop.type = "button";
  stop.onclick = () => endFocus();
  card.append(el("h3", "", title || "Focus"), left, bar, stop);
  focus = { title, end: Date.now() + minutes * 60_000, card, left, bar };
  tickFocus();
  return card;
}

function endFocus() {
  if (!focus) return false;
  focus.left.textContent = "Ended";
  focus.card.querySelector("button").remove();
  focus = null;
  topic = "conversation";
  chooseMode();
  return true;
}

function tickFocus() {
  if (!focus) return;
  const left = Math.max(0, Math.round((focus.end - Date.now()) / 1000));
  focus.left.textContent = `${Math.floor(left / 60)}:${String(left % 60).padStart(2, "0")}`;
  focus.bar.value = focus.bar.max - left;
  if (left || state !== "idle") return;
  const { title } = focus;
  endFocus();
  tell(title ? `Your focus time for ${title} is over.` : "Your focus time is over.");
}

/** Say something that nobody asked for just now. */
async function tell(text, card) {
  turn += 1;
  const box = el("article", "ultron");
  box.append(el("p", "", text));
  if (card) box.append(card);
  show(box);
  if (muted || !(await audioReady())) return;
  await speakAnswer({ text }, turn, () => {});
}

/** Can Ultron be heard? Right after the start, sound needs a moment. */
async function audioReady() {
  openAudio();
  await Promise.race([audio.resume(), new Promise((next) => setTimeout(next, 1500))]);
  return audio.state === "running";
}

/* ---------- Commands for the screen ---------- */

const WHOLE = (words) => new RegExp(`^(?:(?:hey|ok|okay|please|ultron)[\\s,]+)*(?:${words})[\\s.!?]*$`, "i");
const DEEP_ON = WHOLE("(?:(?:activate|enable|switch to|switch on|turn on|go to|use|start)\\s+)?(?:the\\s+)?(?:advanced (?:mode|reasoning))");
const DEEP_OFF = WHOLE("(?:(?:activate|switch to|go back to|back to|go to|use)\\s+)?(?:the\\s+)?(?:standard|normal) (?:mode|reasoning)|(?:turn|switch) off (?:the )?advanced (?:mode|reasoning)|(?:end|stop|leave) advanced mode");
const BRIEF = WHOLE("good (?:morning|afternoon|evening)|(?:give me (?:a|my|the) )?(?:daily |morning )?briefing|brief me|mission(?: mode)?");
const FOCUS_ON = /^(?:(?:hey|ok|okay|please|ultron)[\s,]+)*(?:start (?:a )?focus(?: mode| time| session)?|focus(?: mode| time)?)(?:\s+on\s+(.{2,80}?))?(?:\s+for\s+(\d{1,3})\s*(?:minutes?|mins?))?[\s.!?]*$/i;
const FOCUS_OFF = WHOLE("(?:end|stop|leave) (?:the )?focus(?: mode| time| session)?");
const SHRINK = WHOLE("minimi[sz]e(?: yourself| the window)?|(?:go )?mini(?: mode| orb)?|(?:become|show) the (?:mini )?orb|hide yourself");
const REST_NOW = WHOLE("(?:ambient|sleep|rest) mode|go to sleep|rest now");

/** Commands about this window need no AI. Returns nothing if it is not one. */
async function screenCommand(message) {
  if (DEEP_ON.test(message)) return { answer: await setDeep(true) };
  if (DEEP_OFF.test(message)) return { answer: await setDeep(false) };
  if (BRIEF.test(message)) {
    const { answer, tasks } = await briefing();
    assembleCore();                    // the largest movement is only for the briefing
    return { answer, cards: tasks.length ? [makeCard("timeline", { tasks })] : [], topic: "mission" };
  }
  if (FOCUS_OFF.test(message)) return { answer: endFocus() ? "Focus has ended." : "Focus is not running." };
  const found = message.match(FOCUS_ON);
  if (found) {
    const minutes = Math.min(180, Math.max(1, Number(found[2] ?? 25)));
    return { answer: `Focus${found[1] ? ` on ${found[1]}` : ""} for ${minutes} ${minutes === 1 ? "minute" : "minutes"}. I stay quiet, except for your reminders.`, cards: [startFocus(found[1] ?? "", minutes)], topic: "focus" };
  }
  if (SHRINK.test(message)) { setTimeout(makeSmall, 1800); return { answer: "Say Hey Ultron when you need me." }; }
  if (REST_NOW.test(message)) { setTimeout(() => { used = -REST; }, 2500); return { answer: "I am resting. Point at the globe or call me." }; }
  return null;
}

/* ---------- Opening ---------- */

const OPENINGS = ["full", "quiet", "off"];
let opening = OPENINGS.includes(localStorage.getItem("opening")) ? localStorage.getItem("opening") : "full";

/** About 2 seconds: the lines fly together to the globe, the panels arrive, then the greeting.
    Everything can be used from the first moment, and any key or click skips the pictures. */
async function openUp() {
  const body = document.body, still = body.classList.contains("still") || opening === "off";
  let skip = still;
  const skipIt = () => { skip = true; };
  addEventListener("keydown", skipIt, { once: true });
  addEventListener("pointerdown", skipIt, { once: true });
  body.classList.toggle("opening", !still);
  const readiness = showReadiness();        // the real services answer while the pictures run
  const began = performance.now();
  await new Promise((done) => (function step() {
    const passed = skip ? Infinity : performance.now() - began;
    if (passed > 1300) body.classList.remove("opening");
    if (passed < 1900) requestAnimationFrame(step); else done();
  })());
  body.classList.remove("opening");
  await readiness;
  if (!body.classList.contains("quiet")) return;       // you already started a conversation
  const { answer } = await briefing();
  $("greeting").textContent = answer;
  $("greeting").hidden = false;
  document.body.classList.add("greeting");           // it stands where the suggestions are, so they wait
  setTimeout(hideGreeting, 15_000);
  if (opening === "full" && !muted && await audioReady() && state === "idle" && body.classList.contains("quiet")) {
    turn += 1;
    speakAnswer({ text: answer }, turn, () => {});
  }
}

function hideGreeting() {
  $("greeting").hidden = true;
  document.body.classList.remove("greeting");
}

/** One mark per part. It lights up only when that part has answered. */
async function showReadiness() {
  const names = { service: "Voice", brain: "Brain", backup: "Backup brain" }, marks = {};
  $("ready").replaceChildren(...Object.entries(names).map(([key, name]) => (marks[key] = el("li", "", name))));
  for (let i = 0; i < 130; i += 1) {         // the brain needs up to a minute when it was off
    const now = await invoke("status").catch(() => ({}));
    for (const key of Object.keys(names)) marks[key].classList.toggle("yes", Boolean(now[key]));
    if (now.service && now.brain) break;
    await new Promise((next) => setTimeout(next, 700));
  }
  setTimeout(() => { $("ready").replaceChildren(); }, 4000);
}

function setThrough(on) {
  throughOn = on;
  localStorage.setItem("through", on ? "on" : "off");
  showSwitch("through", on);
  sendParts();
}
function setCards(on) {
  webCards = on;
  localStorage.setItem("cards", on ? "on" : "off");
  showSwitch("cards", on);
}
function setOpening(name) {
  opening = name;
  localStorage.setItem("opening", name);
  showChoice("opening", name);
}

function startModes() {
  for (const kind of ["pointermove", "pointerdown", "keydown", "wheel"]) addEventListener(kind, wake, { passive: true });
  invoke("reasoning", { on: false }).catch(() => {});          // each start begins in standard mode
  startOrb();
  setShade(localStorage.getItem("shade"));
  showSwitch("through", throughOn);
  setInterval(sendParts, 300);
  showSwitch("deep", false);
  showSwitch("cards", webCards);
  showChoice("opening", opening);
  setAdaptive(adaptive);
  setInterval(() => { chooseMode(); tickFocus(); }, 500);
  openUp();
}
