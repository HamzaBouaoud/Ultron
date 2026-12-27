# Design decisions

| Choice | Why | Trade-off |
|---|---|---|
| Hybrid, not fully local | The GPU has 6 GB of memory; the brief suggests 8+ GB for full local | Needs internet for the best answers |
| Groq first | Fast, strong answers and image analysis | Free-tier limits; data goes to Groq |
| Fish Audio as the only voice | More expressive than the local voice | Answer text goes to Fish Audio; no speech without internet |
| Ollama backup | The demo can continue without Wi-Fi | Smaller model, weaker answers |
| RAG, not retraining | Documents can change at any time, and answers can cite a source | Bad retrieval gives a bad answer |
| Local Whisper | Free, and the voice recording stays on the PC | Uses CPU/GPU time |
| No Online/Local switch | Groq answers, and the local model steps in by itself | You cannot force a question to stay on the PC |
| New abilities run in a locked box | The model writes code, so it must not reach files or keys | Abilities can only do small things |
| Tauri | Real Rust app with a flexible HTML/JS screen | Needs Microsoft C++ build tools |
| n8n | Required by the brief; the workflow is easy to show | One more program to run |
| Custom "Hey Ultron" wake word | Matches the assistant's name | No ready-made model known, so it needs training or another detection method |

**Known grading risk:** the brief asks for a business problem and business
documents. This project is deliberately general, so points in the use-case and
RAG sections may be lost.
