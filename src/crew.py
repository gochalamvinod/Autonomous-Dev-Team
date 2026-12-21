import ast
import os
import re
import time
from pathlib import Path
from typing import Any

from crewai import Agent, Crew, LLM, Process, Task
from crewai.llms.base_llm import BaseLLM
from crewai.project import CrewBase, agent, crew, task
from crewai.utilities.message_utils import message_content_text
from pydantic import PrivateAttr

FINAL_OUTPUT = Path("generated_projects/05_final_output.md")
PYTHON_BLOCK_RE = re.compile(r"```python\s*(.*?)```", re.DOTALL | re.IGNORECASE)


def load_models() -> list[str]:
    """Read prioritized Gemini model list from GEMINI_MODELS in .env."""
    raw = os.getenv("GEMINI_MODELS", "")
    models = [m.strip() for m in raw.split(",") if m.strip()]
    if not models:
        raise ValueError(
            "GEMINI_MODELS is missing in .env. Copy .env.example to .env and set your models."
        )
    return models


def find_issues(code: str, review: str, tests: str) -> list[str]:
    """Detect Python syntax errors (safely, without executing code) and agent flags."""
    issues: list[str] = []
    for i, block in enumerate(PYTHON_BLOCK_RE.findall(code), start=1):
        try:
            ast.parse(block)
        except SyntaxError as exc:
            issues.append(f"Syntax error in Python block {i}, line {exc.lineno}: {exc.msg}")
    if "CHANGES_REQUESTED" in review.upper():
        issues.append("Code Reviewer requested changes.")
    if re.search(r"TESTS:\s*FAIL", tests, re.IGNORECASE):
        issues.append("QA Tester flagged failing tests or likely bugs.")
    return issues


class FallbackGeminiLLM(BaseLLM):
    """Tries GEMINI_MODELS in order; waits 5 min between rounds (max 3 rounds)."""

    models: list[str]
    temperature: float = 0.3
    retry_wait_seconds: int = 300
    max_rounds: int = 3
    _llms: list[LLM] = PrivateAttr(default_factory=list)

    def model_post_init(self, __context: Any) -> None:
        self._llms = [
            LLM(model=name, api_key=self.api_key, temperature=self.temperature)
            for name in self.models
        ]

    def call(self, messages: Any, **kwargs: Any) -> Any:
        last_error: Exception | None = None
        for round_num in range(1, self.max_rounds + 1):
            for index, (name, llm) in enumerate(zip(self.models, self._llms)):
                try:
                    result = llm.call(messages, **kwargs)
                    label = "Fallback" if index > 0 else "Primary"
                    print(f"[LLM] {label} succeeded (round {round_num}): {name}")
                    return result
                except Exception as exc:
                    last_error = exc
                    print(f"[LLM] {name} failed ({type(exc).__name__}), trying next...")

            if round_num < self.max_rounds:
                mins = self.retry_wait_seconds // 60
                print(
                    f"[LLM] All models failed (round {round_num}/{self.max_rounds}). "
                    f"Waiting {mins} min before retry..."
                )
                time.sleep(self.retry_wait_seconds)

        raise SystemExit(
            f"[LLM] All models failed after {self.max_rounds} rounds. "
            f"Stopping task. Last error: {last_error}"
        )

    def get_input_tokens_count(
        self, messages: Any, tools: Any = None, response_model: Any = None
    ) -> int:
        if isinstance(messages, str):
            chars = len(messages)
        else:
            chars = sum(len(message_content_text(m)) for m in messages)
        return (chars + 3) // 4

    def get_context_window_size(self) -> int:
        return self._llms[0].get_context_window_size()

    def supports_stop_words(self) -> bool:
        return self._llms[0].supports_stop_words()


@CrewBase
class DevTeamCrew:
    """Multi-agent software development team with YAML config and auto-fix loop."""

    agents_config = "config/agents.yaml"
    tasks_config = "config/tasks.yaml"

    def _llm(self) -> FallbackGeminiLLM:
        if not hasattr(self, "_cached_llm"):
            models = load_models()
            self._cached_llm = FallbackGeminiLLM(
                model=models[0],
                models=models,
                api_key=os.getenv("GEMINI_API_KEY"),
            )
        return self._cached_llm

    @agent
    def project_manager(self) -> Agent:
        return Agent(config=self.agents_config["project_manager"], llm=self._llm())

    @agent
    def developer(self) -> Agent:
        return Agent(config=self.agents_config["developer"], llm=self._llm())

    @agent
    def code_reviewer(self) -> Agent:
        return Agent(config=self.agents_config["code_reviewer"], llm=self._llm())

    @agent
    def tester(self) -> Agent:
        return Agent(config=self.agents_config["tester"], llm=self._llm())

    @agent
    def debugger(self) -> Agent:
        return Agent(config=self.agents_config["debugger"], llm=self._llm())

    @task
    def plan_task(self) -> Task:
        return Task(config=self.tasks_config["plan_task"])

    @task
    def develop_task(self) -> Task:
        return Task(config=self.tasks_config["develop_task"])

    @task
    def review_task(self) -> Task:
        return Task(config=self.tasks_config["review_task"])

    @task
    def test_task(self) -> Task:
        return Task(config=self.tasks_config["test_task"])

    @task
    def debug_task(self) -> Task:
        return Task(config=self.tasks_config["debug_task"])

    @crew
    def crew(self) -> Crew:
        return Crew(
            agents=[self.project_manager(), self.developer(), self.code_reviewer(), self.tester()],
            tasks=[self.plan_task(), self.develop_task(), self.review_task(), self.test_task()],
            process=Process.sequential,
            verbose=True,
        )

    def _run_fix_round(
        self, plan: str, code: str, feedback: str, out_dir: Path
    ) -> tuple[str, str, str]:
        """Re-code with Debugger, then re-run Reviewer and QA Tester."""
        fix = Task(
            description=self.tasks_config["debug_task"]["description"],
            expected_output=self.tasks_config["debug_task"]["expected_output"],
            agent=self.debugger(),
            output_file=str(out_dir / "05_final_output.md"),
        )
        re_review = Task(
            description=f"{self.tasks_config['review_task']['description']}\n\nProject plan:\n{{plan}}",
            expected_output=self.tasks_config["review_task"]["expected_output"],
            agent=self.code_reviewer(),
            context=[fix],
            output_file=str(out_dir / "03_code_review.md"),
        )
        re_test = Task(
            description=self.tasks_config["test_task"]["description"],
            expected_output=self.tasks_config["test_task"]["expected_output"],
            agent=self.tester(),
            context=[fix, re_review],
            output_file=str(out_dir / "04_test_suite.md"),
        )
        Crew(
            agents=[fix.agent, re_review.agent, re_test.agent],
            tasks=[fix, re_review, re_test],
            process=Process.sequential,
            verbose=True,
        ).kickoff(inputs={"plan": plan, "code": code, "feedback": feedback})
        return fix.output.raw, re_review.output.raw, re_test.output.raw

    def run_team(
        self, requirement: str, output_dir: Path | None = None, max_retries: int = 3
    ) -> None:
        """Run the team and automatically re-code if bugs are found (max 3 retries)."""
        out_dir = output_dir or Path("generated_projects")
        out_dir.mkdir(parents=True, exist_ok=True)
        final_file = out_dir / FINAL_OUTPUT.name

        initial = self.crew()
        for t in initial.tasks:
            if t.output_file:
                t.output_file = str(out_dir / Path(t.output_file).name)
        initial.kickoff(inputs={"requirement": requirement})

        plan = initial.tasks[0].output.raw
        code = initial.tasks[1].output.raw
        review = initial.tasks[2].output.raw
        tests = initial.tasks[3].output.raw
        issues = find_issues(code, review, tests)

        if not issues:
            final_file.write_text(code, encoding="utf-8")
            print("\nNo bugs found! Final output saved to", final_file)
            return

        for attempt in range(1, max_retries + 1):
            print(f"\n[Auto-Fix {attempt}/{max_retries}] Issues found:")
            for item in issues:
                print(" -", item)

            feedback = "\n".join(f"- {item}" for item in issues) + f"\n\nReview:\n{review}\n\nTests:\n{tests}"
            code, review, tests = self._run_fix_round(plan, code, feedback, out_dir)
            issues = find_issues(code, review, tests)

            if not issues:
                print(f"\n[Auto-Fix] Passed cleanly on attempt {attempt}!")
                return

        print(f"\n[Auto-Fix] Stopped after {max_retries} attempts. Remaining issues: {issues}")
