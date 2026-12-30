<div align="center">

<img src="docs/images/globe.png" width="420" alt="Ultron's glowing red globe">

# ULTRON

**A voice AI assistant for Windows. Talk to it, and it answers in a deep robotic voice.**

It answers any question, searches the web, controls your PC, writes documents, sets reminders
and reads your files, but only after you allow it.

![Windows 11](https://img.shields.io/badge/Windows-11-d9381e)
![Rust](https://img.shields.io/badge/Rust-Tauri%202-d9381e)
![Python](https://img.shields.io/badge/Python-3.12-d9381e)
![n8n](https://img.shields.io/badge/n8n-2.50.20-d9381e)

[Photos](#photos) · [Features](#what-it-can-do) · [Requirements](#requirements) · [Install](#install) · [How to use](#how-to-use) · [Problems](#if-something-does-not-work) · [Privacy](#privacy-and-safety)

</div>

---

## Photos

**The main screen.** The globe moves with the voice. Answers about places come with a map and their source.

![Ultron answers where Marrakesh is, with a map](docs/images/place.png)

**Comparisons.** The numbers in the card come from open data, not from the language model.

![Ultron compares France and Germany](docs/images/compare.png)

**Answers from its own documents.** Ultron names the document, and Sources shows the passages it used.

![Ultron answers a question about voice recordings](docs/images/documents.png)

| Weather | Settings |
|---|---|
| ![Weather in Paris](docs/images/weather.png) | ![The settings window](docs/images/settings.png) |

## What it can do

| | Feature | Try this |
|---|---|---|
| 🎙️ | **Wake word.** Its own trained "Hey Ultron" network, running on your PC | "Hey Ultron, what time is it in Tokyo?" |
| 🌅 | **Opens by voice**, even when it is closed | Run `wake_on.cmd` once, then say "Hey Ultron" |
| 💬 | **Natural talking.** Your words appear as you speak. It stops listening when you do, and you can interrupt it | Speak during an answer |
| 🌍 | **Web research** with sources on screen | "Search the web for today's space news" |
| 🖥️ | **PC control**: apps, folders, websites, volume, media, lock | "Open Calculator" |
| 📄 | **Documents**: PDF, Word or text files on your desktop | "Write a PDF about volcanoes" |
| ⏰ | **Tasks and reminders**, spoken at the right time | "Remind me in 1 minute to stretch" |
| 🖼️ | **Images**: describes them and reads the text in them | Press *Add an image* |
| 📁 | **Your files**, only with your permission each time | Press *Add a file* |
| 📚 | **Document search (RAG)** with sources, over the `data` folder | "Are my voice recordings kept?" |
| 🧠 | **Learns abilities.** It writes a small program, tests it and asks you | "Learn to convert currencies" |
| 🗺️ | **Visual cards**: places, comparisons, weather, plans | "Compare France and Germany" |
| 🗣️ | **Talking face.** While Ultron speaks you see his face, and the mouth follows the voice. It needs a 3D model, see [the bonus guide](08_enhancements/README.md#the-talking-face) | Ask something |
| 🔮 | **Mini orb.** The window becomes a small globe above all programs | Press Minimise or Escape |
| 🔁 | **Backup brain.** A local model takes over if Groq does not answer | It happens by itself |
| 🎧 | **Discord calls.** Join a voice channel on your server, and Ultron joins you | See [the Discord guide](08_enhancements/discord/README.md) |
| 📊 | **Performance page** with the measured time of each step | Settings, Performance |

The full list, with the code behind each feature, is in
[08_enhancements](08_enhancements/README.md).

## How it works

```mermaid
flowchart LR
  U((You)) -->|voice| APP[Rust app, Tauri]
  APP -->|audio| STT[Whisper, on your PC]
  STT -->|transcript| APP
  APP -->|text + session| N8N[n8n webhook:<br/>rules, agent, memory]
  N8N <--> LLM[Groq<br/>backup: Ollama]
  N8N <--> T[Tools: time, calculator,<br/>weather, tasks, web, abilities]
  N8N <--> RAG[Search over data/]
  N8N -->|answer, sources| APP
  APP -->|cleaned text| TTS[Fish Audio] -->|audio| APP
```

1. The app records your voice, and **Whisper** turns it into text on your PC.
2. **n8n** gets the text. Fixed safety rules check it before any AI does.
3. The **language model** on Groq answers. It can use tools and search the documents.
4. **Fish Audio** speaks the answer. The sound starts before the whole answer is ready.

## Requirements

### Computer

| | Needed |
|---|---|
| System | Windows 11, 64-bit |
| Free disk space | About 11 GB |
| Internet | Yes, for the main brain, the voice, the weather and the web |
| Microphone and speakers | Yes. You can also type |
| Graphics card | Not required. A card with 6 GB makes the backup brain and images faster |

It was built and tested on one laptop with an RTX 4050 (6 GB). Other computers were not tested.

### Programs

| Program | Get it from | What for |
|---|---|---|
| Git | [git-scm.com](https://git-scm.com/download/win) | Downloading the project |
| Python 3.12 | [python.org](https://www.python.org/downloads/windows/) | Hearing, search, voice |
| Node.js 24 or newer | [nodejs.org](https://nodejs.org) | n8n and learned abilities |
| Ollama | [ollama.com](https://ollama.com/download) | Backup brain and document search |
| Rust | [rustup.rs](https://rustup.rs) | Building the app |
| Visual Studio Build Tools, with "Desktop development with C++" | [visualstudio.microsoft.com](https://visualstudio.microsoft.com/visual-cpp-build-tools/) | Building the app |

### Keys

| Key | Where | Needed |
|---|---|---|
| Groq API key | [console.groq.com/keys](https://console.groq.com/keys) | Yes. There is a free plan with limits |
| Fish Audio API key | [fish.audio](https://fish.audio/app/api-keys) | Yes, for the voice. Check their prices |
| Fish Audio voice ID | The end of a voice page's address on fish.audio | Yes |
| Discord bot token | [discord.com/developers](https://discord.com/developers/applications) | Only for calls on Discord. Free |

## Install

Open **PowerShell** and run these steps in order.

**1. Download the project**

```powershell
git clone https://github.com/HamzaBouaoud/Ultron.git
cd Ultron
```

**2. Install the Python packages**

```powershell
py -3.12 -m venv .venv
.venv\Scripts\pip install -r requirements.txt
```

**3. Download the speech models** (about 610 MB)

```powershell
.venv\Scripts\python.exe get_models.py
```

**4. Install n8n** inside the project

```powershell
npm install --prefix tools/n8n n8n@2.50.20
```

**5. Download the local models** (about 3.4 GB)

```powershell
ollama pull nomic-embed-text
ollama pull qwen3-vl:4b-instruct
```

**6. Add your keys**

```powershell
copy .env.example .env
notepad .env
```

Fill in `GROQ_API_KEY`, `FISH_API_KEY` and `FISH_MODEL_ID`, then save. Leave the rest as it is.

> [!WARNING]
> Never upload or share your `.env` file. Git already ignores it.

**7. Load the workflow into n8n.** Do this once, while n8n is closed.

```powershell
03_n8n_workflow\import_workflow.cmd
```

**8. Build the app.** The first time takes several minutes.

```powershell
.\build_exe.cmd
```

This makes `Ultron.exe` in the project folder. Leave it there: it needs the other files.

**9. Start Ultron**

```powershell
.\Ultron.exe
```

## How to use

### Start and stop

- **Start:** double-click `Ultron.exe`. It also starts the service, n8n, the local model and Discord,
  without extra windows. `start_ultron.cmd` does the same and shows them. The brain can need
  up to a minute more.
- **Keep the small windows open.** Three minimized windows start with Ultron: the voice service, n8n
  and Ollama, if it was not running yet. Ultron cannot answer without them.
- **Stop:** press Close, next to Minimise. It also stops the service, n8n, the local model and Discord.
  Only the "Hey Ultron" listener stays on. Alt+F4 makes the mini orb first. Without the app, run `stop_ultron.cmd`.

### Open it with your voice

Double-click `wake_on.cmd` once. From then on, **"Hey Ultron" opens Ultron even when it is closed**. The
window appears after about 10 seconds, and the brain is ready up to a minute later. It can also start
with Windows, if you answer Y. `wake_off.cmd` turns it all off.

A small hidden program listens for the name on your PC. Nothing is saved or sent, and it lets go of the
microphone while Ultron is open. It cannot switch on a PC that is off or asleep.

### Talk

1. Press the **globe** or **Talk**, and speak. It stops listening when you stop talking.
2. For hands-free use, open **Settings, Start** and turn on **Call me by name**. Then say **"Hey Ultron"**
   followed by your question.
3. You can also type in the box at the bottom.

Each answer has **Copy** and **Replay** buttons. *Sources* and *Tools used* show where an answer came from.

### Call it on Discord

Set it up once with [the Discord guide](08_enhancements/discord/README.md). Then join a voice channel on your
server, from your PC or phone. Ultron joins, listens only to you and answers. Your PC must be on.

| In the call | What Ultron does |
|---|---|
| You are alone with it | It answers everything you say |
| Other people are there | It answers only you, and only after "Hey Ultron" |
| "Stop" / "Goodbye" | It stops speaking / it leaves the call |

### Keys that work in every program

| Key | What it does |
|---|---|
| Ctrl+Alt+V | Talk. Press it again when you have finished |
| Ctrl+Alt+Space | Type (Ctrl+Alt+I if another program uses it) |
| Ctrl+Alt+H | Open Ultron, or make it the mini orb |
| Ctrl+Alt+X | Close everything and stop speaking |
| Ctrl+Alt+Y / Ctrl+Alt+N | Yes or no when Ultron asks for permission |
| Ctrl+Alt+End | Emergency stop. Say "resume" to go on |

### Things to say

| Say | What happens |
|---|---|
| "Brief me" | Greeting, today's plan and the state of your PC |
| "Focus on maths for 25 minutes" | A timer and a calm screen |
| "Advanced mode" / "standard mode" | The model thinks longer, or normally again |
| "Save that as a Word document" | The last answer becomes a file on your desktop |
| "Minimize" | The window becomes the mini orb |
| "I want to talk to a human" | Ultron offers to write a note for a person |

### Settings

| Section | What you can change |
|---|---|
| Start | Your name, work and city, hands-free, and the list of keys |
| Voice, Brain | How it speaks and thinks |
| Screen, Panels | Movement, background, clicks through the window, which panels you see |
| Files, Abilities | What it may read, and what it has learned |
| Performance | How long hearing, thinking and speaking take |
| History, Actions | Saved conversations, and everything it did on your PC |

## If something does not work

| Problem | Try this |
|---|---|
| "The app is not built yet" | Do step 8 of the installation |
| "Something did not start" | Read the files in `storage\logs` |
| "Brain is off", or no answer | Check that the small windows are still open, then start Ultron again |
| It answers but does not speak | Check `FISH_API_KEY` and `FISH_MODEL_ID` in `.env`, and your Fish Audio balance |
| Answers became slower or weaker | Groq's free limit may be used up. The backup brain answers until it resets |
| "Whisper model not found" | Run `get_models.py` again |
| "Hey Ultron" does not open it | Teach it your voice with `teach_ultron.cmd`, or read `storage\logs\waker.log` |
| It does not react to "Hey Ultron" while it is open | Turn on *Call me by name* and allow the microphone in Windows |
| Cargo cannot find `link.exe` | Install the C++ part of Visual Studio Build Tools |

## Privacy and safety

| Stays on your PC | Leaves your PC |
|---|---|
| Voice recordings, which are not kept | The text of your questions, to Groq |
| Saved conversations and tasks | Files and images you allow, to Groq |
| The action record | The spoken text, to Fish Audio |
| Your keys, in `.env` | Search words, places and names of cities, to web and weather services |

- **It asks first.** Reading a file or closing a program waits for your click.
- **It cannot do everything.** Rust only allows a fixed list of actions. There is no command to delete,
  buy or install.
- **Some files are never read:** `.env` files, private keys and browser password files.
- **Learned abilities** run in a locked box without access to files or programs. You see the code first.

## Folders

| Folder | What is inside |
|---|---|
| [01_architecture](01_architecture/README.md) | The idea and the design decisions |
| [02_speech_to_text](02_speech_to_text/README.md) | Whisper |
| [03_n8n_workflow](03_n8n_workflow/README.md) | The workflow: rules, memory and tools |
| [04_rag](04_rag/README.md) and [data](data) | Document search, and the documents |
| [05_text_to_speech](05_text_to_speech/README.md) | The voice |
| [06_vision](06_vision/README.md) | Images |
| [07_rust_app](07_rust_app/README.md) | The Windows app |
| [08_enhancements](08_enhancements/README.md) | Every extra feature |
| `service` | The local service that joins the parts |

## Tests

```powershell
.venv\Scripts\python.exe 02_speech_to_text\test_stt.py
.venv\Scripts\python.exe 04_rag\test_rag.py
.venv\Scripts\python.exe 08_enhancements\test_guardrails.py
cd 07_rust_app\src-tauri; cargo test
```

Each folder has its own tests, and its README shows the results. Some of them use your Groq limit.

## Known limits

- A language model can be wrong. Check important answers.
- The wake word was trained on computer voices, so real accents can be harder for it.
- Ultron understands and speaks English.
- On real Discord, only joining and leaving a call was tested so far. Talking was tested with recorded
  questions, without Discord.
- A normal answer starts after about 2 to 5 seconds.

## Credits

- The cockpit look follows **ITACHI**, an MIT-licensed project.
- Built with [Tauri](https://tauri.app), [n8n](https://n8n.io), [faster-whisper](https://github.com/SYSTRAN/faster-whisper),
  [openWakeWord](https://github.com/dscripka/openWakeWord), [Ollama](https://ollama.com), [Groq](https://groq.com)
  and [Fish Audio](https://fish.audio).
- Data: [Open-Meteo](https://open-meteo.com), GeoNames and © [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors.
- Fonts: Anek and Oxanium, under the Open Font License.

This is a student project for the course *AI Technologies for Business Applications*. Ultron is a
Marvel character. This project is not connected to or approved by Marvel.
