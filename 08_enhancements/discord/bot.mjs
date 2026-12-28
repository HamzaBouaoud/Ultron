/** Ultron on Discord. It joins the voice channel of its owner, listens only to the owner, and
 *  answers with the brain and voice that run on this PC. Start Ultron's services first. */
import { readFileSync } from "node:fs";
import { createServer } from "node:http";
import { parseEnv } from "node:util";
import OpusScript from "opusscript";
import { ChannelType, Client, Events, GatewayIntentBits, Partials, PermissionFlagsBits } from "discord.js";
import { EndBehaviorType, entersState, joinVoiceChannel, VoiceConnectionStatus } from "@discordjs/voice";
import { Brain, Problem } from "./brain.mjs";
import { Conversation } from "./conversation.mjs";
import { ToListener } from "./sound.mjs";
import { Speaker } from "./speaker.mjs";

const PORT = 8766;              // also makes sure that only one bot runs
const log = (...words) => console.log(new Date().toLocaleTimeString("en-GB"), ...words);

function token() {
  try { return parseEnv(readFileSync(new URL("../../.env", import.meta.url), "utf8").replace(/^\uFEFF/, "")).DISCORD_TOKEN?.trim(); } catch { return ""; }
}

let owner, call = null;

class Call {
  constructor(channel) {
    this.channel = channel;
    this.connection = joinVoiceChannel({
      channelId: channel.id, guildId: channel.guild.id, adapterCreator: channel.guild.voiceAdapterCreator, selfDeaf: false,
    });
    this.connection.on("error", (problem) => log("Connection:", problem.message));
    this.connection.on(VoiceConnectionStatus.Destroyed, () => this.end());
    this.connection.on(VoiceConnectionStatus.Disconnected, async () => {
      // Moved to another channel or a short drop: it connects again. Otherwise it was removed.
      try {
        await Promise.race([VoiceConnectionStatus.Signalling, VoiceConnectionStatus.Connecting].map((s) => entersState(this.connection, s, 5000)));
      } catch { this.end(); }
    });
  }

  async start() {
    await entersState(this.connection, VoiceConnectionStatus.Ready, 30000);
    if (this.ended) return;
    const speaker = new Speaker();
    this.connection.subscribe(speaker.player);
    this.talk = new Conversation({
      speaker, log, leave: () => this.end(),
      tell: (text) => this.channel.send(text.slice(0, 1900)).catch(() => log("I may not write in this channel.")),
    });
    this.count();
    this.decoder = new OpusScript(48000, 2, OpusScript.Application.VOIP);
    this.form = new ToListener();
    this.hearOwner();
    log("In the call");
    this.talk.say("I am here.");
  }

  /** Only the owner's voice is ever received. If the stream breaks, it is opened again. */
  hearOwner() {
    if (this.ended) return;
    const voice = this.connection.receiver.subscribe(owner, { end: { behavior: EndBehaviorType.Manual } });
    voice.on("data", (packet) => {
      if (this.ended) return;
      try { this.talk.hear(this.form.convert(this.decoder.decode(packet))); } catch { /* one damaged piece of 20 ms */ }
    });
    voice.on("error", () => {});
    voice.once("close", () => setTimeout(() => this.hearOwner(), 100));
  }

  count() { if (this.talk) this.talk.alone = this.channel.members.filter((m) => !m.user.bot).size <= 1; }

  end() {
    if (this.ended) return;
    this.ended = true;
    if (call === this) call = null;
    this.talk?.close();
    if (this.connection.state.status !== VoiceConnectionStatus.Destroyed) this.connection.destroy();
    this.decoder?.delete();
    log("Left the call");
  }
}

async function follow(channel) {
  if (call?.channel.id === channel?.id) return;
  call?.end();
  if (!channel || channel.type !== ChannelType.GuildVoice) return;
  if (!channel.joinable || !channel.speakable) return log("I may not join or speak in that channel. Check my permissions there.");
  const mine = call = new Call(channel);
  try { await mine.start(); } catch (problem) { if (!mine.ended) log("I could not join:", problem.message); mine.end(); }
}

/* ---------- Written messages, only from the owner ---------- */

const chats = new Map();        // one memory for each chat

async function answer(message) {
  if (message.author.id !== owner || (message.inGuild() && !message.mentions.has(client.user, { ignoreEveryone: true, ignoreRoles: true }))) return;
  const text = message.content.replaceAll(`<@${client.user.id}>`, "").trim();
  if (!text) return;
  if (!chats.has(message.channelId)) chats.set(message.channelId, new Brain());
  await message.channel.sendTyping().catch(() => {});
  let said;
  try { said = await chats.get(message.channelId).ask(text); } catch (problem) {
    said = problem instanceof Problem ? problem.message : "Something went wrong.";
  }
  await message.reply({ content: said.slice(0, 1990), allowedMentions: { parse: [] } });
}

/* ---------- Start ---------- */

const client = new Client({
  intents: [GatewayIntentBits.Guilds, GatewayIntentBits.GuildVoiceStates, GatewayIntentBits.GuildMessages, GatewayIntentBits.DirectMessages],
  partials: [Partials.Channel],
});

client.once(Events.ClientReady, async () => {
  const app = await client.application.fetch();
  owner = app.owner?.ownerId ?? app.owner?.id;                  // the person who created the bot, or leads its team
  const { ViewChannel, SendMessages, ReadMessageHistory, Connect, Speak } = PermissionFlagsBits;
  log(`Ready as ${client.user.username}.`);
  if (app.botPublic) log("Warning: anyone can add this bot. Turn off Public Bot on Discord's developer page.");
  if (!client.guilds.cache.size) log("Add me to your server:\n" + client.generateInvite({ scopes: ["bot"], permissions: [ViewChannel, SendMessages, ReadMessageHistory, Connect, Speak] }));
  follow(client.guilds.cache.map((g) => g.voiceStates.cache.get(owner)?.channel).find(Boolean));
});
client.on(Events.VoiceStateUpdate, (before, now) => {
  if (now.id === owner && before.channelId !== now.channelId) follow(now.channel);
  else call?.count();
});
client.on(Events.MessageCreate, (message) => answer(message).catch((problem) => log("Message:", problem.message)));
client.on(Events.Error, (problem) => log("Discord:", problem.message));
process.on("SIGINT", () => { call?.end(); client.destroy().finally(() => process.exit(0)); });

const secret = token();
if (!secret) { log("DISCORD_TOKEN is missing in .env. See 08_enhancements/discord/README.md"); process.exit(1); }
createServer((_, reply) => reply.end(JSON.stringify({ ready: client.isReady(), in_call: Boolean(call) })))
  .once("error", () => { log("Ultron is already running on Discord."); process.exit(1); })
  .listen(PORT, "127.0.0.1", () => client.login(secret).catch((problem) => {
    log(problem.code === "TokenInvalid" ? "Discord does not accept the token in .env." : `Discord: ${problem.message}`);
    process.exit(1);
  }));
