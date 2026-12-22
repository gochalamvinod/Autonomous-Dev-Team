import ast
import os
import subprocess
from pathlib import Path

from crewai.tools import tool

from safety import scan_codeshield

_project_dir = Path("generated_projects/default").resolve()


def set_project_dir(path: Path) -> None:
    """Restrict all agent file tools to the active project folder."""
    global _project_dir
    _project_dir = path.resolve()
    _project_dir.mkdir(parents=True, exist_ok=True)


def _safe_path(filename: str) -> Path:
    target = (_project_dir / filename).resolve()
    if _project_dir not in target.parents and target != _project_dir:
        raise ValueError(f"Blocked path outside project folder: {filename}")
    return target


@tool("write_file")
def write_file(filename: str, content: str) -> str:
    """Write a file (e.g. app.py or tests/test_app.py) inside the project folder."""
    target = _safe_path(filename)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return f"Saved {filename} ({len(content)} chars)"


@tool("read_file")
def read_file(filename: str) -> str:
    """Read a file inside the project folder."""
    target = _safe_path(filename)
    if not target.is_file():
        return f"File not found: {filename}"
    return target.read_text(encoding="utf-8")


@tool("list_files")
def list_files() -> str:
    """List all files currently saved in the project folder."""
    files = sorted(
        str(p.relative_to(_project_dir))
        for p in _project_dir.rglob("*")
        if p.is_file()
    )
    return "\n".join(files) if files else "(no files yet)"


@tool("check_python_syntax")
def check_python_syntax(filename: str) -> str:
    """Check a Python file for syntax errors safely without executing it."""
    target = _safe_path(filename)
    if not target.is_file():
        return f"File not found: {filename}"
    try:
        ast.parse(target.read_text(encoding="utf-8"))
        return f"OK: {filename} has valid Python syntax."
    except SyntaxError as exc:
        return f"SyntaxError in {filename}, line {exc.lineno}: {exc.msg}"


@tool("run_security_scan")
def run_security_scan(filename: str) -> str:
    """Scan a Python file with Meta PurpleLlama CodeShield in Docker."""
    target = _safe_path(filename)
    if not target.is_file():
        return f"File not found: {filename}"
    issues = scan_codeshield(target.read_text(encoding="utf-8"))
    return "\n".join(issues) if issues else f"OK: No CodeShield issues in {filename}."


@tool("run_pytest")
def run_pytest() -> str:
    """Run pytest inside an isolated, read-only, no-network Docker container."""
    image = os.getenv("PYTEST_IMAGE", "devteam-pytest")
    try:
        proc = subprocess.run(
            [
                "docker", "run", "--rm",
                "--network=none", "--read-only", "--tmpfs", "/tmp",
                "--memory=512m", "--cpus=1",
                "-e", "HOME=/tmp", "-e", "PYTHONDONTWRITEBYTECODE=1", "-e", "PYTHONPATH=/app",
                "-v", f"{_project_dir}:/app:ro",
                "-w", "/app",
                image, "-q", "--tb=short", "-o", "cache_dir=/tmp/.pytest_cache",
            ],
            text=True,
            capture_output=True,
            timeout=60,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
        return f"pytest skipped: {exc}"
    output = (proc.stdout + "\n" + proc.stderr).strip()
    return f"Exit code {proc.returncode}:\n{output}"
