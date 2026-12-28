/** Decides whose turn it is in a call: waiting, listening, thinking or speaking.
 *  It knows nothing about Discord, so it can be tested with recorded sound. */
import { Readable } from "node:stream";
import { Brain, post, Problem, SERVICE } from "./brain.mjs";
import { toDiscord } from "./sound.mjs";

const BEAT = 100;               // milliseconds between two pieces of sound for the listener
const GAP = 200;                // Discord sends nothing during silence. After this, silence is added
const REST = 2500;              // without sound for this long, the listener gets nothing
const STOP = /^\W*(please )?(stop|wait|enough|quiet|be quiet|shut up|cancel)( (it|talking|that|please|ultron))*\W*$/i;
const LEAVE = /^\W*(ok(ay)?,? )?(good ?bye|bye( bye)?|hang up|leave( the)? (call|channel)|end the call)( ultron)?\W*$/i;
const NAME = /^\W*(hey|hi|ok|okay)?[\s,]*ultron[\s,.!?:]+(?=\w)/i;

const sleep = (ms) => new Promise((done) => setTimeout(done, ms));

export class Conversation {
  state = "waiting";
  alone = true;                 // with other people in the call, only "Hey Ultron" starts a question
  how = "button";
  speakingText = "";
  waiting = [];
  heardAt = 0;
  over = new AbortController();
  brain = new Brain();

  /** speaker: play(stream) resolves at the end of the sound; pause(), resume(), stop().
   *  tell: shows a text when the voice does not work. leave: ends the call. */
  constructor({ speaker, tell = () => {}, leave = () => {}, log = () => {} }) {
    Object.assign(this, { speaker, tell, leave, log });
    this.newTake();
    this.running = this.listen();
  }

  newTake() { this.take = `discord-${crypto.randomUUID()}`; }

  /** Sound from the person: 16-bit samples, 16,000 per second. */
  hear(sound) { this.waiting.push(sound); this.heardAt = performance.now(); }

  close() {
    this.over.abort();
    this.speaker.stop();
  }

  async listen() {
    let before = performance.now();
    while (!this.over.signal.aborted) {
      await sleep(BEAT);
      const now = performance.now(), passed = Math.min(1000, now - before), quiet = now - this.heardAt;
      before = now;
      let sound = Buffer.concat(this.waiting.splice(0));
      if (this.state === "thinking") continue;
      if (this.state === "waiting" && this.alone && sound.length) { this.newTake(); this.how = "button"; this.state = "listening"; }
      if (this.state !== "listening" && quiet > REST) continue;
      if (!sound.length && quiet > GAP) sound = Buffer.alloc(Math.round(passed * 16) * 2);
      if (!sound.length) continue;
      // With other people in the call, only the name interrupts. They may be talking to each other.
      const mode = { listening: "command", speaking: this.alone ? "talking" : "wake", waiting: "wake" }[this.state];
      try {
        const url = `${SERVICE}/listen?place=discord&mode=${mode}&take=${this.take}`;
        const { event } = await (await post(url, sound, 10, this.over.signal)).json();
        await this.react(event);
      } catch (problem) {
        this.report(problem);
        await sleep(3000);
      }
    }
  }

  report(problem) {
    if (this.over.signal.aborted) return;
    const text = problem instanceof Problem ? problem.message : "Something went wrong.";
    this.log(problem instanceof Problem ? text : problem);
    if (text !== this.told) this.tell(this.told = text);        // the same problem is shown once
  }

  async react(event) {
    if (event === "wake") {
      if (this.state === "speaking") this.speaker.pause();
      this.how = "wake";
      this.state = "listening";
    }
    else if (event === "speech" && this.state === "speaking") { this.how = "speech"; this.state = "listening"; this.speaker.pause(); }
    else if (event === "nothing") this.goOn();
    else if (event === "end") { this.state = "thinking"; this.understand().catch((problem) => { this.report(problem); if (this.state === "thinking") this.state = "waiting"; }); }
  }

  /** It was only a noise or an echo: speak on, or wait again. */
  goOn() {
    this.newTake();
    if (this.speakingText) { this.state = "speaking"; this.speaker.resume(); }
    else this.state = "waiting";
  }

  async understand() {
    const signal = this.over.signal;
    const heard = await (await post(`${SERVICE}/listen/finish`, { how: this.how, speaking: this.speakingText, place: "discord" }, 60, signal)).json();
    if (heard.ignore === "only the wake word") { this.newTake(); this.how = "button"; this.state = "listening"; return; }
    const text = heard.text.replace(NAME, "").trim();
    if (heard.ignore || !/[a-z0-9]/i.test(text)) return this.goOn();
    this.speakingText = "";
    this.speaker.stop();
    if (STOP.test(text)) { this.newTake(); this.state = "waiting"; return; }
    if (LEAVE.test(text)) { await this.say("Until next time."); return this.leave(); }
    const started = performance.now();
    const answer = await this.brain.ask(text, signal);
    this.log(`Answered in ${((performance.now() - started) / 1000).toFixed(1)} s`);
    await this.say(answer);
  }

  async say(text) {
    const turn = this.turn = Symbol();
    this.newTake();
    try {
      const reply = await post(`${SERVICE}/speech/stream`, { text: text.slice(0, 8000) }, 300, this.over.signal);
      this.told = "";
      this.speakingText = text;
      this.state = "speaking";
      await this.speaker.play(Readable.from(toDiscord(reply.body), { objectMode: false }));
    } catch (problem) {
      if (this.over.signal.aborted) return;
      if (this.turn === turn) this.tell(text);                  // no voice, so write the answer
      this.report(problem);
    }
    // An interruption may already have started another turn.
    if (this.turn === turn && this.state !== "listening" && this.speakingText === text) { this.speakingText = ""; this.newTake(); this.state = "waiting"; }
  }
}
