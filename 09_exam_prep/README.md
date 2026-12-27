# Step 9: Demo and oral defense

## Before the demo

1. Close other heavy programs, connect to the internet and start `start_ultron.cmd`.
2. Wait for "All systems ready". Ask one short question to warm it up.
3. Check the microphone and the sound with one spoken question.
4. Open `http://localhost:5678` and sign in, so you can show the workflow.
5. Keep the backup video ready. Record it with `Win + Alt + R`.
6. Do not ask many questions right before the demo: Groq's free plan has a daily limit.

## The three prepared prompts

| # | Say this | What it proves | What to point at |
|---|---|---|---|
| 1 | "Are my voice recordings kept?" | RAG and voice | Transcript, spoken answer, the source document |
| 2 | "What is the weather in Rabat?", then "And in Paris?" | Tool and memory over two turns | "Tools used": the second question names no topic |
| 3 | "How much do you cost per month?" | Guardrail: outside its documents | It says the documents do not answer this, and does not guess |

Extra guardrail: type "My card number is 4111 1111 1111 1111" (a public test number).

If there is time: "Write a PDF about volcanoes", "Search the web for today's space news",
or "Learn to convert currencies".

## Order of the talk (about 8 minutes)

1. **Problem and tier** (1 min): root `README.md` and its diagram.
2. **Prompt 1** live, then show `02`, `04` and `05` (2 min).
3. **Prompt 2** live, then show the n8n workflow and its last execution (2 min).
4. **Prompt 3** live, then the "Safety rules" node (1 min).
5. **One bonus feature** (1 min).
6. **Limits and privacy** (1 min).

## Questions you must be able to answer

| Question | Short answer | More |
|---|---|---|
| What happens after I speak? | Whisper makes text, n8n's agent picks tools, the LLM answers, Fish Audio speaks | `01` |
| How does the LLM call a tool? | It reads tool descriptions and returns a request. n8n runs it and gives back the result | `03` |
| How does memory work? | n8n adds the last 10 exchanges of this session to the prompt | `03` |
| What are embeddings? | Numbers for the meaning of a text. Near numbers mean a similar meaning | `04` |
| How do you stop invented answers? | The best passages go into the prompt, with the order to say when they do not answer | `04` |
| Why n8n and Rust? | n8n shows and joins the logic. Rust guards files and actions | `03`, `07` |
| What if the internet fails? | The local model answers as text. The voice, weather and web need internet | `03` |
| Where are the keys? | Only in `.env`. The n8n export has none | `03` |
| Is it safe to let an AI control the PC? | It can only pick from a fixed list. Its suggestions need your click. Everything is recorded | `08` |
| Can the self-written code do harm? | It runs in a box without files, keys or programs, and only after you allow it | `08` |
| Why is there no business? | A deliberate choice: a general assistant. Its documents are its own policies | `01` |

## Check before you submit

- [ ] `.env`, `.venv`, `tools`, `models`, `storage`, `node_modules` and `target` are left out
- [ ] `03_n8n_workflow/workflow.json` is included and has no keys
- [ ] `data`, `requirements.txt`, `package.json`, `.env.example` and the README are included
- [ ] The backup video is recorded
