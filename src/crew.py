import re
from pathlib import Path

from crewai import Agent, Crew, Process, Task
from crewai.project import CrewBase, agent, crew, task

from llm import build_llm
from safety import check_output
import tools

FINAL_OUTPUT = Path("generated_projects/05_final_output.md")


def find_issues(code: str, review: str, tests: str) -> list[str]:
    """Run Guardrails/CodeShield checks plus reviewer and tester verdicts."""
    issues = check_output(code)
    if "CHANGES_REQUESTED" in review.upper():
        issues.append("Code Reviewer requested changes.")
    if re.search(r"TESTS:\s*FAIL", tests, re.IGNORECASE):
        issues.append("QA Tester flagged failing tests or likely bugs.")
    return issues


@CrewBase
class DevTeamCrew:
    """Multi-agent software development team with YAML config and auto-fix loop."""

    agents_config = "config/agents.yaml"
    tasks_config = "config/tasks.yaml"

    def _llm(self):
        if not hasattr(self, "_cached_llm"):
            self._cached_llm = build_llm()
        return self._cached_llm

    @agent
    def project_manager(self) -> Agent:
        return Agent(
            config=self.agents_config["project_manager"],
            llm=self._llm(),
            tools=[tools.list_files, tools.read_file],
        )

    @agent
    def developer(self) -> Agent:
        return Agent(
            config=self.agents_config["developer"],
            llm=self._llm(),
            tools=[
                tools.write_file,
                tools.read_file,
                tools.list_files,
                tools.check_python_syntax,
            ],
        )

    @agent
    def code_reviewer(self) -> Agent:
        return Agent(
            config=self.agents_config["code_reviewer"],
            llm=self._llm(),
            tools=[
                tools.read_file,
                tools.list_files,
                tools.check_python_syntax,
                tools.run_security_scan,
            ],
        )

    @agent
    def tester(self) -> Agent:
        return Agent(
            config=self.agents_config["tester"],
            llm=self._llm(),
            tools=[
                tools.write_file,
                tools.read_file,
                tools.list_files,
                tools.run_pytest,
            ],
        )

    @agent
    def debugger(self) -> Agent:
        return Agent(
            config=self.agents_config["debugger"],
            llm=self._llm(),
            tools=[
                tools.read_file,
                tools.write_file,
                tools.list_files,
                tools.check_python_syntax,
                tools.run_pytest,
            ],
        )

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
        tools.set_project_dir(out_dir)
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
