# Install list

Sizes were read from the download servers on 2026-12-24. "About" marks an estimate.

| Item | Source | Download | Needed for |
|---|---|---|---|
| Python 3.12.10 | python.org | 26 MB | AI service |
| Visual Studio Build Tools (C++ and Windows SDK) | Microsoft | 4 MB installer, then about 2-3 GB | Compiling Rust |
| Ollama | ollama.com | 2.0 GB | Local backup |
| qwen3-vl:4b-instruct | Ollama library | 3.1 GB | Backup LLM and images |
| nomic-embed-text | Ollama library | 262 MB | Document search |
| Whisper small | Hugging Face (Systran) | 461 MB | Speech to text |
| Piper voice ryan-high | Hugging Face (rhasspy) | 115 MB | Base voice |
| openWakeWord base models | GitHub (openWakeWord) | about 2 MB | Building the "Hey Ultron" wake word |
| n8n 2.50.20 | npm | about 1 GB with dependencies | Workflow |
| Python packages | PyPI | about 0.5 GB | AI service |
| Tauri and Rust crates | npm, crates.io | about 0.5 GB | Desktop app |

Total: about 10-11 GB.

## Where it is installed

Everything the project needs is on D:.

| Item | Location |
|---|---|
| Python, Rust, C++ compiler, Windows SDK, n8n | `D:\Ultron\tools` |
| Python packages | `D:\Ultron\.venv` |
| Whisper, Piper and wake word models | `D:\Ultron\models` |
| Ollama and its models | `D:\Ollama` and `D:\OllamaModels` |

Before building the Rust app, run `. D:\Ultron\tools\env.ps1` so it uses these tools.
