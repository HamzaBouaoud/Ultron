/** Asks the same brain as the app: plain rules first, then n8n. */

export const SERVICE = "http://127.0.0.1:8765";
const N8N = "http://127.0.0.1:5678/webhook/ultron";

export class Problem extends Error {}

export async function post(url, body, seconds, signal) {
  const limits = [AbortSignal.timeout(seconds * 1000), ...(signal ? [signal] : [])];
  const raw = Buffer.isBuffer(body);
  let reply;
  try {
    reply = await fetch(url, {
      method: "POST", body: raw ? body : JSON.stringify(body), signal: AbortSignal.any(limits),
      headers: { "Content-Type": raw ? "application/octet-stream" : "application/json" },
    });
  } catch (reason) {
    if (signal?.aborted) throw reason;
    throw new Problem("One of my parts is not running on the PC. Start Ultron there first.");
  }
  if (reply.ok) return reply;
  const why = await reply.json().catch(() => ({}));
  throw new Problem(typeof (why.detail ?? why.error) === "string" ? why.detail ?? why.error : "Something went wrong on the PC.");
}

const ONLY_THERE = "I can only do that in the app on your PC, because it needs your permission there.";

/** One conversation, with its own memory in n8n. */
export class Brain {
  session = `discord-${crypto.randomUUID()}`;
  earlier = [];       // answers that did not come from a model, so n8n does not remember them
  last = "";

  async ask(message, signal) {
    message = message.slice(0, 2000);
    const quick = await (await post(`${SERVICE}/plan/quick`, { message }, 10, signal)).json();
    let answer = quick?.answer, model = "command";
    if (quick && !answer) answer = ONLY_THERE;                  // a document or a new ability
    if (!answer) {
      const reply = await (await post(N8N, {
        message, session_id: this.session, mode: "online", image_id: "", file: {},
        earlier: this.earlier, last: this.last, skills: [],
      }, 120, signal)).json();
      if (reply.error) throw new Problem(reply.error);
      ({ answer, model } = reply);
      // These tools only ask the app for permission. Nobody can press Allow here.
      if (reply.tool_calls?.some((c) => ["pc_control", "open_file"].includes(c.tool))) { answer = ONLY_THERE; model = "command"; }
    }
    if (["command", "web"].includes(model)) this.earlier = [...this.earlier, { you: message, ultron: answer }].slice(-10);
    this.last = `User: ${message.slice(0, 250)} Ultron: ${answer.slice(0, 400)}`;
    return answer;
  }
}
