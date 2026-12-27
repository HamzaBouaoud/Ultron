# Step 3: Brain (n8n, LLM, memory and tools)

The app sends your words to an n8n webhook. An AI agent decides what to do and
returns the answer, plus the exact input and output of every tool it used.

## Try it

Start each of these in its own terminal. Ollama must also be running.

```powershell
service\start_service.cmd
```

```powershell
03_n8n_workflow\start_n8n.cmd
```

Then run the test:

```powershell
.venv\Scripts\python.exe 03_n8n_workflow\test_brain.py online
```

The app always sends `online`. Use `local` in this test to try the backup model alone. To show the backup live,
turn off Wi-Fi and ask a general question.

On a new PC, put the Groq key in `.env`, then run
`03_n8n_workflow\import_workflow.cmd` once, before starting n8n.
The editor is at `http://localhost:5678`; the workflow is called **Ultron brain**.

## The workflow

```mermaid
flowchart LR
  W[Voice request<br/>webhook] --> C[Check request] --> V{Is it valid?}
  V -->|yes| K{Does a safety<br/>rule answer?}
  K -->|yes| R
  K -->|no| WB{Asks for<br/>the web?}
  WB -->|yes| WS[Search the web] --> R
  WB -->|no| Q{Which model?}
  Q -->|online| P[Find passages] --> A[Ultron - online<br/>AI agent, Groq]
  Q -->|local| L[Look up documents] --> Y{Do they<br/>answer it?}
  A -->|failed| L
  Y -->|about Ultron,<br/>not found| N[Say it is not there] --> S
  Y -->|otherwise| B[Ultron - local<br/>AI agent]
  V -->|no| E1[Reject: 400]
  A -->|answer| S[Shape answer] --> R[Send answer]
  B -->|answer| S
  B -->|failed| E2[Report failure: 502]
  X[Shared memory and tools] -.-> A
  X -.-> B
```

Request: `{"message": "...", "session_id": "...", "mode": "online" or "local", "image_id": "optional, see step 6", "file": {"name": "...", "text": "..."}, "earlier": [{"you": "...", "ultron": "..."}], "last": "...", "skills": [...]}`

`earlier` is only used for a conversation reopened from History. `last` is the previous
exchange, so a web search understands "and tomorrow?". `skills` lists the learned abilities.

Response: `{"answer": "...", "session_id": "...", "model": "...", "used_backup": false, "sources": [...], "tool_calls": [...], "handoff": null}`

| Tool | What it does |
|---|---|
| `date_time` | Date and time in another city or country |
| `calculator` | Does exact arithmetic |
| `get_weather` | Finds the city, then gets its forecast from Open-Meteo (needs internet) |
| `offer_handoff` | Offers a note for a qualified person (online only; see step 8) |
| `save_task` | Saves a task in `storage/tasks.json` |
| `list_tasks` | Reads the saved tasks |
| `web_search` | Reads current web pages through Groq and returns the sources |
| `pc_control` | Suggests an action such as opening an app or writing a document; the app asks first |
| `use_skill` | Runs an ability that Ultron learned (see step 8) |
| `open_file` | Makes the app ask permission for a file; reads nothing itself (see step 7) |

With an image, the workflow loads it for Groq, or asks the service what the local
model sees. It then skips the document check. An expired image returns error 410.

## Questions the teacher may ask

- **How does the LLM decide to call a tool?** It receives each tool's name,
  description and inputs. It replies either with text or with a tool request. n8n
  runs the tool, gives the result back, and the LLM writes the answer. It can
  repeat this up to 6 times.
- **How does memory work?** n8n keeps the last 10 exchanges for each `session_id`
  and adds them to the prompt. The LLM itself remembers nothing. This is a
  sliding window, so older messages drop out. Restarting n8n clears it. Tool calls
  are saved too. With an older agent version they were not, and the local model
  copied that pattern and invented weather instead of calling the tool.
- **Why a calculator?** An LLM predicts likely text, so it can get large sums wrong.
  In testing, the local model said 347 x 29 was 9,963. The tool gives 10,063.
- **Why a production webhook?** `/webhook/ultron` works whenever the workflow is
  published. `/webhook-test/...` only works while testing in the editor.
- **What is temperature 0.4?** Lower values give steadier, less random answers.
- **Why the "instruct" model?** The first model wrote hidden reasoning before
  every reply. It used its whole 1,024-token limit on a hello and gave no answer.
- **Where are the credentials?** Not in `workflow.json`. The Groq key stays in
  `.env`, and `service/groq.py` adds it to each call, so n8n never holds it.
  `connections.json` holds only two local addresses, which are not secrets.
- **Why Groq?** It runs open models on chips made for fast answers, and speed matters
  in a conversation. `gpt-oss-120b` answers text. `qwen3.8-27b` answers when there is
  a picture, because the other one cannot see.
- **What if Groq fails or its free limit is reached?** Calls pass through
  `service/groq.py`, which waits 16 seconds at most. Each Groq model has its own limit,
  so `gpt-oss-20b` tries next. Then the workflow uses the local model, and the
  response says `used_backup: true`.
- **Why put the date in the prompt?** An earlier model invented a date from 2024 instead
  of using the tool. Now the real local date is part of its instructions.

- **Why is web search a fixed rule and also a tool?** A model may think that it knows the
  news. The node "Asks for the web?" makes the search certain when you ask for it.
- **Why keep connections open?** On this Wi-Fi, opening one sometimes took 3 to 7
  seconds. `service/web.py` reuses them and retries after 2 seconds.
- **Why fetch passages before each online answer?** Groq's model often answered questions
  about Ultron without searching. Now the workflow always searches first.

## Test results (2026-12-24)

The test asks 12 questions and sends 3 bad requests.

| Model | Result | Average answer |
|---|---|---|
| Groq | 15/15 on 2026-12-25, one of them by the local backup | 2.4 s |
| Gemini (used before Groq) | 15/15 | 6.5 s |
| Local | 15/15, three runs in a row | 1.5 to 4 s; about 4.7 s since step 4 added a document check |

With the online model blocked, the backup answered correctly. The first answer took about 13 s.

## Limits

- n8n keeps past runs, which can include messages and images, for about a day.
- If Groq fails after saving a task, the backup could save that task again.
- Groq's free plan listed 100 calls a day and 8,000 tokens a minute per model on
  2026-12-24. A question with a tool needs two calls. Quick questions one after another
  can reach the limit, and the smaller or local model then answers.
- Weather and Groq need internet. Do not send private information online.
