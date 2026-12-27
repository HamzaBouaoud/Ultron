"use strict";
/* Everything around the globe moves too. One function, moveAll, is called after each picture of
   the globe, so the whole window shares one clock and draws nothing extra in between.
   Only position, size and opacity change: the graphics card does that without a new layout. */

const LEVELS = ["full", "calm", "off"];
let motionLevel = "full";

const gaze = { x: 0, y: 0, tx: 0, ty: 0 };     // where the mouse is, from -1 to 1. The cockpit leans that way
const sparks = [];                              // small lights that carry something from one place to another
const IDLE = 26;                                // how many of them exist
let outline = { points: [], lengths: [], total: 0 };
let runners = [], floaters = [], dockIcons = [];
let lookAgain = 0, due = 0, gesture = 12_000, twirl = 0, wasMode = "", wasState = "";

/* ---------- Setting ---------- */

function setMotionLevel(level) {
  motionLevel = LEVELS.includes(level) ? level : "full";
  document.body.classList.toggle("still", motionLevel === "off");
  document.body.classList.toggle("lively", motionLevel === "full");
  showChoice("motion", motionLevel);
  localStorage.setItem("motion", motionLevel);
  if (motionLevel !== "full") layStill();
}

/** Put everything back in its place. */
function layStill() {
  for (const { node } of floaters) node.style.translate = node.style.scale = "";
  for (const icon of dockIcons) icon.style.translate = icon.style.scale = "";
  for (const spark of sparks) { spark.end = 0; spark.node.style.opacity = 0; }
  for (const runner of runners) runner.style.opacity = 0;
  $("frame").style.translate = $("aura").style.opacity = "";
  gaze.x = gaze.y = 0;
}

/* ---------- Lights that travel ---------- */

const middle = (node) => { const r = node.getBoundingClientRect(); return r.width ? [r.left + r.width / 2, r.top + r.height / 2] : null; };
const globe = () => { const { x, y } = place(); return [x * innerWidth, y * innerHeight]; };

/** Send lights from one place to another, on a curve. */
function send(from, to, count = 1, spread = 60, seconds = 0.9) {
  if (motionLevel !== "full" || small || !from || !to) return;
  const now = performance.now();
  for (let i = 0; i < count; i += 1) {
    const spark = sparks.find((s) => s.end < now);
    if (!spark) return;
    const off = () => (Math.random() - 0.5) * spread;
    Object.assign(spark, { from: [from[0] + off(), from[1] + off() * 0.5], to, start: now + i * 45, end: now + i * 45 + seconds * (800 + Math.random() * 400),
      by: [(from[0] + to[0]) / 2 + off() * 4, (from[1] + to[1]) / 2 + off() * 4] });
  }
}

function moveSparks(time) {
  for (const spark of sparks) {
    if (!spark.end) continue;
    const t = (time - spark.start) / (spark.end - spark.start);
    if (t >= 1) { spark.end = 0; spark.node.style.opacity = 0; continue; }
    if (t < 0) continue;
    const e = t * t * (3 - 2 * t), u = 1 - e;
    const at = [0, 1].map((k) => u * u * spark.from[k] + 2 * u * e * spark.by[k] + e * e * spark.to[k]);
    const way = [0, 1].map((k) => 2 * u * (spark.by[k] - spark.from[k]) + 2 * e * (spark.to[k] - spark.by[k]));
    spark.node.style.opacity = Math.sin(t * Math.PI);
    spark.node.style.transform = `translate(${at[0]}px, ${at[1]}px) rotate(${Math.atan2(way[1], way[0])}rad) scaleX(${0.5 + Math.sin(t * Math.PI) * 1.3})`;
  }
}

/** What is happening decides where the lights go. Nothing happens: almost none. */
function feedSparks(time, level) {
  if (time < due) return;
  const core = globe();
  if (state === "listening") {                          // your voice goes in
    if (level > 0.03) send(middle($("p-voice")) ?? [innerWidth / 2, innerHeight], core, 1 + Math.round(level * 3), 160);
    due = time + 130;
  } else if (state === "thinking" || state === "hearing") {          // your words and your files are being worked on
    send([innerWidth * (0.3 + Math.random() * 0.4), innerHeight - 130], core, 1, 120, 1.1);
    due = time + 150;
  } else if (state === "speaking") {                    // the answer comes out
    if (level > 0.05) send(core, middle([...$("log").children].at(-1) ?? $("composer")), 1, 50, 0.8);
    due = time + 190;
  } else due = time + 400;
}

/* ---------- Light that runs around the frame ---------- */

/** cockpit.js gives the outline each time it draws the frame. */
function setOutline(points) {
  const lengths = points.slice(1).map((p, i) => Math.hypot(p[0] - points[i][0], p[1] - points[i][1]));
  outline = { points, lengths, total: lengths.reduce((sum, l) => sum + l, 0) };
}

function onOutline(share) {
  let rest = (((share % 1) + 1) % 1) * outline.total;
  for (let i = 0; i < outline.lengths.length; i += 1) {
    if (rest <= outline.lengths[i]) {
      const [a, b] = [outline.points[i], outline.points[i + 1]], t = rest / outline.lengths[i];
      return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, Math.atan2(b[1] - a[1], b[0] - a[0])];
    }
    rest -= outline.lengths[i];
  }
  return [0, 0, 0];
}

let lap = 0;
function moveRunners(pace, level) {
  if (!outline.total) return;
  lap += pace * ({ thinking: 0.16, hearing: 0.16, listening: 0.09, speaking: 0.07 }[state] ?? 0.035) * (1 + level);
  runners.forEach((runner, i) => {
    const [x, y, angle] = onOutline(lap + i / runners.length);
    runner.style.opacity = mode === "ambient" ? 0.25 : 1;
    runner.style.transform = `translate(${x + gaze.x * 3}px, ${y + gaze.y * 3}px) rotate(${angle}rad)`;
  });
}

/* ---------- One step of everything ---------- */

/** Called by core.js after each picture. `level` is the real loudness, from 0 to 1. */
function moveAll(time, pace, level) {
  if (motionLevel !== "full" || small || $("settings").open) return;
  const soft = Math.min(1, pace * 5), t = time / 1000;
  gaze.x += (gaze.tx - gaze.x) * soft;
  gaze.y += (gaze.ty - gaze.y) * soft;
  if (time > lookAgain) {                // reading the layout is slow, so not for each picture
    lookAgain = time + 500;
    for (const f of floaters) f.shown = mode !== "ambient" && f.node.checkVisibility();
  }
  // Panels float like things in water. Near ones follow the mouse more than far ones.
  for (const { node, depth, phase, swell, centred, shown } of floaters) {
    if (!shown) continue;
    const x = Math.sin(t * 0.55 + phase) * 1.6 - gaze.x * depth, y = Math.cos(t * 0.7 + phase * 1.7) * 2.6 - gaze.y * depth * 0.7;
    node.style.translate = `${centred ? `calc(-50% + ${x.toFixed(2)}px)` : `${x.toFixed(2)}px`} ${y.toFixed(2)}px`;
    if (swell) node.style.scale = (1 + level * swell).toFixed(4);
  }
  $("frame").style.translate = `${gaze.x * 3}px ${gaze.y * 3}px`;
  $("aura").style.opacity = Math.min(1, level * 1.5 + (state === "listening" ? 0.35 : 0) + (state === "thinking" ? 0.22 + 0.16 * Math.sin(t * 4) : 0));
  moveRunners(pace, level);
  feedSparks(time, level);
  moveSparks(time);
  moveCores(pace);
  if (state !== wasState) { if (state === "speaking") send(globe(), middle($("composer")), 10, 200); wasState = state; }
  if (mode !== wasMode) { if (wasMode && mode !== "control" && wasMode !== "control") sweep(); wasMode = mode; }
  // At rest it does something small by itself now and then, like a living thing.
  twirl = Math.max(0, twirl - pace);
  if (state === "idle" && mode !== "ambient" && time > gesture) {
    gesture = time + 9000 + Math.random() * 12_000;
    const open = floaters.filter((f) => f.node.matches(".panel") && f.node.offsetParent);
    const pick = open[Math.floor(Math.random() * open.length)]?.node;
    if (Math.random() < 0.45 || !pick) { twirl = 1.8; rippleCore(0.55); }
    else {
      send(globe(), middle(pick), 6, 90, 1.1);
      setTimeout(() => playAgain(pick, "gleam"), 900);
    }
  }
}

/** The globe turns faster for a moment. */
const extraSpin = () => (motionLevel === "full" ? Math.sin(Math.min(1, twirl / 1.8) * Math.PI) * 3.2 : 0);

/** Start a CSS animation again from its beginning. */
function playAgain(node, name) {
  node.classList.remove(name);
  void node.offsetWidth;
  node.classList.add(name);
  node.addEventListener("animationend", (e) => { if (e.target === node || e.pseudoElement) node.classList.remove(name); }, { once: true });
}
const sweep = () => { if (motionLevel === "full" && !small) playAgain($("sweep"), "run"); };

/* ---------- The mouse ---------- */

function lookAt(x, y) {
  gaze.tx = Math.min(1, Math.max(-1, x / innerWidth * 2 - 1));
  gaze.ty = Math.min(1, Math.max(-1, y / innerHeight * 2 - 1));
  // The buttons at the bottom grow towards the mouse, like a wave.
  if (motionLevel !== "full" || small) return;
  const near = y > innerHeight - 130;
  if (!near && !dockIcons.grown) return;
  dockIcons.grown = near;
  for (const icon of dockIcons) {
    const at = near ? middle(icon.parentElement) : null, close = at ? Math.max(0, 1 - Math.abs(at[0] - x) / 130) : 0;
    icon.style.scale = (1 + close * close * 0.42).toFixed(3);
    icon.style.translate = `0 ${(-close * close * 9).toFixed(1)}px`;
  }
}

/** A ring where you press, and lights that run to the globe. */
function press(event) {
  if (motionLevel !== "full" || small || !event.target.closest("button")) return;
  const ring = el("i", "ring");
  ring.style.left = `${event.clientX}px`;
  ring.style.top = `${event.clientY}px`;
  document.body.append(ring);
  ring.addEventListener("animationend", () => ring.remove());
  setTimeout(() => ring.remove(), 900);
  send([event.clientX, event.clientY], globe(), 3, 20, 0.7);
}

function startMotion() {
  const add = (className, count) => Array.from({ length: count }, () => { const node = el("i", className); node.setAttribute("aria-hidden", "true"); document.body.append(node); return node; });
  sparks.push(...add("spark", IDLE).map((node) => ({ node, start: 0, end: 0 })));
  runners = add("runner", 3);
  dockIcons = [...document.querySelectorAll(".dock i")];
  floaters = [...document.querySelectorAll(".panel")].map((node, i) => ({ node, depth: 4 + (i % 3) * 2, phase: i * 1.9, swell: node.id === "p-voice" ? 0.05 : 0.014 }));
  for (const [id, depth, swell, centred] of [[".clock", 5, 0.02, true], [".line", 4, 0, false], [".hello", 7, 0, true]]) floaters.push({ node: document.querySelector(id), depth, phase: depth, swell, centred });
  addEventListener("pointermove", (e) => lookAt(e.clientX, e.clientY), { passive: true });
  addEventListener("pointerdown", press, { passive: true });
  // Also when the mouse is over your desktop, where this page does not hear it.
  window.__TAURI__.event.listen("mouse", ({ payload: [x, y] }) => lookAt(x / devicePixelRatio, y / devicePixelRatio));
  // Every letter you type sends a light to the globe.
  $("text").addEventListener("input", () => {
    const box = $("text").getBoundingClientRect(), letters = $("text").value.length;
    send([box.left + 10 + Math.min(box.width - 20, (letters * 8.6) % box.width), box.top + 10], globe(), 1, 14, 0.7);
  });
}
