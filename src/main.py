import os
import re
from pathlib import Path

from dotenv import load_dotenv

from crew import DevTeamCrew
from safety import check_input


def ask(label: str, default: str) -> str:
    """Prompt the user with a default value when Enter is pressed."""
    value = input(f"{label} [{default}]: ").strip()
    return value or default


def slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "project"


def collect_project_input() -> tuple[str, Path, str]:
    """Collect structured project details and return (name, output_dir, requirement)."""
    print("Enter project details (press Enter to use the default in brackets):\n")
    name = ask("Project name", "Student Management API")
    description = ask("Description", "REST API to manage student records")
    features = ask(
        "Features (comma-separated)",
        "add/update/delete/list students, input validation, error handling",
    )
    stack = ask("Tech stack / notes", "Python, FastAPI, MongoDB")

    requirement = (
        f"Project Name: {name}\n"
        f"Description: {description}\n"
        f"Features: {features}\n"
        f"Tech Stack / Notes: {stack}\n"
    )
    return name, Path("generated_projects") / slugify(name), requirement


def main() -> None:
    load_dotenv()

    if not os.getenv("GEMINI_API_KEY"):
        raise SystemExit(
            "GEMINI_API_KEY is missing. Copy .env.example to .env and add your key."
        )

    name, output_dir, requirement = collect_project_input()

    try:
        check_input(requirement)
    except Exception as exc:
        raise SystemExit(f"Input blocked by Guardrails: {exc}")

    print(f"\nStarting AI Software Development Team for '{name}'...\n")
    DevTeamCrew().run_team(requirement, output_dir=output_dir, max_retries=3)

    print(f"\nDone! Outputs saved to {output_dir}/")


if __name__ == "__main__":
    main()
