# Step 7: The app (Rust and Tauri)

One window that joins every part: microphone, transcript, answer, voice, images and
files. The core is a red hologram, drawn live on the graphics card. Around it are your recent
conversations, today's plan, and the state of this PC. The cockpit look follows ITACHI, and
the calm conversation follows chat apps. The core draws fewer frames at rest and
while you use another window, and none when the window is minimized.

## Start it

Double-click `start_ultron.cmd` in the project folder. It starts Ollama, the service
and n8n if needed, then opens the app.

To build the app again after a change:

```powershell
. D:\Ultron\tools\env.ps1; Set-Location D:\Ultron\07_rust_app\src-tauri; cargo build --release --features tauri/custom-protocol
```

To run the permission tests, use `cargo test` in the same folder.

## Parts

| File | Job |
|---|---|
| `src-tauri/src/main.rs` | Rust: the window, and calls to the service and n8n |
| `src-tauri/src/files.rs` | Rust: file permissions, with 5 tests |
| `src-tauri/src/words.rs` | Rust: plain commands such as "open Calculator" |
| `src-tauri/src/guard.rs` | Rust: asks permission for actions, records them, and the Stop button |
| `src-tauri/src/pc.rs`, `meters.rs` | Rust: the allowed actions, and the load of this PC |
| `src-tauri/src/paper.rs`, `ui/paper.*` | Prints a document as a PDF |
| `src-tauri/src/mini.rs` | Turns the window into the mini orb and back |
| `src-tauri/src/through.rs` | Lets clicks between the panels reach the desktop |
| `ui/motion.js` | The movement of everything around the globe |
| `src-tauri/src/keys.rs` | The keys that work in every program |
| `ui/settings.js` | The settings window |
| `ui/cockpit.js` | Clock, panels and meters |
| `ui/app.js` | Recording, playback, conversation, permission window |
| `ui/core.js` | The moving hologram |
| `ui/visuals.js` | Cards: places, comparisons, weather, plan, steps, code |
| `ui/modes.js` | What the screen shows when, the opening, focus and briefing |
| `ui/index.html`, `ui/style.css` | Layout and look |

## The screen follows you

| Mode | When | What you see |
|---|---|---|
| Mission | At the start, or "brief me" | Everything: greeting, plan, state of the PC |
| Conversation | You talk | The core, your words, today's plan |
| Knowledge, Research | The answer has a card or web pages | The card and its source |
| Execution | Ultron acts on this PC | Each step: next, working, done, refused |
| Focus | "Focus on maths for 25 minutes" | A timer and today's plan |
| Control Center | Settings are open | Only the settings and the orb below them. Click the orb to go back |
| Ambient | 90 seconds without use, or "rest now" | The clock and a small core |

Settings, Screen has switches for this (Adaptive screen), the opening and motion. If Windows
is set to reduce motion, Ultron starts without motion until you turn it on.

## Mini orb, panels and background

- **Window:** there are no window buttons. Escape makes the mini orb, a double click on the clock
  changes the size. Closing Ultron (Alt+F4) also makes the mini orb. Closing the orb ends the app.
- **Mini orb:** press Escape, or say "minimize". The window becomes a small globe in the corner,
  above all programs. Say "Hey Ultron" or click it to open. Drag it to move it. While it is
  small, the microphone waits for the wake word, even if Hands-free is off. That sound stays on
  this PC.
- **Activity:** shows what Ultron really did, newest first. It is empty again after a restart.
- **Panels:** every panel has an X. Panels in the bar at the bottom brings them back.
- **Background:** the window is see-through. Settings, Screen, Background sets how much you see.
- **Clicks:** between Ultron's parts, clicks reach your desktop icons or the program behind it.
  Settings, Screen, Click through turns this off.
- **Escape:** stops what Ultron is doing. If it is doing nothing, it becomes the mini orb.

## Settings

Press Settings at the bottom. Each section has one row for each setting, and all choices are saved
on this PC. Under Start you can write what Ultron calls you, what you do and your city. Ultron
sends these to Groq with your questions.

| Key, in every program | What it does |
|---|---|
| Ctrl+Alt+V | Talk. Press it again when you have finished |
| Ctrl+Alt+Space | Type (Ctrl+Alt+I if another program uses it) |
| Ctrl+Alt+H | Open Ultron, or make it the mini orb |
| Ctrl+Alt+X | Close everything and stop speaking |
| Ctrl+Alt+Y or N | Yes or no when Ultron asks for permission |
| Ctrl+Alt+End | Emergency stop |

Performance shows the measured time of each step, from your voice to the first sound.

## Movement means something

| Movement | Meaning |
|---|---|
| Lines fly together to the globe | Ultron opens, or gives a briefing |
| One wave through the globe | An action on this PC really worked |
| The globe opens into three crossed rings | Advanced reasoning is really on |
| Panels arrive one after the other | Another mode needs them |
| Lights fly to the globe | It hears your voice, or it is working on your question |
| Lights fly out of the globe | It is answering |
| Light runs around the frame, faster | It is thinking |
| The edges glow | How loud the voice is |
| A line of light crosses the screen | Another mode starts |

The panels float and lean towards your mouse, and the globe turns to it.
Settings, Screen, Motion: Full moves everything, Calm only the globe, Off nothing.

## Advanced mode

Say "advanced mode" and the large model thinks longer, but only if it can really be used. The
mode at the top then says "advanced", and each answer shows "Advanced reasoning" if that model
gave it. If it did not, the answer says so.

## How a file is read

1. You press Add a file, or say "read my weekend plan file". The model then calls the
   `open_file` tool, which reads nothing. It only makes the app ask you.
2. You pick the file. Windows returns its path to Rust.
3. Ultron shows the full path and asks: Allow once, Allow for this session, or Deny.
4. Only after that does Rust read it. The text goes to the model with your question.

## Questions the teacher may ask

- **Why Tauri?** Rust guards the files and network, and web technology draws the
  screen. The program is about 11 MB, because Windows already has the browser part.
- **Can the screen or the AI skip the permission?** The screen never sends a path, only
  the number of something you picked. Rust checks permission again at every read.
- **What is never read?** `.env` files, private keys and browser password files, even in
  an allowed folder. Rust also checks where links really lead.
- **Why do my words appear before I finish?** While you speak, Whisper quickly reads the sound so
  far again and again (`stt.live`). When you stop, a slower and more careful pass writes the
  final text, and only that one goes to the brain.
- **How does History work?** `history.rs` keeps one JSON file per conversation in
  `storage/history`. n8n forgets a session when it restarts, so the app sends the last
  10 exchanges of a reopened conversation with each question. Files and images are not
  saved, and neither are messages stopped because of a card number or password.
- **Can the AI control my PC?** It can only suggest something from a fixed list: open,
  close, volume, media, desktop, lock, write a document. Each suggestion waits for your click
  and works once, within 2 minutes. There is no command to delete, send, buy or install.
- **What does Stop do?** The button, or Ctrl+Alt+End in any program, blocks every action until
  you say "resume".
- **Can an answer run code in the window?** No. Answers are inserted as plain text, and
  a content security policy blocks outside scripts.
- **Can a card show something wrong?** Cards never come from the language model. They hold data
  from open sources, with a link, and `visuals.js` checks the form of all data before showing it.
- **How is the core drawn?** About 10,000 short glowing lines form a see-through globe: a
  shell, a bright band, threads, a bright centre and sparks. A small program on the
  graphics card (WebGL) moves them all at once. The loudness of the voice starts at the centre and
  travels outward as a ripple. The lines also avoid the mouse. If the graphics card is busy, it
  draws fewer pixels.
- **What if the local model forgets to call `open_file`?** It often did, so n8n adds
  the call when the user names a file and the model talks about permission.

## Test results (2026-12-24)

The real app was driven by a script with a simulated microphone, before step 8 was added.

| Test | Result |
|---|---|
| Speech to transcript to spoken answer, and stopping it | Works |
| Time for that question | Heard 3.0 s, thought 1.1 s, voice 1.1 s |
| File: allow once, folder, deny, blocked file | Works; "once" is used up after one question |
| Image question | Works |
| Silence instead of speech | Shows a message and "Try again" |
| Rust tests: permissions, commands, file names, clicks | 22/22 (2026-12-27) |
| Open and close an app, deny, Stop, action record | Works |
| PDF and Word file | Saved in about 3 seconds |
| Opening, all modes, cards (2026-12-27) | Work |
| Mini orb: opened by a simulated "Hey Ultron", and by a click | Works |
| Settings, keys, closing to the orb (2026-12-27) | Work; the keys were tested without a real keyboard |
| Work for the window at rest (2026-12-27) | About 30% less than before, and 55% less with Settings open |
| Graphics card (2026-12-27) | About 11% on a whole monitor, 4% as mini orb |

## Limits

- It reads text, code and Word (.docx) files, not PDF. Limit: 10 MB and 20,000
  characters. Ultron says if it read only the start.
- A real microphone and the Windows file picker were not part of the automatic tests.
- Press the core to speak. It stops by itself; see step 8 for hands-free use.
