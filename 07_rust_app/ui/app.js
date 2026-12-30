"use strict";
const { invoke } = window.__TAURI__.core;
const $ = (id) => document.getElementById(id);

const STATES = {
  idle: "Ready", listening: "Listening", hearing: "Writing down what I heard",
  thinking: "Thinking", speaking: "Speaking",
};
const MIC = { listening: "Stop and send", hearing: "Cancel", thinking: "Cancel", speaking: "Stop talking", idle: "Speak" };

let state = "idle";
let turn = 0;            // grows with every question, so late replies are ignored
let session = newSessionId();
let attached = null;     // { kind, name, once, image_id | text, shortened, preview }
let muted = false;
let audio = null;        // AudioContext, made at the first click
let meter = null;        // measures loudness for the orb
let playing = null;      // the answer being spoken, see startVoice
let spokenAnswers = 0;
const RATE = 44100;      // samples per second from the voice service
const LONGEST_WAIT = 2500;   // the text never waits longer than this for the voice

function newSessionId() { return crypto.randomUUID(); }

function setState(next) {
  state = next;
  document.body.dataset.state = next;
  $("state").textContent = next === "idle" && handsFree ? "Say \"Hey Ultron\"" : STATES[next];
  $("mic-label").textContent = MIC[next];
  $("send").disabled = next === "hearing" || next === "thinking" || next === "listening";
  $("voice-state").textContent = $("state").textContent;
  $("d-talk").querySelector("span").textContent = { idle: "Talk", listening: "Send" }[next] ?? "Cancel";
  showMic();
  if (["listening", "hearing", "thinking"].includes(next)) hideGreeting();
  if (next === "listening") writeAlong();
  if (next === "idle" || next === "speaking") dropLive();
}

function showMic() {
  $("mic-chip").textContent = !mic ? "Microphone closed" : state === "listening" ? "Listening to you" : "Waiting for \"Hey Ultron\"";
  $("mic-chip").classList.toggle("live", Boolean(mic));
  $("voice-hint").textContent = handsFree ? "Say \"Hey Ultron\", or press the core" : "Press the core or Talk";
}

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;   // never HTML, so answers cannot run code
  return node;
}

/** Show the newest words, but never scroll past the beginning of an answer. */
function follow() {
  const log = $("log"), last = log.lastElementChild;
  const bottom = log.scrollHeight - log.clientHeight;
  log.scrollTop = last ? Math.min(bottom, last.offsetTop - 34) : bottom;
}

function show(node) {
  document.body.classList.remove("quiet");
  hideGreeting();
  followCore();
  if (node.matches(".you")) [...$("log").children].forEach((old) => old.classList.add("past"));
  $("log").append(node);
  follow();
  return node;
}

function showProblem(message, retry) {
  logActivity("Problem", String(message), "bad");
  const box = el("div", "problem");
  box.setAttribute("role", "alert");
  box.append(el("span", "", String(message)));
  if (retry) {
    const button = el("button", "", "Try again");
    button.onclick = () => { box.remove(); retry(); };
    box.append(button);
  }
  show(box);
}

/* ---------- Sound ---------- */

function openAudio() {
  if (!audio) {
    audio = new AudioContext({ sampleRate: RATE });
    meter = audio.createAnalyser();
    meter.fftSize = 512;
  }
  audio.resume();
}

function loudness() {
  const source = { speaking: meter, listening: mic?.meter }[state];
  if (!source) return 0;
  const wave = new Float32Array(source.fftSize);
  source.getFloatTimeDomainData(wave);
  return Math.min(1, Math.sqrt(wave.reduce((sum, v) => sum + v * v, 0) / wave.length) * 5);
}

function stopTalking() {
  const voice = playing;
  playing = null;
  audio?.resume();
  if (voice) { voice.out.disconnect(); voice.finish(); invoke("hush", { id: voice.id }); }
}

/** Plays pieces of sound right after each other, and keeps them for Replay. */
function startVoice(text, onFirst) {
  openAudio();
  speakingText = text;
  const out = audio.createGain();
  out.connect(meter);
  out.connect(audio.destination);
  const voice = { id: ++spokenAnswers, out, pieces: [] };
  const stopped = new Promise((done) => { voice.finish = done; });
  let next = 0, last = null;
  voice.add = (samples) => {                      // 16-bit samples
    if (playing !== voice || !samples.length) return;
    voice.pieces.push(samples);
    const buffer = audio.createBuffer(1, samples.length, RATE);
    buffer.getChannelData(0).set(Float32Array.from(samples, (v) => v / 32768));
    const source = audio.createBufferSource();
    source.buffer = buffer;
    source.connect(out);
    if (!last) { onFirst(); setState("speaking"); }
    next = Math.max(next, audio.currentTime + 0.08);       // a little spare time for the next piece
    source.start(next);
    next += samples.length / RATE;
    last = source;
  };
  /** Wait until `made` (all sound has arrived) and the last piece was heard, or until stopped. */
  voice.end = async (made) => {
    const ended = made.then(async () => {
      if (last && playing === voice && next > audio.currentTime) await new Promise((done) => { last.onended = done; });
      return playing === voice;
    });
    ended.catch(() => {});
    try {
      return await Promise.race([ended, stopped]);
    } finally {
      if (playing === voice) playing = null;
    }
  };
  playing = voice;
  return voice;
}

/** Say an answer while its sound is still being made. */
async function say(answer, onFirst) {
  const voice = startVoice(answer.text, onFirst);
  let odd = new Uint8Array(0);
  const sound = new window.__TAURI__.core.Channel();
  sound.onmessage = (data) => {
    // A sample is two bytes, and a piece can end in the middle of one.
    const bytes = new Uint8Array(odd.length + data.byteLength);
    bytes.set(odd);
    bytes.set(new Uint8Array(data), odd.length);
    const count = bytes.length >> 1;
    odd = bytes.slice(count * 2);
    voice.add(new Int16Array(bytes.buffer, 0, count));
  };
  const made = invoke("speak", { id: voice.id, text: answer.text, sound })
    .then(() => new Promise((done) => setTimeout(done, 30)));     // the last piece may still be on its way
  if (await voice.end(made)) keepSound(answer, voice.pieces);
}

const KEPT_SOUNDS = 10;
const withSound = [];

function keepSound(answer, pieces) {
  answer.pieces = pieces;
  withSound.push(answer);
  if (withSound.length > KEPT_SOUNDS) delete withSound.shift().pieces;      // it can be made again
}

async function replay(answer) {
  stopEverything();
  const mine = turn;
  try {
    if (answer.pieces) {
      const voice = startVoice(answer.text, () => {});
      answer.pieces.forEach(voice.add);
      await voice.end(Promise.resolve());
    } else await say(answer, () => {});
  } catch (problem) {
    if (mine === turn) showProblem(problem);
  }
  if (mine === turn) setState("idle");
}

function replayButton(answer) {
  const button = el("button", "replay", "Replay");
  button.type = "button";
  button.onclick = () => replay(answer);
  return button;
}

function copyButton(text) {
  const button = el("button", "replay", "Copy");
  button.type = "button";
  button.onclick = async () => {
    await navigator.clipboard.writeText(text);
    button.textContent = "Copied";
    setTimeout(() => { button.textContent = "Copy"; }, 1500);
  };
  return button;
}

/* ---------- Listening ---------- */

// Pieces of sound go to the local service, which answers with an event:
// wake ("Hey Ultron"), speech (you interrupt), end (you stopped) or nothing (silence).

let mic = null;          // { stream, sound, meter, waiting }
let take = 0;            // changes when a question is cancelled, so late events are ignored
let how = "button";      // what started this question: button, wake or speech
let handsFree = false;
let speakingText = "";
let exchanges = [];      // this conversation: { you, ultron, mode }
let chatId = null;       // its file in the history
let earlier = [];        // messages of a reopened conversation, which n8n no longer remembers

async function openMic() {
  if (mic) return true;
  let stream;
  try {
    // Echo cancellation removes Ultron's own voice from what the microphone hears.
    stream = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 },
    });
  } catch (problem) {
    showProblem(problem.name === "NotFoundError"
      ? "I cannot find a microphone. Connect one, or type your message."
      : "I am not allowed to use the microphone. Allow it in Windows Settings, under Privacy and security, Microphone. You can also type.");
    return false;
  }
  if (mic) { stream.getTracks().forEach((t) => t.stop()); return true; }
  const sound = new AudioContext({ sampleRate: 16000 });
  await sound.audioWorklet.addModule("ear.js");
  const ear = new AudioWorkletNode(sound, "ear", { numberOfOutputs: 0 });
  const micMeter = sound.createAnalyser();
  micMeter.fftSize = 512;
  const input = sound.createMediaStreamSource(stream);
  input.connect(micMeter);
  input.connect(ear);
  sound.resume();
  const mine = mic = { stream, sound, meter: micMeter, waiting: [], busy: false };
  ear.port.onmessage = ({ data }) => { mine.waiting.push(data); sendSound(mine); };
  stream.getTracks()[0].onended = () => {
    if (mic !== mine) return;
    closeMic();
    setHandsFree(false);
    if (state === "listening") stopEverything();
    showProblem("The microphone was disconnected.");
  };
  return true;
}

function closeMic() {
  if (!mic) return;
  mic.stream.getTracks().forEach((t) => { t.onended = null; t.stop(); });
  mic.sound.close();
  mic = null;
  showMic();
}

/** What the service should listen for right now, or null to throw the sound away. */
function listeningFor() {
  if (state === "listening") return "command";
  if (!handsFree || document.querySelector("dialog[open]")) return null;
  return { idle: "wake", speaking: "talking" }[state] ?? null;
}

async function sendSound(from) {
  if (from.busy || from !== mic) return;
  from.busy = true;
  try {
    while (from === mic && from.waiting.length) {
      const pieces = from.waiting.splice(0);
      const mode = listeningFor();
      if (!mode) continue;
      const now = take;
      const bytes = new Uint8Array(await new Blob(pieces).arrayBuffer());
      const event = await invoke("hear", bytes, { headers: { mode, take: `${session}-${now}` } });
      if (event && now === take && mode === listeningFor()) onSound(event);
    }
  } catch (problem) {
    // The service stopped. Say so once, not ten times a second.
    from.waiting.length = 0;
    if (state === "listening") stopEverything();
    if (handsFree) setHandsFree(false);
    closeMic();
    showProblem(problem);
  } finally {
    from.busy = false;
  }
}

function onSound(event) {
  if (event === "wake") {
    how = "wake";
    if (small) openWindow(true);
    openAudio();
    chime();
    setState("listening");
  } else if (event === "speech") {
    how = "speech";
    audio.suspend();                         // pause; we may have heard only an echo
    setState("listening");
  } else if (event === "end") understand();
  else if (event === "nothing") {
    if (how === "speech") return goOnTalking();
    const pressed = how === "button";
    stopEverything();
    if (pressed) showProblem("I did not hear any words. Move closer to the microphone and try again.", listen);
  }
}

let live = null;         // the bubble with the words that are being spoken
let writing = false;

/** Shows your words while you speak. The final text replaces them when you stop. */
async function writeAlong() {
  if (writing) return;
  writing = true;
  try {
    while (state === "listening") {
      const now = take;
      const text = await invoke("words", { how, speaking: speakingText });
      if (state === "listening" && now === take && text) showLive(text);
      await new Promise((next) => setTimeout(next, 200));
    }
  } catch { /* The final text still comes, and a broken service is reported there. */ }
  writing = false;
}

function showLive(text) {
  if (!live) {
    live = el("div", "you live");
    live.setAttribute("aria-hidden", "true");      // screen readers get only the final text
    live.append(el("small", "", "I hear"), el("p"));
    show(live);
  }
  // Keep the words that did not change, so only new ones light up.
  const line = live.querySelector("p"), words = text.split(/\s+/);
  let same = 0;
  while (same < words.length && line.children[same]?.textContent === `${words[same]} `) same += 1;
  while (line.children.length > same) line.lastChild.remove();
  line.append(...words.slice(same).map((word) => el("span", "", `${word} `)));
  follow();
}

function dropLive() {
  if (!live) return;
  live.remove();
  live = null;
  if (!$("log").children.length) document.body.classList.add("quiet");
  followCore();
}

function goOnTalking() {
  audio.resume();
  setState("speaking");
}

/** The button: start listening now, without the wake word. */
async function listen() {
  stopEverything();
  const mine = take;
  openAudio();
  if (!await openMic() || mine !== take) return;
  how = "button";
  setState("listening");
}

const STOP = /^(?:(?:please|okay|ok|hey|ultron)[\s,.!]*)*(?:stop(?: it| talking| please)?|wait|enough|(?:be )?quiet|shut up|cancel|never ?mind|thank you|thanks)[\s,.!]*$/i;

async function understand() {
  const mine = take;
  const started = how;
  setState("hearing");
  if (!handsFree) closeMic();
  try {
    const heard = await invoke("heard", { how: started, speaking: speakingText });
    if (mine !== take) return;
    if (heard.ignore) {
      if (started === "speech") goOnTalking();
      else setState("idle");
      return;
    }
    if (!heard.text) {
      setState("idle");
      showProblem("I did not hear any words. Move closer to the microphone and try again.", listen);
      return;
    }
    if (started !== "button" && STOP.test(heard.text)) return stopEverything();
    take += 1;
    await askUltron(heard.text, { heard: heard.stt_seconds, noise: heard.noise });
  } catch (problem) {
    if (mine !== take) return;
    stopEverything();
    showProblem(problem, listen);
  }
}

function stopEverything() {
  turn += 1;
  take += 1;
  stopTalking();
  setState("idle");
  if (!handsFree) closeMic();
}

async function setHandsFree(on) {
  if (on && !await openMic()) on = false;
  handsFree = on;
  if (!on && state !== "listening") closeMic();
  showSwitch("hands-free", on);
  localStorage.setItem("hands-free", on ? "on" : "off");
  setState(state);
}

/** Two short rising notes: "I am listening". */
function chime() {
  if (muted) return;
  for (const [pitch, at] of [[220, 0], [330, 0.09]]) {
    const note = audio.createOscillator(), volume = audio.createGain(), start = audio.currentTime + at;
    note.type = "triangle";
    note.frequency.value = pitch;
    volume.gain.setValueAtTime(0, start);
    volume.gain.linearRampToValueAtTime(0.12, start + 0.015);
    volume.gain.exponentialRampToValueAtTime(0.001, start + 0.22);
    note.connect(volume).connect(audio.destination);
    note.start(start);
    note.stop(start + 0.25);
  }
}

/* ---------- Asking ---------- */

async function askUltron(message, { heard, noise = false, again = false } = {}) {
  turn += 1;
  stopTalking();
  const mine = turn;
  const item = attached;
  const mode = "online";         // Groq first; the workflow moves to the model on this PC if it must
  if (!again) { showQuestion(message, heard !== undefined, item); logQuestion(message, heard !== undefined); }
  const looked = item || again || !webCards ? null : invoke("visual", { question: message }).catch(() => null);       // runs beside the answer
  setState("thinking");
  const started = performance.now();
  let reply;
  try {
    const known = await factsFor(looked);
    const own = !item && !again && await screenCommand(message);
    if (mine !== turn) return;
    reply = (own && { model: "command", tool_calls: [], ...own }) || (!item && !again && await doOnThisPc(message, mine)) || await invoke("ask", {
      message, session, mode,
      imageId: item?.image_id ?? null,
      earlier: [...aboutYou(), ...earlier.slice(known ? -8 : -9), ...(known ? [known] : [])],
      skills: await invoke("skills").catch(() => []),
      last: exchanges.length ? `User: ${exchanges.at(-1).you.slice(0, 250)} Ultron: ${exchanges.at(-1).ultron.slice(0, 400)}` : "",
      file: item?.text ? { name: item.name, text: item.text, shortened: item.shortened } : null,
    });
  } catch (problem) {
    if (mine !== turn) return;
    setState("idle");
    if (String(problem).includes("no longer have that image")) attach(null);
    showProblem(problem, () => askUltron(message, { again: true }));
    return;
  }
  if (mine !== turn) return;
  if (item?.once && attached === item) attach(null);
  remember(message, reply, mode);
  if (["command", "web"].includes(reply.model)) earlier = [...earlier, { you: message, ultron: reply.answer }].slice(-10);     // the brain did not see this
  showPlan();
  const thought = (performance.now() - started) / 1000;

  // Hold the text back for a moment, so that it appears together with the voice.
  let begin;
  const begun = new Promise((done) => { begin = done; });
  const here = session;
  const { words, blocks } = splitCode(reply.answer);
  reply.answer = words;
  const answer = { text: words };
  const cards = [...(reply.cards ?? []), ...blocks.map((block) => makeCard("code", block)).filter(Boolean)];
  const more = reply.cards ? Promise.resolve([]) : cardsFor(message, reply, looked).catch(() => []);
  const spoken = speakAnswer(answer, mine, begin);
  const delay = await Promise.race([begun, new Promise((done) => setTimeout(done, LONGEST_WAIT))]);
  if (here !== session) return;
  const facts = showAnswer(reply, heard, thought);
  logAnswer(reply, thought);
  keepTimes(reply, { heard, thought, voice: delay });
  if (noise) addFact(facts, "Noise removed");
  if (delay !== undefined) addFact(facts, `Voice ${seconds(delay)}`);
  facts.append(copyButton(answer.text), replayButton(answer));
  addCards(facts, cards);
  topic = reply.topic ?? (reply.model === "web" || (reply.tool_calls ?? []).some((c) => c.tool === "web_search") ? "research" : cards.length ? "knowledge" : "conversation");
  more.then((found) => {
    if (here !== session || !found.length) return;
    addCards(facts, found);
    if (delay !== undefined) found.forEach((card) => lightAlong(card, answer.text));
    if (mine === turn && topic === "conversation") topic = "knowledge";
    chooseMode();
  });
  if (!["command", "web", "rules"].includes(reply.model)) checkDeep(facts);
  if (mine !== turn) return;

  const wanted = (reply.tool_calls ?? []).find((c) => c.tool === "open_file");
  if (wanted && !again) {
    const ready = await getWantedFile(wanted.input?.name || "that file");
    if (ready && mine === turn) return askUltron(message, { again: true });
  }
  const wish = (reply.tool_calls ?? []).find((c) => c.tool === "pc_control");
  if (wish && mine === turn) await doSuggested(wish.input ?? {});
  await spoken;
}

/** Cards stand between the words and the small facts. */
function addCards(facts, cards) {
  facts.before(...cards);
  if (cards.length) follow();
}

/* ---------- Doing things on this PC ---------- */

/** Plain commands and the day plan need no AI. Returns nothing if the brain should answer. */
async function doOnThisPc(message, mine) {
  const quick = await invoke("quick", { message, talk: talkSoFar() });
  if (!quick || mine !== turn) return null;
  if (quick.upgrade) return { answer: await learn(quick.upgrade, mine), model: "command", tool_calls: [] };
  let answer = quick.answer;
  const made = [];
  if (!answer) {
    const said = [], states = quick.steps.map((step) => ({ title: step.title, state: "planned" }));
    let shown = null;
    const showSteps = (i, now) => {
      states[i].state = now;
      const card = makeCard("steps", { steps: states });
      if (!card) return;
      if (shown) shown.replaceWith(card); else show(card);
      shown = card;
    };
    acting += 1;
    chooseMode();
    try { for (const [i, step] of quick.steps.entries()) {
      showSteps(i, step.ask ? "waiting" : "working");
      const allowed = !step.ask || await askPermission({
        title: `${step.title}?`, path: step.detail,
        note: "Work you have not saved could be lost. The program may still ask you to save.",
        choices: [["yes", "Allow"], ["deny", "Deny"]],
      }) === "yes";
      if (mine !== turn) break;
      if (allowed) showSteps(i, "working");
      const result = await invoke("act", { id: step.id, allowed }).catch((why) => ({ said: String(why), broken: true }));
      showSteps(i, !allowed ? "refused" : result.broken ? "failed" : "done");
      if (allowed && !result.broken) rippleCore(0.9);
      logActivity(!allowed ? "You refused" : result.broken ? "Failed" : "Done", step.title, allowed && !result.broken ? "" : "bad");
      said.push(result.said);
      if (result.file !== undefined) made.push(result.file);
    } } finally { setTimeout(() => { acting -= 1; chooseMode(); }, 1500); }
    answer = said.join(" ");
  }
  return { answer, model: "command", tool_calls: [], made };
}

const talkSoFar = () => exchanges.slice(-6).map((e) => `User: ${e.you}\nUltron: ${e.ultron}`).join("\n").slice(-6000);

/** Buttons for a file that was just written. */
function fileButtons(file) {
  const row = el("div", "facts");
  for (const [label, folder] of [["Open", false], ["Show in folder", true]]) {
    const button = el("button", "replay", label);
    button.onclick = () => invoke("show_made", { file, folder }).catch(showProblem);
    row.append(button);
  }
  return row;
}

/* ---------- Learning new abilities ---------- */

async function learn(wish, mine) {
  $("state").textContent = $("voice-state").textContent = "Building a new ability";
  let draft;
  try {
    draft = await invoke("build_skill", { wish });
  } catch (problem) {
    return String(problem);
  }
  if (mine !== turn) return "";
  const sites = draft.sites.length ? `It reads pages from ${draft.sites.join(", ")}.` : "It does not use the internet.";
  const choice = await askPermission({
    title: `Learn "${draft.name.replaceAll("_", " ")}"?`,
    path: `${draft.example}\n→ ${draft.test}`,
    note: `${draft.description} ${sites} It cannot see your files, keys or conversations. Above is my own test: check that it is right.`,
    code: draft.code,
    choices: [["yes", "Allow"], ["deny", "Deny"]],
  });
  const allowed = choice === "yes";
  try {
    await invoke("install_skill", { draft: draft.draft, name: draft.name, allowed });
  } catch (problem) {
    return String(problem);
  }
  return allowed ? `I have learned it. Try: ${draft.example}` : "Understood. I did not keep it.";
}

async function showSkills() {
  const skills = await invoke("skills");
  $("skill-rows").replaceChildren(...(skills.length ? skills.map((s) => {
    const row = el("li"), what = el("div", "", s.name.replaceAll("_", " "));
    what.append(el("small", "", `${s.description}${s.sites.length ? ` Reads ${s.sites.join(", ")}.` : ""}`));
    const remove = el("button", "", "Remove");
    remove.onclick = () => sure(remove, async () => { await invoke("remove_skill", { name: s.name }); await showSkills(); });
    row.append(what, remove);
    return row;
  }) : [el("li", "", "Nothing yet.")]));
}

/** The language model suggested an action, so the user always decides. */
async function doSuggested({ action = "", target = "" }) {
  try {
    const step = await invoke("suggest", { action, target, talk: talkSoFar() });
    const choice = await askPermission({
      title: `${step.title}?`, path: step.detail,
      note: "I suggest this from our conversation. Nothing happens unless you allow it.",
      choices: [["yes", "Allow"], ["deny", "Deny"]],
    });
    const waiting = show(el("p", "notice", choice === "yes" ? "Working on it" : ""));
    const result = await invoke("act", { id: step.id, allowed: choice === "yes" }).catch((why) => ({ said: String(why) }));
    waiting.textContent = result.said;
    if (result.file !== undefined) show(fileButtons(result.file));
  } catch (problem) {
    showProblem(problem);
  }
}

function setStopped(on) {
  document.body.classList.toggle("stopped", on);
  $("stop").querySelector("span").textContent = on ? "Resume" : "Stop";
}

async function showRecord() {
  const { rows } = await invoke("list_actions");
  const words = { done: "Done", failed: "Did not work", denied: "You said no", started: "Not finished" };
  $("actions").replaceChildren(...(rows.length ? rows.map((r) => {
    const row = el("li"), what = el("div", "", r.action);
    what.append(el("small", "", `${when(r.time)}, asked by ${r.who}`));
    row.append(what, el("span", r.result === "done" ? "" : "backup", words[r.result] ?? r.result));
    return row;
  }) : [el("li", "", "I have not done anything on this PC yet.")]));
}

/* ---------- Reminders ---------- */

const reminders = [];              // waiting until nobody is talking
const seenReminders = new Set();

function takeReminders(due) {
  for (const task of due) {
    const key = `${task.id} ${task.at}`;
    if (seenReminders.has(key)) continue;
    seenReminders.add(key);
    reminders.push(task);
  }
  nextReminder();
}

async function nextReminder() {
  if (!reminders.length || state !== "idle" || document.querySelector("dialog[open]")) return;
  const task = reminders.shift();
  const box = el("article", "ultron reminder");
  const text = task.late ? `You asked me to remind you at ${task.at.slice(11, 16)}: ${task.title}.` : `Reminder: ${task.title}.`;
  const row = el("div", "facts");
  for (const [label, change] of [["Done", "done"], ["Again in 10 minutes", "later"]]) {
    const button = el("button", "replay", label);
    button.onclick = async () => {
      await invoke("change_task", { id: task.id, change }).catch(showProblem);
      row.replaceChildren(el("span", "", change === "done" ? "Done" : "I will remind you again in 10 minutes"));
      showPlan();
    };
    row.append(button);
  }
  box.append(el("p", "", text), row);
  show(box);
  await invoke("change_task", { id: task.id, change: "told" }).catch(showProblem);
  showPlan();
  turn += 1;
  openAudio();
  if (!muted) chime();
  await speakAnswer({ text }, turn, () => {});
  nextReminder();
}

/** `begin` is called with the waiting time when the voice starts, or with nothing if it does not. */
async function speakAnswer(answer, mine, begin) {
  if (muted) { begin(); return setState("idle"); }
  const started = performance.now();
  try {
    await say(answer, () => begin((performance.now() - started) / 1000));
  } catch (problem) {
    begin();
    if (mine === turn) showProblem(problem);
  }
  begin();
  if (mine === turn) setState("idle");
}

const seconds = (s) => `${s.toFixed(1)} s`;
const addFact = (list, text, className) => list.append(el("span", className, text));

function showQuestion(message, spoken, item) {
  dropLive();
  const box = el("div", "you");
  box.append(el("small", "", spoken ? "I heard" : "You"), el("p", "", message));
  if (item?.preview) {
    const picture = el("img");
    picture.src = item.preview;
    picture.alt = item.name;
    box.append(picture);
  } else if (item) box.append(el("small", "", `With ${item.name}`));
  show(box);
}

function showAnswer(reply, heard, thought) {
  const box = el("article", "ultron");
  const words = el("p");
  box.append(words);
  reveal(words, reply.answer);
  const facts = el("div", "facts");
  const from = { rules: "Safety rule", command: "Done on this PC", web: "From the web, read just now" }[reply.model];
  if (from) addFact(facts, from);
  if (heard !== undefined) addFact(facts, `Heard ${seconds(heard)}`);
  addFact(facts, `Thought ${seconds(thought)}`);
  box.append(facts);
  for (const file of reply.made ?? []) box.append(fileButtons(file));
  if (reply.handoff) box.append(offerNote(reply.handoff));
  const web = (reply.tool_calls ?? []).filter((c) => c.tool === "web_search").flatMap((c) => [c.output].flat()[0]?.sources ?? []);
  if (web.length) box.append(webSources(web));
  if (reply.sources?.length) {
    box.append(fold(`Sources (${reply.sources.length})`, reply.sources.flatMap((s) =>
      [el("h3", "", `${s.document}: ${s.section}`), el("p", "", s.text)])));
  }
  if (reply.tool_calls?.length) {
    box.append(fold(`Tools used (${reply.tool_calls.length})`, reply.tool_calls.flatMap((c) =>
      [el("h3", "", c.tool), el("pre", "", `Input: ${pretty(c.input)}\nResult: ${pretty(c.output)}`)])));
  }
  show(box);
  return facts;
}

/** The pages behind an answer from the web. A page opens only when the user presses it. */
function webSources(pages) {
  const box = el("div", "pages");
  for (const page of pages) {
    const card = el("button", "page");
    card.dataset.tip = page.url;
    card.append(el("small", "", page.read ? page.site : `${page.site}, found but not opened`), el("span", "", page.title));
    card.onclick = () => invoke("open_link", { name: page.site, url: page.url }).catch(showProblem);
    box.append(card);
  }
  // The picture is loaded later, so the answer does not wait for it.
  (async () => {
    for (const page of pages.filter((p) => p.read).slice(0, 2)) {
      const { image_id: id } = await invoke("page_picture", { url: page.url }).catch(() => ({}));
      if (!id) continue;
      const picture = el("img");
      picture.src = URL.createObjectURL(new Blob([await invoke("image", { imageId: id })], { type: "image/jpeg" }));
      picture.alt = `Picture from ${page.site}`;
      const figure = el("figure");
      figure.append(picture, el("figcaption", "", `Picture: ${page.site}`));
      box.prepend(figure);
      picture.onload = () => { follow(); };
      return;
    }
  })().catch(() => {});
  return box;
}

/** Letters settle into place, like a signal being decoded. */
function reveal(node, text) {
  node.setAttribute("aria-busy", "true");       // screen readers wait for the full text
  if (document.body.classList.contains("still")) { node.textContent = text; node.removeAttribute("aria-busy"); return; }
  const signs = "/\\|<>=+-_01";
  const started = performance.now();
  const speed = Math.max(70, text.length / 2.2);        // letters per second, at most 2.2 s in all
  (function tick(time) {
    const done = Math.floor((time - started) / 1000 * speed);
    const rest = [...text.slice(done, done + 7)].map((c) => c === " " ? c : signs[Math.random() * signs.length | 0]).join("");
    node.replaceChildren(text.slice(0, Math.max(0, done)));
    if (done >= text.length) { node.textContent = text; node.removeAttribute("aria-busy"); follow(); return; }
    node.append(el("i", "", rest));
    follow();
    requestAnimationFrame(tick);
  })(started);
}

const pretty = (value) => typeof value === "string" ? value : JSON.stringify(value, null, 1);

function fold(title, content) {
  const details = el("details");
  const inside = el("div");
  inside.append(...content);
  details.append(el("summary", "", title), inside);
  return details;
}

/* ---------- Handing over to a person ---------- */

function offerNote(reason) {
  const button = el("button", "offer", "Save a handoff note");
  const talk = exchanges.slice(-10).map(({ you, ultron }) => ({ you, ultron }));       // the conversation up to this offer
  button.onclick = async () => {
    button.disabled = true;
    button.textContent = "Writing the note";
    try {
      const { note, path } = await invoke("save_note", { reason, exchanges: talk });
      $("note-text").textContent = note;
      $("note-path").textContent = path;
      $("copy-note").textContent = "Copy the note";
      $("note").showModal();
      button.textContent = "Note saved";
    } catch (problem) {
      button.disabled = false;
      button.textContent = "Save a handoff note";
      showProblem(problem);
    }
  };
  return button;
}

/* ---------- History ---------- */

const saving = () => localStorage.getItem("history") !== "off";

function remember(message, reply, mode) {
  // A safety rule without a handoff means a card number or password: never keep that.
  const secret = reply.model === "rules" && !reply.handoff;
  exchanges.push({ you: secret ? "(Private details, not saved)" : message, ultron: reply.answer, mode });
  if (!saving()) return;
  chatId ??= session;
  const first = exchanges[0].you;
  const title = first.length > 80 ? `${first.slice(0, 79)}…` : first;
  invoke("save_chat", { id: chatId, chat: { title, exchanges } }).then(showRecents, showProblem);
}

const when = (time) => new Date(time).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" });

/** The last conversations, always one press away. */
async function showRecents() {
  const chats = (await invoke("list_chats").catch(() => [])).slice(0, 7);
  $("recents").replaceChildren(...(chats.length ? chats.map((chat) => {
    const row = el("li"), open = el("button", "", chat.title);
    open.type = "button";
    open.dataset.tip = `${chat.title}\n${when(chat.updated)}`;
    if (chat.id === chatId) open.setAttribute("aria-current", "true");
    open.onclick = () => openChat(chat.id);
    row.append(open);
    return row;
  }) : [el("li", "empty", "Your conversations appear here.")]));
}

async function showHistory() {
  const chats = await invoke("list_chats");
  const rows = chats.map((chat) => {
    const row = el("li");
    const open = el("button", "open");
    const count = `${chat.count} ${chat.count === 1 ? "question" : "questions"}`;
    open.append(el("span", "", chat.title), el("small", "", `${when(chat.updated)}, ${count}`));
    open.onclick = () => openChat(chat.id);
    const remove = el("button", "", "Delete");
    remove.setAttribute("aria-label", `Delete ${chat.title}`);
    remove.onclick = () => sure(remove, async () => { await forget(chat.id); await showHistory(); });
    row.append(open, remove);
    return row;
  });
  $("chats").replaceChildren(...(rows.length ? rows : [el("li", "", "Nothing is saved yet.")]));
  $("delete-all").hidden = !rows.length;
  $("delete-all").textContent = "Delete all";
  $("delete-all").onclick = () => sure($("delete-all"), async () => {
    for (const chat of chats) await forget(chat.id);
    await showHistory();
  });
}

/** Deleting cannot be undone, so it takes a second press. */
function sure(button, act) {
  if (button.dataset.sure) return act().catch((problem) => { $("settings").close(); showProblem(problem); });
  button.dataset.sure = "yes";
  const before = button.textContent;
  button.textContent = "Press again to delete";
  setTimeout(() => { delete button.dataset.sure; button.textContent = before; }, 3000);
}

async function forget(id) {
  await invoke("delete_chat", { id });
  if (id === chatId) { chatId = null; exchanges = []; }     // later questions start a new entry
  showRecents();
}

async function openChat(id) {
  let chat;
  try {
    chat = await invoke("open_chat", { id });
  } catch (problem) {
    $("settings").close();
    return showProblem(problem);
  }
  $("settings").close();
  newSession();
  chatId = id;
  exchanges = chat.exchanges;
  // Messages from the old Local mode were promised to stay here, so they are not sent.
  earlier = exchanges.filter((e) => e.mode !== "local").slice(-10).map(({ you, ultron }) => ({ you, ultron }));
  for (const e of exchanges) {
    showQuestion(e.you);
    const box = el("article", "ultron");
    const facts = el("div", "facts");
    facts.append(copyButton(e.ultron), replayButton({ text: e.ultron }));
    box.append(el("p", "", e.ultron), facts);
    show(box);
  }
  showRecents();
}

/* ---------- Files and permission ---------- */

/** Show the permission window and return the key of the button that was pressed. */
function askPermission({ title, path = "", note, code = "", choices }) {
  const dialog = $("ask-permission");
  $("permission-title").textContent = title;
  $("permission-path").textContent = path;
  $("permission-path").hidden = !path;
  $("permission-note").textContent = note;
  $("permission-more").hidden = !code;
  $("permission-more").open = false;
  $("permission-more").querySelector("pre").textContent = code;
  $("permission-choices").replaceChildren(...choices.map(([key, label]) => {
    const button = el("button", "", label);
    button.dataset.key = key;
    button.onclick = () => dialog.close(key);
    return button;
  }));
  dialog.returnValue = "deny";
  dialog.showModal();
  askedAt = performance.now();
  dialog.querySelector(".choices button:last-child").focus();   // Deny is the safe default
  return new Promise((done) => {
    dialog.onclose = () => done(dialog.returnValue || "deny");
  });
}

async function allow(item) {
  if (item.allowed) return "session";
  const folder = item.kind === "folder";
  const where = "What I read is sent to Groq with your question.";
  const choices = [["session", "Allow for this session"], ["deny", "Deny"]];
  if (!folder) choices.unshift(["once", "Allow once"]);
  const decision = await askPermission({
    title: folder ? `Let Ultron read files in "${item.name}"?` : `Let Ultron read "${item.name}"?`,
    path: item.path,
    note: folder ? `This includes the folders inside it. I can only read, never change files. ${where}`
                 : `I can only read it, never change it. ${where}`,
    choices,
  });
  await invoke("decide", { id: item.id, decision });
  return decision;
}

/** Ask, read and attach one item. True if it is now attached. */
async function takeItem(item) {
  const decision = await allow(item);
  if (decision === "deny" || item.kind === "folder") return false;
  const data = await invoke("read_item", { id: item.id });
  const ready = { ...data, kind: item.kind, once: decision === "once" };
  if (data.image_id) {
    const picture = await invoke("image", { imageId: data.image_id });
    ready.preview = URL.createObjectURL(new Blob([picture], { type: "image/jpeg" }));
  }
  attach(ready);
  return true;
}

async function choose(kind) {
  try {
    const item = await invoke("choose", { kind });
    return item ? await takeItem(item) : false;
  } catch (problem) {
    showProblem(problem);
    return false;
  }
}

/** Ultron asked for a file by name: look in allowed folders first, then ask the user. */
async function getWantedFile(name) {
  try {
    let found = await invoke("find", { name });
    if (!found.length) {
      const next = await askPermission({
        title: `Ultron wants to read "${name}"`,
        note: "I have no permission for a file with that name. Choose the file, or allow the folder it is in.",
        choices: [["file", "Choose the file"], ["folder", "Allow a folder"], ["deny", "Deny"]],
      });
      if (next === "file") return choose("file");
      if (next !== "folder") return false;
      await choose("folder");
      found = await invoke("find", { name });
      if (!found.length) {
        showProblem(`I have no allowed file called "${name}".`);
        return false;
      }
    }
    if (found.length === 1) return await takeItem(found[0]);
    const pick = await askPermission({
      title: `Which "${name}" do you mean?`,
      note: "These files are in a folder you allowed.",
      choices: [...found.map((f) => [String(f.id), f.name]), ["deny", "None of these"]],
    });
    const item = found.find((f) => String(f.id) === pick);
    return item ? await takeItem(item) : false;
  } catch (problem) {
    showProblem(problem);
    return false;
  }
}

function attach(item) {
  attached = item;
  const bar = $("attached");
  bar.hidden = !item;
  if (!item) return bar.replaceChildren();
  const remove = el("button", "", "Remove");
  remove.type = "button";
  remove.onclick = () => attach(null);
  const length = item.shortened ? "first part only" : "";
  const until = item.once ? "for one question" : "until you remove it";
  bar.replaceChildren(el("span", "", [item.name, length, until].filter(Boolean).join(", ")), remove);
}

async function showPermissions() {
  const paths = await invoke("permissions");
  const rows = paths.map((path) => {
    const row = el("li");
    const button = el("button", "", "Remove");
    button.onclick = async () => {
      await invoke("revoke", { path });
      attach(null);           // forget anything already read
      showPermissions();
    };
    row.append(el("span", "", path), button);
    return row;
  });
  $("allowed").replaceChildren(...(rows.length ? rows : [el("li", "", "Nothing is allowed right now.")]));
}

/* ---------- Is everything running? ---------- */

async function checkHealth() {
  const now = await invoke("status").catch(() => ({}));
  const off = [["service", "Voice"], ["brain", "Brain"]].filter(([key]) => !now[key]).map(([, name]) => `${name} is off`);
  const wrong = [...off, ...(now.problems ?? [])], fine = !wrong.length;
  $("link-chip").textContent = wrong[0] ?? "All systems ready";
  $("link-chip").dataset.tip = wrong.join("\n");
  $("link-chip").classList.toggle("bad", !fine);
}

/* ---------- The core ---------- */

/** Tells the core (core.js) how to look right now. */
function mood(time) {
  const asking = document.querySelector("dialog[open]:not(#settings)");
  const thinking = state === "thinking" || state === "hearing";
  const level = loudness();
  const { x, y, zoom } = place(), behind = document.body.classList.contains("face");
  return {
    x, y: behind ? y * 0.92 : y, zoom: behind ? Math.min(zoom * 0.36, 0.1) : zoom,       // only its glow, behind the head
    busy: state !== "idle" && !behind,
    still: document.body.classList.contains("still"),
    open: asking ? 0 : { idle: 0.10, listening: 0.95, hearing: 0.35, thinking: 0.30, speaking: 0.45 + level * 0.5 }[state],
    resting: mode === "ambient",
    shape: deepWanted ? 1 : 0,
    level: thinking ? 0.18 + 0.14 * Math.sin(time / 210) : level,
    heat: asking ? 0 : state === "idle" ? 0.25 : 1,
    spin: asking ? 0.2 : thinking ? 1.7 : (state === "idle" ? 0.45 : 0.75) + extraSpin(),
  };
}

/* ---------- The face ---------- */

let faceOn = localStorage.getItem("face") !== "off";
let faceReady = false, faceUntil = 0;

/** Tells the face (face.js) whether to show, and what the mouth does. */
function talkingFace(time) {
  if (state === "speaking") faceUntil = time + 450;           // stay a moment after the last word
  const on = faceReady && faceOn && !small && !$("settings").open && time < faceUntil;
  document.body.classList.toggle("face", on);
  const mouth = on && state === "speaking" && meter ? mouthShape(meter) : { open: 0, wide: 0, round: 0 };
  return { on, still: document.body.classList.contains("still"), mouth };
}

function setFace(on) {
  faceOn = on;
  showSwitch("face-on", on);
  localStorage.setItem("face", on ? "on" : "off");
}

async function loadFace() {
  setFace(faceOn);
  try {
    faceReady = await startFace($("face"), await invoke("face"), talkingFace);
  } catch (problem) { console.warn("No face:", problem); }      // the globe stays
  if (!faceReady) $("face-note").textContent = "Needs a 3D head (.glb) in the storage folder. Until then you see the globe.";
}

/** Large in the middle at first, then small above the conversation. */
function place() {
  const quiet = document.body.classList.contains("quiet");
  const wide = innerWidth / innerHeight;
  if (small) return { x: 0.5, y: 0.5, zoom: 0.5 };
  if ($("settings").open) {          // in the space below the settings
    const bottom = $("settings").offsetTop + $("settings").offsetHeight, space = Math.min(210, innerHeight - bottom);
    return { x: 0.5, y: (bottom + space / 2) / innerHeight, zoom: space * 0.58 / innerHeight };
  }
  if (mode === "ambient") return { x: 0.5, y: 0.47, zoom: Math.min(0.13, 0.2 * wide) };
  return quiet ? { x: 0.5, y: 0.37, zoom: Math.min(0.31, 0.28 * wide) } : { x: 0.5, y: 0.205, zoom: Math.min(0.10, 0.17 * wide) };
}

/** Keep the invisible round button on top of the core. */
function followCore() {
  const { x, y, zoom } = place();
  const style = document.documentElement.style;
  style.setProperty("--x", `${x * innerWidth}px`);
  style.setProperty("--y", `${y * innerHeight}px`);
  style.setProperty("--r", `${zoom * innerHeight * 0.64}px`);
  style.setProperty("--d", `${zoom * innerHeight * 1.12}px`);
  style.setProperty("--ceiling", `${innerHeight * (y + zoom * 0.62) + 26}px`);
  drawFrame();
}

/* ---------- Buttons ---------- */

$("mic").onclick = $("d-talk").onclick = () => {
  if (state === "listening") understand();
  else if (state === "idle") listen();
  else stopEverything();
};
$("composer").onsubmit = (event) => {
  event.preventDefault();
  const message = $("text").value.trim();
  if (!message || $("send").disabled) return;
  $("text").value = "";
  grow();
  askUltron(message);
};
$("text").onkeydown = (event) => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    $("composer").requestSubmit();
  }
};
function grow() {
  $("text").style.height = "auto";
  $("text").style.height = `${$("text").scrollHeight + 2}px`;
}
$("text").oninput = grow;
document.querySelectorAll("#tries button").forEach((b) => { b.onclick = () => askUltron(b.textContent); });
$("add-file").onclick = () => choose("file");
$("add-image").onclick = () => choose("image");
$("close-note").onclick = () => $("note").close();
$("copy-note").onclick = async () => {
  await navigator.clipboard.writeText($("note-text").textContent);
  $("copy-note").textContent = "Copied";
};
$("add-folder").onclick = async () => { await choose("folder"); showPermissions(); };
function setMuted(on) {
  muted = on;
  showSwitch("mute", !on);
  if (muted) { stopTalking(); if (state === "speaking") setState("idle"); }
}
function setSaving(on) {
  localStorage.setItem("history", on ? "on" : "off");
  showSwitch("saving", on);
}
$("d-type").onclick = () => $("text").focus();
$("minimise").onclick = makeSmall;
$("quit").onclick = () => invoke("quit");
$("stop").onclick = async () => {
  if (!document.body.classList.contains("stopped")) return invoke("emergency_stop");
  await invoke("quick", { message: "resume", talk: "" });
};
startSettings();
// Motion is part of this app's look, so it has its own switch, remembered on this PC.
startMotion();
setMotionLevel(localStorage.getItem("motion") ?? (matchMedia("(prefers-reduced-motion: reduce)").matches ? "off" : "full"));
window.onresize = () => { followCore(); if (!small) readMeters(); };
$("new").onclick = $("new-chat").onclick = newSession;
function newSession() {
  stopEverything();
  session = newSessionId();
  exchanges = [];
  chatId = null;
  earlier = [];
  attach(null);
  [...$("log").children].forEach((node) => node.id !== "welcome" && node.remove());
  document.body.classList.add("quiet");
  topic = "mission";
  followCore();
  showRecents();
}
document.addEventListener("keydown", (event) => {
  if (event.key !== "Escape" || document.querySelector("dialog[open]")) return;
  if (state !== "idle") stopEverything(); else makeSmall();       // out of the way at once
});

setState("idle");
if (localStorage.getItem("hands-free") === "on") setHandsFree(true);
checkHealth();
setInterval(checkHealth, 10_000);
followCore();
startCockpit();
const { listen: onEvent } = window.__TAURI__.event;
onEvent("stopped", () => { setStopped(true); if (handsFree) setHandsFree(false); stopEverything(); });
onEvent("mini", ({ payload }) => becameSmall(payload));
onEvent("resumed", () => setStopped(false));
onEvent("reminders", ({ payload }) => takeReminders(payload));
setInterval(nextReminder, 1000);        // one that had to wait for a quiet moment
startModes();
startCore($("orb"), mood);
loadFace();
