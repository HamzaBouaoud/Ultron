# Step 4: Private knowledge (RAG)

RAG means Retrieval-Augmented Generation: find the right text first, then let the
LLM answer from it. The documents are the `.md` and `.txt` files in `data/`.

## Try it

Ollama must be running. This tests the search alone:

```powershell
.venv\Scripts\python.exe 04_rag\test_rag.py
```

With the service and n8n running, this tests spoken-style answers (`online` or `local`):

```powershell
.venv\Scripts\python.exe 04_rag\test_answers.py online
```

This measures the local model's check on 69 questions:

```powershell
.venv\Scripts\python.exe 04_rag\test_check.py
```

To add knowledge, put a file in `data/`. The index rebuilds at the next question.

## How it works

```mermaid
flowchart LR
  D[data/*.md] --> C[Split by heading<br/>18 chunks] --> E[Embeddings<br/>nomic-embed-text] --> I[(storage/index.json)]
  Q[Question] --> EQ[Embedding] --> S[Compare, keep best 3]
  I --> S
  S --> G[Groq: gets the<br/>closest passages]
  S --> K[Local: always searches,<br/>then a check]
  K -->|sentence found| L[Local model answers]
  K -->|no sentence| N[Fixed refusal]
```

| Setting | Value | Why |
|---|---|---|
| Chunk | One section, at most 120 words | A section covers one idea. Current ones have 13 to 46 words |
| Overlap | 25 words | Only used when a long section must be split |
| Top-k | 3 | The right section was in the top 3 for all 17 test questions |
| Cut-off | 0.55 | The weakest right match scored 0.575 |

## Questions the teacher may ask

- **Why RAG and not retraining?** Documents can change in seconds, answers can name
  their source, and it needs no training hardware.
- **What is an embedding?** A list of 768 numbers that represents meaning. Texts with
  similar meaning have vectors that point in similar directions. Cosine similarity
  measures that.
- **What if the answer is not in the documents?** Ultron says so. A cut-off alone is
  not enough: "How much does Ultron cost?" scores 0.647, higher than some real
  matches, because it is about Ultron. The answer still is not there.
- **Why do the two models work differently?** Neither model searched reliably when
  search was a tool, so the workflow always searches first. The large online model
  gets the passages and decides if they help. The small local model invented facts, so it must first copy the sentence that answers
  the question. Code checks that the sentence is really in a document. If not, n8n
  sends a fixed refusal and the model never gets to guess.
- **Why no vector database?** Comparing 18 chunks takes almost no time. A database is
  useful for many thousands.
- **How does this fit speech?** Answers are short and name one source aloud. The
  passages are returned in `sources`, for cards on the screen.

## Test results (2026-12-24)

| Test | Result |
|---|---|
| Right section in the top 3 | 21/21 (in first place: 17/21), 2026-12-25 |
| Local check, all questions | 63/69 |
| Local check, questions written last and never used for tuning | 17/17 |
| Full answers through n8n | Groq 12/13 (2026-12-25; one right answer named no document), local 13/13 (2026-12-24, older documents) |

## Limits

- The check adds about 2 seconds to every local answer.
- The local check still misjudges some questions, such as "Do you have a warranty?".
- Some check rules match English words, so they only work in English.
- The documents describe the finished app. Image and file features come in later steps.
