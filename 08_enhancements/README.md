# Step 8: Bonus features

Everything that was added on top of the core tasks is listed here. The core tasks are in
folders `01` to `07`.

## The teacher's list of bonus features

| No. in the brief | What Ultron does | How to show it |
|---|---|---|
| 1. Wake word and sleep state | Its own "Hey Ultron" network. It sleeps again after each answer | Settings, Start, turn on "Call me by name". Say "Hey Ultron, what is the weather in Paris?" |
| 2. VAD, interrupting, streaming | It stops listening after 0.9 seconds of silence, you can talk over it, and the voice plays while it is still being made | Just stop talking. Then speak during an answer |
| 3. RAG for the ear | Short spoken answers that name the document. The passages are shown on screen | "Are my voice recordings kept?", then open Sources |
| 4. Own tools and several steps | Tasks, web search, PC actions, documents and learned abilities. Exact inputs and outputs are shown | "Remind me in 1 minute to stretch", then open "Tools used" on a weather answer |
| 5. Guardrails and human handoff | Fixed rules before the model, protection against planted orders, and a note for a person | Type "My card number is 4111 1111 1111 1111" (a test number). Say "I want to talk to a human" |
| 6. Memory and performance | The last 10 exchanges, a reset, and measured times for each step | Settings, Performance. New clears the memory |
| 7. Polished interface | A Rust app with a live waveform, history and visible states | Talk to it and watch the globe |

## Everything else that was added

| Feature | How to show it | Code |
|---|---|---|
| Your words appear while you speak | Press Talk and speak | `listener.py`, `ui/app.js` |
| Noise cancellation | Play fan noise near the microphone. "Noise removed" appears under the answer | `denoise.py` |
| Web research with sources | "Search the web for today's space news" | `research.py` |
| PC control | "Open Calculator", then "Close Calculator". Closing asks first | `words.rs`, `guard.rs`, `pc.rs` |
| Emergency stop and action record | Press Stop, then type "resume". Settings, Actions | `guard.rs` |
| Day plan and reminders | "Remind me in 1 minute to stretch" | `plan.py` |
| Documents | "Write a PDF about volcanoes", or "Save that as a Word document" | `documents.py`, `paper.rs` |
| Self-upgrading | "Learn to convert currencies", then "How much is 200 dollars in dirhams?" | `skills.py`, `skill_box.mjs` |
| Close stops everything | Press Close. Only the "Hey Ultron" listener stays | `stop_ultron.cmd`, `service/stop_all.ps1` |
| Opens by voice when it is closed | Run `wake_on.cmd`, close Ultron and say "Hey Ultron" | `waker.py` |
| Calls and messages on Discord | Join a voice channel on your server. See `discord/README.md` | `discord/` |
| Visual cards | "Where is Marrakesh?" or "Compare France and Germany" | `visuals.py`, `ui/visuals.js` |
| Advanced reasoning | "Advanced mode", a hard question, then "standard mode" | `service/groq.py` |
| Saved conversations | History, or Recents on the right | `history.rs` |
| Replay and copy | The buttons under each answer | `ui/app.js` |
| Screen that adapts, focus and briefing | "Focus on maths for 25 minutes", "Brief me" | `ui/modes.js` |
| See-through window | Clicks between the panels reach your desktop | `through.rs` |
| Mini orb | Press Minimise or Escape. Say "Hey Ultron" or click it to open | `mini.rs` |
| His face while he talks | Ask something and watch the mouth. Settings, Screen, Face when talking | `ui/face.js` |
| Everything moves | Move the mouse, type or talk. Settings, Screen, Motion | `ui/motion.js`, `ui/core.js` |
| Panels you can close, and Activity | The X on a panel. Activity shows what Ultron really did | `ui/cockpit.js` |
| Settings | The Settings button. Only the window and the orb stay | `ui/settings.js` |
| Name, work and city | Settings, Start. Then "What is the weather?" without a city | `ui/settings.js` |
| Keys in every program | Ctrl+Alt+H opens Ultron or makes it the orb. All keys are in Settings, Start | `keys.rs` |
| Packing without keys | `.venv\Scripts\python.exe make_submission.py` | `make_submission.py` |

The `.py` and `.mjs` files are in this folder. The `.rs` files are in `07_rust_app/src-tauri/src`,
and `ui/` is in `07_rust_app`. How the app works is explained in `07_rust_app/README.md`.

Automatic stop also works with the core button, without hands-free. Saying "stop" while
Ultron speaks ends the answer.

## How it works

```mermaid
flowchart LR
  M[Microphone<br/>echo removed] -->|0.1 s pieces| R[Rust] --> L[listener.py]
  L -->|waiting| W[Wake word network]
  L -->|listening| V[Silero VAD:<br/>is this a voice?]
  L -->|Ultron talks| V
  W -->|Hey Ultron| Q[Collect the question]
  V -->|0.9 s silence| T[Whisper] --> C{Does the text start<br/>with the wake word?}
  C -->|yes| B[n8n brain]
  C -->|no| X[Forget it]
```

- `wake.py` runs the detector. `hey_ultron.npz` is the network I trained for it.
- `train_wake.py` makes the training speech and trains the network.
- `listener.py` decides when to wake, stop and pause.

## Opening Ultron by voice

`wake_on.cmd` starts `waker.py`, a small program without a window. While Ultron is closed, it feeds the
microphone to the same wake word network. If that hears the name, the last three
seconds must contain a human voice, and Whisper must read the name in them. Only then Ultron opens. While Ultron is open, the program closes the microphone.
It says "I am waking up." in Ultron's voice, and the greeting follows when the brain is ready. It keeps
no recordings and writes no words to its log. `wake_off.cmd` stops it.

| Test (2026-12-29) | Result |
|---|---|
| "Hey Ultron" in four sentences, three speeds, one computer voice | 12 of 12 |
| "Hey Ultron" from seven computer voices, some with an accent, quiet or with noise | 38 of 40 |
| Other sentences and similar words from the same voices | 0 of 120 opened it |
| Fan, hum, keyboard, knocks, music and near silence | 0 of 8 passed the check |
| From closed to the open window, with a recorded voice | About 10 seconds after it heard the name |
| Processor and memory while waiting | 3.5% of one core, 209 MB |

The first version opened Ultron three times when nobody had called it. Whisper gets the hint "Ultron" to
spell the name well, and with that hint it wrote "Ultron" even for a fan. The voice check was
added for this. It has not been tried for long in a real room yet.

`teach_ultron.cmd` teaches it your own voice: you say the name ten times and six sentences, and it learns
for several minutes. The recordings stay in `storage/my_voice` on this PC. The old network comes back if
the new one is not at least as good. If it stays closed, `storage\logs\waker.log` says why.

Test: `.venv\Scripts\python.exe 08_enhancements\test_waker.py`

## The talking face

While Ultron speaks, a 3D head takes the place of the globe. The mouth follows the voice.

1. Put a 3D head as a `.glb` file in the `storage` folder. This one is
   ["ultron prime"](https://sketchfab.com/3d-models/ultron-prime-293bef434c7a4210bf5246c4f90a4dee),
   uploaded to Sketchfab by "photon (that one larry)". Ultron belongs to Marvel.
2. Open Ultron and ask something. Settings, Screen, **Face when talking** switches it off.

How it works, all in `07_rust_app/ui/face.js`:

- **Bones.** The model has bones for the jaw, the lips, the corners of the mouth, the eyes and
  the eyelids. A bone that moves takes the surface around it along.
- **Mouth.** About 48 times a second the app measures the sound that is playing. Loud sound
  opens the jaw, clear sounds such as "ee" make the mouth wide, dark sounds such as "oo" make
  it round, and for "s" the teeth stay almost closed.
- **Life.** The head turns, the eyes look around and blink, and the red lights glow with the voice.
- **Metal.** The graphics card works out what each point of the metal would mirror in a room
  with three lamps. Only the head and shoulders are drawn, and only while he talks.

The model stays on this PC and is not on GitHub. Without it, Ultron shows the globe. For
another model, change the names in `BONES`; the colours of the parts fit this one.

## Noise cancellation

It has two steps. The browser engine removes echo and light noise from the microphone.
If a recording is still noisy, `denoise.py` learns how loud each pitch is when nobody
speaks and turns those pitches down before Whisper listens. Clean recordings are not changed.

| Noise | Words Whisper got wrong, without and with the filter |
|---|---|
| Fan or hum, up to as loud as the voice | 0%, 0% |
| Hiss, as loud as the voice | 11%, 4% |
| Hiss, twice as loud | 15%, 10% |
| Street, twice as loud | 31%, 24% |

This was a small test with made-up noise and three to five sentences. The filter cannot remove other people talking or
music. Voice detection works better without it, so only Whisper gets the cleaned sound.

## Visual cards

`visuals.py` finds the subject of a question with fixed patterns, without AI, and looks it up in
open data: GeoNames (through Open-Meteo) for places and OpenStreetMap for maps. Only the subject is
sent. Questions about you, long numbers and email addresses are never sent. Turn this off in
Settings, Brain, Cards from the web. The facts also go to the brain, so that voice and screen agree.

For people and products, Wikipedia and Wikidata ask every program for contact details. Put an
email or web page in `.env` as `WIKI_CONTACT` to turn this on. It is then sent with each lookup.

Test: `.venv\Scripts\python.exe 08_enhancements\test_visuals.py`

## Advanced reasoning

`service/groq.py` asks the large model (gpt-oss-120b) for high instead of low reasoning effort and
gives it up to 12 seconds. This uses more of Groq's free limit. If the limit is used up, Ultron
says so and stays in standard mode.

## Performance page

After each answer the app keeps four measured times: hearing (Whisper), thinking (search, tools and
model together), voice (the first sound) and the whole wait. It also keeps who answered: Groq, the backup
on this PC, a web search, or no AI at all. Your words are not kept there. Settings, Performance shows
averages of the last 50 answers and the newest ones.

## Self-upgrading

```mermaid
flowchart LR
  W["Learn to ..."] --> G[Groq writes<br/>one function] --> C{Allowed words<br/>and sites?}
  C -->|yes| B[Test it in<br/>the locked box] --> J{Is the test<br/>answer right?}
  C -->|no| G
  J -->|no, 3 tries| G
  J -->|yes| A[You see the test, sites<br/>and code] -->|Allow| S[Saved in storage/skills]
```

The box (`skill_box.mjs`) is Node.js without files, programs or threads, and with no keys in
its environment. The function gets text and returns text. Python fetches web pages for it, only
from the sites you allowed. Ultron cannot change its own rules or program this way.

## Safety rules and human handoff

The n8n node "Safety rules" reads each message before any model does. It handles
emergencies, card numbers and passwords, requests for a person, and frustration. The
answer is fixed, so a model cannot be talked out of it. For serious medical, legal or
money decisions, the online model can call the tool `offer_handoff`.

The app then shows a button. If you press it, `handoff.py` asks the **local** model for a
summary: need, facts, what was tried and what is open. Card numbers and passwords are
removed. The note is saved in `handoff_notes/` on this PC and is not sent to anyone.

Test: `.venv\Scripts\python.exe 08_enhancements\test_guardrails.py`

## Questions the teacher may ask

- **How do reminders work without AI?** `plan.py` reads times such as "tomorrow at 9" with
  fixed patterns, so they are exact and instant. Rust looks for due reminders every 5 seconds.
- **Is it safe that Ultron writes code?** It is tested in the box first, you see it, and
  you decide. 10 break-out attempts are part of the tests. Still, no box is perfect.
- **Can a web page trick Ultron?** Its text is treated as information. Even if the model
  believed it, every suggested action still needs your click.
- **Why rules and not only the prompt?** A model may ignore its prompt. Code does not.
  The rules only know some English phrases, so the prompt is still needed for the rest.
- **Why is nobody contacted?** Ultron is a personal app without a support team. The user
  decides who gets the note.

- **How was the wake word made?** openWakeWord has no "Hey Ultron", so it was trained
  here. Seven computer voices said it in many ways, along with similar words and normal
  talk. Pitch, speed, noise and echo were varied. Google's speech embedding model turns
  sound into numbers, and a small network learned to tell them apart.
- **Is everything I say sent to Groq?** No. The wake word and Whisper run on this PC.
  Text goes on only if Whisper also reads the wake word at the start. This second check
  stops false alarms.
- **What is VAD?** Voice Activity Detection. It tells a voice from silence or noise every
  32 milliseconds. Volume alone would react to knocking.
- **Why does Ultron not interrupt itself?** The browser removes its voice from the
  microphone. If some is left, Ultron pauses, and a person keeps talking while an echo
  stops. It then goes on. After two such echoes, only the wake word interrupts.
- **Why 0.9 seconds?** Shorter cuts people off when they think. Longer feels slow.

## Test results (2026-12-24)

| Test | Result |
|---|---|
| "Hey Ultron" from two voices the network had never heard | 235 of 270 (87%) |
| Woke on similar words, such as "Hey Elton" | 10 of 300, before the Whisper check |
| Woke on normal talk | 0 of 128 |
| Listener with made-up conversations | 17/17 |
| Real app, simulated microphone: wake, stop, interrupt | Worked; paused after 0.4 to 0.6 s |
| Safety rules, near misses and the note | 21/21 (2026-12-25) |
| Tasks and reminders, web research, documents and abilities (2026-12-28) | 47/47, 13/13, 46/46 |
| Visual cards and advanced reasoning (2026-12-27) | 27/27 |
| Real app: learned currency conversion and used it | Worked, after one rejected draft |
| Processor use while waiting | About 5% of one core |

The final network was trained on all seven voices, so the 87% belongs to the version
trained without those two.

## Limits

- Cards about people and products were not tested with the real Wikipedia, because no contact was set.
- Reminders only work while the PC is on and Ultron is open.
- The judge of a new ability is also an AI, so check the test answer yourself.
- Only computer voices were used. Real people, accents and rooms can be harder.
- The word "stop" alone was missed in one of two app runs. The rule was then widened, but
  the app test was not repeated. "Hey Ultron, stop" or the button are the safe ways.
- The echo protection passed its own test, but was not checked with real speakers.
- After the last change, `train_wake.py` was not run again. The network in use comes
  from the version before, which trained the same way but took 8 minutes.
- Hands-free is off at first. When on, Windows shows that the microphone is in use.
