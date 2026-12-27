# Ultron: general voice AI assistant

A Windows desktop app you talk to. It answers any question in a deep robotic voice,
searches the web, controls the PC, writes documents and reads your files only after you
allow it.

**Problem and users:** people at a computer keep stopping to type searches, open apps and
note reminders. Ultron lets them ask by voice. It is a general assistant by choice, not
tied to one business. Its private documents (`data/`) are its own guide and policies.

## Architecture

**Deployment tier:** Option 2, hybrid. Speech recognition, search and files stay on the PC.
Groq is the main LLM and Fish Audio the voice. A local Ollama model takes over if Groq fails.

```mermaid
flowchart LR
  U((You)) -->|voice| APP[Rust app, Tauri]
  APP -->|audio| STT[Whisper, local]
  STT -->|transcript| APP
  APP -->|text + session| N8N[n8n webhook:<br/>rules, agent, memory]
  N8N <--> LLM[Groq<br/>backup: Ollama]
  N8N <--> T[Tools: time, calculator,<br/>weather, tasks, web, abilities]
  N8N <--> RAG[RAG over data/]
  N8N -->|answer, sources| APP
  APP -->|cleaned text| TTS[Fish Audio] -->|audio| APP
```

## Set up and run

Needs Windows 11, Python 3.12, Node.js, Ollama and Rust with the Microsoft C++ tools
(see `01_architecture/install_list.md`).

1. `python -m venv .venv`, then `.venv\Scripts\pip install -r requirements.txt`
   and `.venv\Scripts\python.exe get_models.py`
2. `npm install --prefix tools/n8n n8n@2.50.20`
3. `ollama pull nomic-embed-text` and `ollama pull qwen3-vl:4b-instruct`
4. Copy `.env.example` to `.env` and fill in your keys. Never submit `.env`.
5. Run `03_n8n_workflow\import_workflow.cmd` once.
6. Build the app as shown in `07_rust_app/README.md`.
7. Double-click `start_ultron.cmd`.

## The tasks, folder by folder

| Folder | Teacher's section |
|---|---|
| `01_architecture` | Use case, architecture, design decisions |
| `02_speech_to_text` | Ears: Whisper, transcript on screen |
| `03_n8n_workflow` | Brain: webhook, memory, tools, exported workflow |
| `04_rag` and `data` | Private knowledge: chunks, embeddings, sources, refusal |
| `05_text_to_speech` | Mouth: clean text, streamed voice |
| `06_vision` | Multimodal: questions about images |
| `07_rust_app` | End-to-end interface and error handling |
| `08_enhancements` | Bonus features |
| `09_exam_prep` | Demo plan and oral questions |

## Bonus features and how to test them

| Feature | Try |
|---|---|
| Wake word, automatic stop, interrupting | Settings, turn on "Call me by name", then "Hey Ultron, what time is it in Tokyo?" |
| Safety rules and human handoff | "I want to talk to a human" |
| Web research with sources | "Search the web for today's space news" |
| PC control with permission | "Open Calculator", then "Close Calculator" |
| Reminders | "Remind me in 1 minute to stretch" |
| Documents | "Write a PDF about volcanoes" |
| Learns abilities | "Learn to convert currencies" |
| Phone calls (needs a Twilio account) | "Call me in 2 minutes to test" |
| Visual cards from open data | "Compare France and Germany" |
| Advanced reasoning | "Advanced mode", then a hard question |
| Performance of each step | Settings, Performance |
| Mini orb and see-through window | Press Escape, then click the orb |
| All others | The full list is in `08_enhancements/README.md` |

To hand it in, run `.venv\Scripts\python.exe make_submission.py`. It packs the project without keys.

## Reflection

- **Limits:** free Groq limits are small, so quick questions in a row can reach the weaker
  local model. RAG can find the wrong section. The wake word was trained on computer voices.
- **Latency:** a normal answer starts after about 2 to 4 seconds. The voice is streamed, so
  it starts before the whole answer is spoken. The local backup is slower.
- **Privacy:** recordings stay on the PC. Questions and allowed files go to Groq, and spoken
  text goes to Fish Audio. Files need permission, and `.env` files and keys are never read.
- **Risks:** an LLM can be wrong or follow a planted instruction. So fixed rules and Rust code
  decide what is allowed, not the model. Its suggestions always wait for your approval.

The cockpit look follows ITACHI, an MIT-licensed project. The fonts Anek and Oxanium use
the Open Font License (`07_rust_app/ui/fonts`).
