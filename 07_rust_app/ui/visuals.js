"use strict";
/* Cards that go with a spoken answer. Each kind has a fixed form. Data that does not fit its
   form is not shown, and everything is written as plain text, so no answer can run code. */

const text_ = (max) => (v) => typeof v === "string" && v.length <= max;
const maybe = (test) => (v) => v === null || v === undefined || test(v);
const number_ = (v) => typeof v === "number" && Number.isFinite(v);
const list_ = (test, max) => (v) => Array.isArray(v) && v.length <= max && v.every(test);
const form = (fields) => (v) => v !== null && typeof v === "object" && Object.entries(fields).every(([name, test]) => test(v[name]));

const FACT = form({ label: text_(40), value: text_(140), number: maybe(number_) });
const SUBJECT = form({
  kind: (v) => ["person", "place", "thing"].includes(v), title: text_(200), note: text_(160), text: text_(500),
  facts: list_(FACT, 14), picture: text_(700), picture_page: text_(700),
  place: maybe(form({ lat: number_, lon: number_, zoom: number_ })), source: form({ name: text_(80), url: (v) => /^https:\/\/[^\s]+$/.test(v) }),
});
const DAY = form({ sky: text_(60), min_c: number_, max_c: number_ });
const FORMS = {
  subject: form({ cards: (v) => list_(SUBJECT, 1)(v) && v.length === 1 }),
  comparison: form({ cards: (v) => list_(SUBJECT, 2)(v) && v.length === 2 }),
  weather: form({ city: text_(100), country: text_(100), now: form({ temperature_c: number_, sky: text_(60), wind_kmh: number_ }), today: DAY, tomorrow: DAY }),
  timeline: form({ tasks: list_(form({ title: text_(300), done: (v) => typeof v === "boolean" || v === undefined || v === null }), 60) }),
  steps: form({ steps: list_(form({ title: text_(200), state: (v) => v in STEP_WORDS }), 12) }),
  code: form({ code: text_(8000), language: text_(20) }),
};
const STEP_WORDS = { waiting: "Waiting for you", working: "Working", done: "Done", failed: "Did not work", refused: "You said no", planned: "Next" };

/** The finished card, or nothing if the data does not have the right form. */
function makeCard(type, data) {
  if (!Object.hasOwn(FORMS, type) || !FORMS[type](data)) {
    console.warn(`A ${type} card was not shown, because its data has the wrong form.`);
    return null;
  }
  const card = el("section", `card ${type}`);
  card.append(...DRAW[type](data).filter(Boolean));
  [...card.querySelectorAll(".piece")].forEach((piece, i) => piece.style.setProperty("--n", Math.min(i, 9)));     // they arrive one after the other
  return card;
}

const piece = (tag, className, text) => el(tag, `piece ${className}`, text);

function sourceLine(name, url, extra) {
  const line = el("p", "origin", `${name.startsWith("©") ? "" : "Source: "}`);
  const link = el("button", "", name);
  link.type = "button";
  link.dataset.tip = url;
  link.onclick = () => invoke("open_link", { name, url }).catch(showProblem);
  line.append(link);
  if (extra) line.append(" ", extra);
  return line;
}

function loadInto(figure, name, args) {
  (async () => {
    let bytes;
    if (name === "visual_map") bytes = await invoke(name, args);
    else {
      const { image_id: id } = await invoke(name, args);
      if (!id) throw new Error("no picture");
      bytes = await invoke("image", { imageId: id });
    }
    const picture = el("img");
    picture.alt = figure.dataset.about;
    picture.src = URL.createObjectURL(new Blob([bytes], { type: "image/jpeg" }));
    picture.onload = () => { figure.classList.add("ready"); follow(); };
    figure.prepend(picture);
  })().catch(() => figure.remove());       // no picture is better than a wrong or empty one
}

function portrait(subject) {
  if (!subject.picture) return null;
  const figure = piece("figure", "portrait");
  figure.dataset.about = `Picture of ${subject.title}`;
  if (subject.picture_page) figure.append(sourceLine("Wikimedia Commons", subject.picture_page));
  loadInto(figure, "visual_picture", { url: subject.picture });
  return figure;
}

function mapOf(subject) {
  if (!subject.place) return null;
  const figure = piece("figure", "map");
  figure.dataset.about = `Map with ${subject.title} marked`;
  figure.append(sourceLine("© OpenStreetMap contributors", "https://www.openstreetmap.org/copyright"));
  loadInto(figure, "visual_map", { ...subject.place });
  return figure;
}

function factRows(facts) {
  const list = el("dl", "about");
  for (const fact of facts) {
    const row = piece("div", "fact");
    row.dataset.value = fact.value;
    row.append(el("dt", "", fact.label), el("dd", "", fact.value));
    list.append(row);
  }
  return list;
}

const DRAW = {
  subject({ cards: [subject] }) {
    const words = el("div", "words");
    words.append(piece("h3", "", subject.title));
    if (subject.note) words.append(piece("p", "note", subject.note));
    words.append(factRows(subject.facts.slice(0, 6)), sourceLine(subject.source.name, subject.source.url));
    return [portrait(subject), words, mapOf(subject)];
  },

  comparison({ cards }) {
    const table = el("table"), head = el("tr"), labels = [...new Set(cards.flatMap((c) => c.facts.map((f) => f.label)))];
    head.append(el("td"), ...cards.map((c) => { const cell = el("th", "", c.title); cell.scope = "col"; return cell; }));
    table.append(head);
    for (const label of labels) {
      const row = piece("tr", ""), found = cards.map((c) => c.facts.find((f) => f.label === label));
      const largest = Math.max(...found.map((f) => f?.number ?? 0));
      const name = el("th", "", label);
      name.scope = "row";
      row.append(name, ...found.map((fact) => {
        const cell = el("td", fact ? "" : "none", fact?.value ?? "Not listed");
        if (found.every((f) => f?.number > 0) && largest) {        // bars start at zero, so their lengths are true
          const bar = el("meter");
          bar.max = largest; bar.value = fact.number;
          bar.setAttribute("aria-hidden", "true");
          cell.append(bar);
        }
        return cell;
      }));
      table.append(row);
    }
    const sources = el("div", "origins");
    cards.forEach((c) => sources.append(sourceLine(c.source.name, c.source.url, `(${c.title})`)));
    return [table, sources];
  },

  weather({ city, country, now, today, tomorrow }) {
    const head = piece("div", "now"), days = el("div", "days");
    const low = Math.min(today.min_c, tomorrow.min_c), high = Math.max(today.max_c, tomorrow.max_c), span = Math.max(high - low, 1);
    head.append(el("h3", "", `${city}${country ? `, ${country}` : ""}`), el("b", "", `${Math.round(now.temperature_c)}°`), el("span", "", `${now.sky}, wind ${Math.round(now.wind_kmh)} km/h`));
    for (const [name, day] of [["Today", today], ["Tomorrow", tomorrow]]) {
      const row = piece("div", "day"), track = el("i", "range"), part = el("i");
      part.style.marginLeft = `${(day.min_c - low) / span * 100}%`;
      part.style.width = `${Math.max((day.max_c - day.min_c) / span * 100, 4)}%`;
      track.append(part);
      row.append(el("span", "", name), el("small", "", `${Math.round(day.min_c)}°`), track, el("small", "", `${Math.round(day.max_c)}°`), el("small", "sky", day.sky));
      days.append(row);
    }
    return [head, days, sourceLine("Open-Meteo", "https://open-meteo.com/")];
  },

  timeline({ tasks }) {
    const rail = el("ol", "rail"), now = new Date();
    const timed = tasks.filter((t) => t.at).sort((a, b) => a.at.localeCompare(b.at)), rest = tasks.filter((t) => !t.at);
    let marked = false;
    const mark = () => { marked = true; rail.append(piece("li", "present", `Now, ${now.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" })}`)); };
    for (const task of [...timed, ...rest].slice(0, 9)) {
      const at = task.at && new Date(task.at), today = at && at.toDateString() === now.toDateString();
      if (!marked && (!at || at > now)) mark();
      const row = piece("li", task.done ? "done" : task.late ? "late" : "");
      const day = !at ? task.due || "No date" : today ? (task.timed ? "" : "Today") : at.toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short" });
      row.append(el("small", "", [day, at && task.timed ? task.at.slice(11, 16) : "", task.done ? "done" : task.late ? "late" : ""].filter(Boolean).join(", ")), el("span", "", task.title));
      rail.append(row);
    }
    if (!marked) mark();
    if (tasks.length > 9) rail.append(el("li", "more", `And ${tasks.length - 9} more`));
    return [rail];
  },

  steps({ steps }) {
    const list = el("ol", "steps");
    for (const step of steps) {
      const row = piece("li", step.state);
      row.append(el("span", "", step.title), el("small", "", STEP_WORDS[step.state]));
      list.append(row);
    }
    return [list];
  },

  code({ code, language }) {
    const head = el("div", "facts");
    head.append(el("span", "", language || "Code"), copyButton(code));
    return [head, piece("pre", "", code)];
  },
};

/** Take code blocks out of an answer: they are shown, not read aloud. */
function splitCode(answer) {
  const blocks = [];
  const words = answer.replace(/```(\w{0,20})[^\S\n]*\n?([\s\S]*?)```/g, (_, language, code) => {
    if (code.trim()) blocks.push({ language, code: code.trim() });
    return "";
  }).replace(/\n{3,}/g, "\n\n").trim();
  return { words: words || (blocks.length ? "Here is the code." : answer), blocks };
}

/** Light up a fact at about the moment when the voice says it. */
function lightAlong(card, spoken) {
  const text = spoken.toLowerCase();
  for (const row of card.querySelectorAll(".fact")) {
    const value = row.dataset.value.toLowerCase(), first = value.split(",")[0];
    const at = [value, first, first.match(/\d{4}/)?.[0]].filter((v) => v && v.length > 2).map((v) => text.indexOf(v)).find((i) => i >= 0);
    if (at === undefined) continue;
    const mine = turn;
    setTimeout(() => {
      if (mine !== turn || state !== "speaking") return;
      row.classList.add("lit");
      setTimeout(() => row.classList.remove("lit"), 2600);
    }, at / SPEAKING_PACE * 1000);
  }
}
const SPEAKING_PACE = 15;        // letters per second, measured with this voice

/** The card's facts for the brain, so the voice says the same as the screen. Waits at most a second. */
async function factsFor(looked) {
  const found = await Promise.race([looked, new Promise((done) => setTimeout(done, 1000))]);
  if (!found?.type || !FORMS[found.type](found)) return null;
  const lines = found.cards.map((c) => `${c.title}: ${c.facts.slice(0, found.cards.length > 1 ? 5 : 7).map((f) => `${f.label} ${f.value}`).join("; ")}`);
  return { you: "Look up the facts for my next question.", ultron: `Verified facts, from ${found.cards[0].source.name}: ${lines.join(". ")}`.slice(0, 390) };
}

/** The cards for an answer, made from what its tools really returned. */
async function cardsFor(message, reply, looked) {
  const cards = [];
  for (const call of reply.tool_calls ?? []) {
    let output = Array.isArray(call.output) ? call.output[0] : call.output;
    if (typeof output === "string") { try { output = JSON.parse(output); } catch { continue; } }
    if (call.tool === "get_weather" && output && !output.error) cards.push(makeCard("weather", output));
  }
  const listed = (reply.tool_calls ?? []).some((c) => c.tool === "list_tasks") || (reply.model === "command" && /\b(plan|tasks|schedule|agenda|reminders)\b/i.test(message));
  if (listed) {
    const tasks = await invoke("plan").catch(() => null);
    if (tasks?.length) cards.push(makeCard("timeline", { tasks }));
  }
  if (!cards.length && ["command", "rules"].includes(reply.model) === false) {
    const found = await looked;
    if (found?.type) cards.push(makeCard(found.type, found));
  }
  return cards.filter(Boolean);
}
