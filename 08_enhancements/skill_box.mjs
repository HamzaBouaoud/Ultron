// The locked box in which an ability that Ultron wrote for itself runs.
//
// Node starts this file with --permission (no files, no programs, no threads) and with
// --disallow-code-generation-from-strings. The ability runs in an empty world of its own:
// it gets no function or object from this file, so it has nothing to climb out with.
// A web page is requested through a list that the Python side reads, checks and answers.
import vm from "node:vm";
import readline from "node:readline";

const lines = readline.createInterface({ input: process.stdin })[Symbol.asyncIterator]();
const { code, input } = JSON.parse((await lines.next()).value);
const world = vm.createContext(Object.create(null), { codeGeneration: { strings: false, wasm: false } });
const run = (text) => vm.runInContext(text, world, { timeout: 4000 });
const tell = (message) => process.stdout.write(`${JSON.stringify(message)}\n`);

run(`"use strict";
  globalThis.__asked = []; globalThis.__waiting = []; globalThis.__end = null;
  globalThis.get = (url) => new Promise((good, bad) => { __asked.push(String(url)); __waiting.push([good, bad]); });
  globalThis.__done = (kind, value) => { __end = JSON.stringify([kind, String(value).slice(0, 4000)]); };`);
try {
  run(`${code}\n;run(${JSON.stringify(String(input))}).then((v) => __done("answer", v), (e) => __done("error", (e && e.message) || e));`);
} catch (problem) {
  tell({ error: String(problem?.message ?? problem).slice(0, 500) });
  process.exit(0);
}
for (let pages = 0; ;) {
  await new Promise((next) => setImmediate(next));
  const end = run("__end");
  if (typeof end === "string") {
    const [kind, value] = JSON.parse(end);
    tell({ [kind]: value });
    break;
  }
  const url = run("__asked.length ? __asked.shift() : null");
  if (typeof url !== "string") {
    tell({ error: "The ability stopped without an answer." });
    break;
  }
  pages += 1;
  if (pages > 5) { tell({ error: "The ability asked for too many pages." }); break; }
  tell({ get: url });
  const reply = JSON.parse((await lines.next()).value);
  run(`{ const [good, bad] = __waiting.shift(); ${reply.error ? `bad(new Error(${JSON.stringify(reply.error)}))` : `good(${JSON.stringify(reply.text)})`}; }`);
}
process.exit(0);
