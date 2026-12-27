# Step 1: Architecture

This is the design. Later folders build it one part at a time.

## Problem and users

People who work at a computer keep stopping to type searches, open files and
switch apps. Ultron lets them ask by voice and hear a short answer. It is a
general assistant, not tied to one business.

## Pipeline

```mermaid
flowchart LR
  U((You)) -->|voice| APP[Rust app<br/>Tauri]
  APP -->|audio| STT[Whisper<br/>speech to text]
  STT -->|transcript| APP
  APP -->|text + session id| N8N[n8n webhook<br/>AI agent + memory]
  N8N <--> LLM[Groq<br/>backup: Ollama]
  N8N <--> TOOLS[Tools<br/>time, calculator, weather,<br/>tasks, web, PC, abilities]
  N8N <--> RAG[Document search]
  RAG <--> DB[(Embeddings<br/>of data/*.md)]
  N8N -->|answer + sources| APP
  APP -->|cleaned text| TTS[Fish Audio]
  TTS -->|audio| APP
  APP -->|voice| U
  FILES[Your files] -->|only if allowed| APP
```

## One question, step by step

1. The app records your voice.
2. Whisper turns it into text, and the app shows the transcript.
3. The app sends the text and a session id to the n8n webhook.
4. The n8n agent loads the recent conversation for that session.
5. The LLM reads the tool descriptions and decides: answer directly, call a
   tool, or search the documents.
6. n8n returns the answer with its sources and tool calls.
7. Markdown is removed so the text sounds natural.
8. Fish Audio creates the speech and the app plays it.

## Who does what

| Part | Job | Runs on |
|---|---|---|
| Tauri app (Rust) | Screen, microphone, file permission | Your PC |
| Python service, port 8765 | Whisper, embeddings, search | Your PC |
| n8n, port 5678 | Agent, memory, tools | Your PC |
| Groq | Main LLM and image analysis | Groq cloud |
| Fish Audio | Voice | Fish Audio cloud |
| Ollama, port 11434 | Backup LLM, images and embeddings | Your PC |

## Three kinds of answers

- **General question:** the LLM answers from its own knowledge.
- **Question about Ultron or its documents:** RAG finds the text, and the answer
  names the document. If the text is not there, Ultron says so and does not guess.
- **Web question:** if you ask for the web or for news, n8n always searches first. If that
  fails, Ultron says so. It never answers these from memory.

## Who decides

The model may suggest an action, but it never runs one. Rust checks each action against a
fixed list and asks you. Plain commands such as "open Calculator" need no model at all.

## File permission

- No file access at the start.
- You approve each file or folder, read-only, and can revoke it.
- Only the Rust code opens your files. n8n and Python never receive a path to
  open; they receive the text that Rust was allowed to read.
- Text from an allowed file goes to Groq, and the spoken answer to Fish Audio.

See [decisions.md](decisions.md) for the reasons behind each choice.
