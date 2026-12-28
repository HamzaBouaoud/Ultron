/** A call without Discord: spoken questions go through Discord's sound format to the real service
 *  and brain. Ultron's service and n8n must run. It uses a little of the Groq and Fish limits.
 *  Run: node 08_enhancements\discord\test_discord.mjs */
import OpusScript from "opusscript";
import { SERVICE, post } from "./brain.mjs";
import { Conversation } from "./conversation.mjs";
import { ToListener, toDiscord } from "./sound.mjs";
import { Speaker } from "./speaker.mjs";

const FRAME = 960 * 4;          // 20 ms, stereo
const sleep = (ms) => new Promise((done) => setTimeout(done, ms));
let passed = 0, total = 0;
const check = (name, ok, found = "") => { total++; passed += ok ? 1 : 0; console.log(ok ? "PASS" : "FAIL", name, ok ? "" : found); };

// ---------- Sound ----------
const tone = (hertz, rate, seconds, sides) => {
  const bytes = Buffer.alloc(rate * seconds * 2 * sides);
  for (let i = 0; i < bytes.length / 2; i++) bytes.writeInt16LE(Math.round(8000 * Math.sin(2 * Math.PI * hertz * Math.floor(i / sides) / rate)), i * 2);
  return bytes;
};
const loud = (bytes) => { let sum = 0; for (let i = 400; i < bytes.length; i += 2) sum += bytes.readInt16LE(i) ** 2; return Math.sqrt(sum / (bytes.length / 2)); };
const down = (bytes) => { const form = new ToListener(), out = []; for (let i = 0; i < bytes.length; i += FRAME) out.push(form.convert(bytes.subarray(i, i + FRAME))); return Buffer.concat(out); };
check("one second stays one second", down(tone(440, 48000, 1, 2)).length === 32000);
check("a voice keeps its loudness", Math.abs(loud(down(tone(440, 48000, 1, 2))) - 5657) < 250, loud(down(tone(440, 48000, 1, 2))));
check("sounds that are too high are removed", loud(down(tone(12000, 48000, 1, 2))) < 100, loud(down(tone(12000, 48000, 1, 2))));
const odd = async function* () { const all = tone(440, 44100, 1, 1); for (let i = 0; i < all.length; i += 1001) yield all.subarray(i, i + 1001); };
const up = []; for await (const piece of toDiscord(odd())) up.push(piece);
const high = Buffer.concat(up);
check("Ultron's voice has the right length", Math.abs(high.length / 192000 - 1) < 0.001, high.length);
let jump = 0; for (let i = 4; i < high.length; i += 4) jump = Math.max(jump, Math.abs(high.readInt16LE(i) - high.readInt16LE(i - 4)));
check("no clicks between pieces", jump < 520, jump);

// ---------- A call ----------
const record = async (text) => {
  const pieces = []; for await (const piece of toDiscord((await post(`${SERVICE}/speech/stream`, { text }, 60)).body)) pieces.push(piece);
  return Buffer.concat(pieces);
};
const [weather, stop, named, chat] = await Promise.all(["What is the weather in Paris?", "Stop talking, please.", "Hey Ultron, what time is it in Tokyo?", "I think we should order pizza tonight."].map(record));

const said = [], notes = [];
const talk = new Conversation({ speaker: new Speaker(), tell: (t) => notes.push(t), leave: () => said.push("left"), log: (x) => console.log("    ", x) });
const reply = talk.say.bind(talk);
talk.say = (text) => { said.push(text); return reply(text); };
const encoder = new OpusScript(48000, 2, OpusScript.Application.VOIP), decoder = new OpusScript(48000, 2, OpusScript.Application.VOIP), form = new ToListener();
const speak = async (sound) => {
  const start = performance.now();
  for (let i = 0; i + FRAME <= sound.length; i += FRAME) {
    talk.hear(form.convert(Buffer.from(decoder.decode(encoder.encode(sound.subarray(i, i + FRAME), 960)))));
    await sleep(start + (i / FRAME + 1) * 20 - performance.now());
  }
};
const until = async (test, seconds) => { for (let i = 0; i < seconds * 20 && !test(); i++) await sleep(50); return test(); };

await speak(weather);
const end = performance.now();
await until(() => talk.state === "speaking", 25);
console.log(`     The answer started ${((performance.now() - end) / 1000).toFixed(1)} s after the last word`);
check("answers a spoken question", /paris/i.test(said[0] ?? "") && /degree/i.test(said[0]), said);
await sleep(1500);
await speak(stop);
check("stops when interrupted", await until(() => talk.state === "waiting", 8) && said.length === 1, [talk.state, said]);

talk.alone = false;
await speak(chat);
await sleep(2500);
check("ignores talk with other people", said.length === 1 && talk.state === "waiting", [talk.state, said]);
await speak(named);
await until(() => said.length > 1, 25);
check("answers to its name", /tokyo|\d/i.test(said[1] ?? ""), said);
await until(() => talk.state === "speaking", 10);
await speak(chat.subarray(0, chat.length - chat.length % 4));
check("other talk does not interrupt it", said.length === 2, said);
check("speaks to the end and waits again", await until(() => talk.state === "waiting", 25), talk.state);

const asked = said.length;
await talk.brain.ask("Open Calculator").then((a) => check("does not control the PC", a.includes("app on your PC"), a));
await talk.brain.ask("Write a PDF about volcanoes").then((a) => check("does not write files", a.includes("app on your PC"), a));
check("no problems", !notes.length && said.length === asked, notes);
talk.close();
console.log(`${passed}/${total} passed`);
process.exit(passed === total ? 0 : 1);
