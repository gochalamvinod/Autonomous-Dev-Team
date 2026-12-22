# Autonomous Dev Team (CrewAI)

> **Status:** In Progress

A simple Python multi-agent project using **CrewAI** and **Gemini** where five AI agents work together like a real dev team to plan, code, review, test, and fix software from your prompt.

## Problem Statement

Giving one big prompt to an AI usually gives messy code with missing checks, bugs, security issues, and no proper review or tests.

## Solution

I split the work across 5 CrewAI agents configured in YAML, with real tools and safety checks:

- **Project Manager** plans the project (and pauses for your approval before coding starts)
- **Developer** writes Python files using `write_file`
- **Code Reviewer** reads files and runs **PurpleLlama CodeShield** (multi-language) in Docker
- **QA Tester** writes `pytest` tests and runs them in an isolated Docker container
- **Debugger** fixes issues automatically and re-runs review + tests (up to 3 tries)

User prompts are checked with **Guardrails AI** (`ToxicLanguage`) and **Llama Guard 3** via `crewai.LLM` running in **Ollama Docker** (`http://127.0.0.1:8080`). For reliability, `src/llm.py` uses `gemini-3.5-flash-lite` plus 4 fallback models, waiting 5 minutes between retry rounds (up to 3 rounds).

## Results

- All 5 agents carry real CrewAI `@tool`s locked inside `generated_projects/<project-name>/` (path traversal blocked).
- Verified live input safety: clean project prompts pass, toxic text is blocked by `ToxicLanguage`, and harmful prompts are blocked by `llama-guard3:1b` (`unsafe S1`).
- Verified live isolated Docker tools: CodeShield caught weak `MD5` usage (`--network=none`, `--read-only`; wrapper matches Python, Java, JS/TS, C/C++, C#, PHP, Rust), and `pytest` returned real pass/fail exit codes (`0` and `1`).
- Verified Gemini fallback switching, two 5-minute retry rounds before exiting (mocked waits), structured CLI prompts, and human-in-the-loop plan approval.

## Workflow

```text
Your Inputs
   │
   ▼
Guardrails AI (ToxicLanguage) + Llama Guard 3 (Ollama Docker)
   │
   ▼
Project Manager ──► plan (you approve/edit)
   │
   ▼
Developer ──► Code Reviewer (+ CodeShield) ──► QA Tester (+ Docker pytest)
   │
   ▼
Any bugs? ──(yes, max 3x)──► Debugger fixes & re-checks
   │
  (no)
   ▼
generated_projects/<project-name>/05_final_output.md
```

## Structure

```text
├── src/
│   ├── config/
│   │   ├── agents.yaml    # 5 agent roles
│   │   └── tasks.yaml     # tasks + human_input
│   ├── crew.py            # crew and auto-fix loop
│   ├── llm.py             # Gemini fallback with 5-min retries
│   ├── safety.py          # ToxicLanguage + Llama Guard 3 + CodeShield
│   ├── tools.py           # file, CodeShield, Docker pytest tools
│   └── main.py            # prompts and runner
├── docker/
│   ├── codeshield/        # PurpleLlama CodeShield container
│   └── pytest/            # isolated pytest runner container
├── docker-compose.yml     # Ollama container on 127.0.0.1:8080
├── generated_projects/    # saved outputs
├── .env.example
├── requirements.txt
└── README.md
```

## Quick Start

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
Copy-Item .env.example .env   # add your GEMINI_API_KEY

# Start Docker Desktop first, then:
docker compose up -d
docker exec ollama-llama-guard ollama pull llama-guard3:1b
docker build -t purplellama-codeshield docker/codeshield
docker build -t devteam-pytest docker/pytest

python src/main.py
```

Press **Enter** on any prompt to use the default Student Management API example. If Docker isn't running, Llama Guard 3, CodeShield, and `pytest` are skipped with a message while the rest still runs.

*(Note: `llama-guard3:1b` is used by default to fit 8 GB RAM / 4 GB VRAM. `devteam-pytest` ships with `pytest` only — add extra packages like `fastapi` or `flask` to `docker/pytest/Dockerfile` if your generated tests import them.)*

## Future Implementations

- **MCP connections** for external tools and integrations
- **Self-spawning agents** that spin up extra helper agents based on task needs
- Optional packages inside `devteam-pytest` for API projects
- Simple Streamlit UI
