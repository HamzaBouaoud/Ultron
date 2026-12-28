# Ultron on Discord

Join a voice channel on your server, and Ultron comes in and talks with you. It uses the same
brain, voice and documents as the app. You can also write to it: mention it on your server, or send
it a private message.

## Set it up once

**1. Install the packages** (about 28 MB), in the project folder:

```powershell
npm install --prefix 08_enhancements/discord --ignore-scripts
```

**2. Create the bot** on Discord. It is free.

1. Open [discord.com/developers/applications](https://discord.com/developers/applications) and sign in with
   the account you will call from. Ultron only listens to the account that created it.
2. Press **New Application**, name it Ultron and create it.
3. Open **Installation** and set **Install Link** to **None**. Save.
4. Open **Bot**, turn **Public Bot** off and save. Now only you can add it to a server.
5. On the same page press **Reset Token** and copy the token.

**3. Put the token in `.env`**, after `DISCORD_TOKEN=`. The token is like a password: never share it or
write it in a chat.

**4. Add the bot to your server.** You need a server where you may add bots. A new, private one is best.
Start the bot in a window:

```powershell
08_enhancements\discord\start_discord.cmd
```

It shows a link. Open it, choose your server and press Authorise. Then close the window.

## Call it

1. Start `start_ultron.cmd`. It now starts the Discord bot too.
2. Join a voice channel, on this PC or on your phone. Ultron joins and says "I am here."
3. Just talk. It answers when you stop.

| Situation | What Ultron does |
|---|---|
| You are alone with it | It answers everything you say. Talk to interrupt it |
| Other people are in the channel | It answers only after "Hey Ultron", and only to you |
| "Stop" | It stops speaking. With other people: "Hey Ultron, stop" |
| "Goodbye", or you leave | It leaves. Join again to call it back |

The PC must be on with Ultron's small windows open. If you call from this PC, turn off hands-free in the
app, or both will answer.

## How it works

```mermaid
flowchart LR
  D[Discord call<br/>encrypted] -->|your voice only| S[sound.mjs<br/>48,000 to 16,000 Hz] --> L[listener.py<br/>and Whisper]
  L -->|text| B[n8n brain] -->|answer| F[Fish Audio] --> S2[sound.mjs<br/>44,100 to 48,000 Hz] --> D
```

| File | Job |
|---|---|
| `bot.mjs` | Joins and leaves, receives your voice, answers written messages |
| `conversation.mjs` | Whose turn it is: waiting, listening, thinking, speaking |
| `brain.mjs` | Asks the same rules and the same n8n workflow as the app |
| `sound.mjs`, `speaker.mjs` | Changes the form of the sound, and plays it |

## Safety

- **Only you.** Only the voice of the account that created the bot is used. Other voices are never
  decoded, written down or sent on.
- **No access to your PC.** Opening programs, reading files and writing documents need a click in the
  app, so on Discord it refuses them. You can add tasks and ask for your plan. Other people in the
  channel can hear the answers.
- **Privacy.** Your voice passes through Discord. Whisper still turns it into text on this PC, and
  nothing is recorded.

## Tests

`node 08_enhancements\discord\test_discord.mjs` holds a whole call with recorded questions, but without
Discord itself: 14/14 (2026-12-28). The answer started 5.7 seconds after the last word.

| On real Discord (2026-12-28) | Result |
|---|---|
| Signs in, joins its owner's voice channel and leaves again | Works |
| Hears its owner and answers in a call | Not tested yet |
| Answers written messages | Not tested yet |

## Limits

- Ultron joins voice channels on a server, not private calls.
- Discord does not officially document how bots hear people. An update could break this.
- It speaks and understands English only.
- Reminders are shown by the app, not on Discord.
