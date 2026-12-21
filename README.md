# AI Software Development Team (CrewAI)

> **Status:** Development in progress

A simple Python multi-agent project using **CrewAI** and **Gemini** where five AI agents work together like a real dev team to plan, code, review, test, and fix software from your prompt.

## Problem Statement

Giving one big prompt to an AI usually gives messy code with missing checks, bugs, and no proper review or tests.

## Solution

Instead of one AI doing everything, I split the work across 5 CrewAI agents configured in YAML:

- **Project Manager** plans the project (and pauses so you can approve or tweak it first)
- **Developer** writes the Python code
- **Code Reviewer** checks for bugs, validation, and security issues
- **QA Tester** writes `pytest` tests and flags likely failures
- **Debugger** fixes issues automatically and re-runs review + tests (up to 3 tries)

It also checks Python syntax safely with `ast.parse()`, saves each project in its own folder under `generated_projects/`, and uses 4 Gemini fallback models (waiting 5 minutes between retry rounds if all fail, up to 3 rounds).

## Results

- Generates a full 5-file output (`01_project_plan.md` to `05_final_output.md`) for each project idea.
- Catches real review rejections (`CHANGES_REQUESTED`), failed test flags (`Tests: FAIL`), and Python syntax errors without running untrusted code.
- Tested fallback switching, 5-minute retry rounds, and automatic exit when models stay down (with mocked waits).
- Interactive prompts and human-in-the-loop plan approval work smoothly.

## Workflow

```text
Your Inputs
   │
   ▼
Project Manager ──► plan (you approve/edit)
   │
   ▼
Developer ──► Code Reviewer ──► QA Tester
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
│   ├── crew.py            # crew, Gemini fallback, fix loop
│   └── main.py            # prompts and runner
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
python src/main.py
```

Press **Enter** on any prompt to use the default Student Management API example.

## Next Steps

- File writer/reader tools
- Isolated `pytest` execution
- Simple Streamlit UI
