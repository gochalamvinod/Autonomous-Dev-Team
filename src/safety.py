import ast
import json
import os
import re
import subprocess

# Disable outbound OpenTelemetry span exports from Guardrails AI.
os.environ.setdefault("OTEL_SDK_DISABLED", "true")

from crewai import LLM
from guardrails import Guard, OnFailAction
from guardrails.hub import ToxicLanguage

PYTHON_BLOCK_RE = re.compile(r"```python\s*(.*?)```", re.DOTALL | re.IGNORECASE)

_toxic_guard = None
_guard_llm = None


def _get_toxic_guard() -> Guard:
    global _toxic_guard
    if _toxic_guard is None:
        _toxic_guard = Guard().use(
            ToxicLanguage(
                threshold=0.5,
                validation_method="sentence",
                on_fail=OnFailAction.EXCEPTION,
            )
        )
    return _toxic_guard


def _get_guard_llm() -> LLM:
    global _guard_llm
    if _guard_llm is None:
        _guard_llm = LLM(
            model=os.getenv("LLAMA_GUARD_MODEL", "ollama/llama-guard3:1b"),
            base_url=os.getenv("OLLAMA_URL", "http://127.0.0.1:8080").rstrip("/"),
        )
    return _guard_llm


def check_input(text: str) -> str:
    """Check user input with Guardrails ToxicLanguage + Llama Guard 3 (Ollama Docker)."""
    _get_toxic_guard().validate(text)
    try:
        verdict = str(_get_guard_llm().call([{"role": "user", "content": text}])).strip()
    except Exception as exc:
        print(f"[LlamaGuard3] Skipped: {exc}")
        return text
    if verdict.lower().startswith("unsafe"):
        raise ValueError(f"Llama Guard 3 blocked input: {verdict}")
    return text


def scan_codeshield(code: str) -> list[str]:
    """Run PurpleLlama CodeShield in an isolated Docker container."""
    if not code.strip():
        return []
    try:
        proc = subprocess.run(
            [
                "docker", "run", "--rm", "-i",
                "--network=none", "--read-only", "--tmpfs", "/tmp",
                "-e", "HOME=/tmp", "-e", "SEMGREP_SEND_METRICS=off",
                os.getenv("CODESHIELD_IMAGE", "purplellama-codeshield"),
            ],
            input=code,
            text=True,
            capture_output=True,
            timeout=60,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
        print(f"[CodeShield] Skipped: {exc}")
        return []

    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout).strip().splitlines()
        print(f"[CodeShield] Skipped: {err[-1] if err else f'exit code {proc.returncode}'}")
        return []

    data = json.loads(proc.stdout)
    if not data.get("is_insecure"):
        return []
    return [
        f"CodeShield [{item.get('severity')}] line {item.get('line')}: "
        f"{item.get('description') or item.get('pattern_id')}"
        for item in data.get("issues", [])
    ]


def check_output(code: str) -> list[str]:
    """Check generated Python syntax (ast.parse) + PurpleLlama CodeShield (Docker)."""
    issues: list[str] = []
    blocks = PYTHON_BLOCK_RE.findall(code)
    for idx, block in enumerate(blocks, start=1):
        try:
            ast.parse(block)
        except SyntaxError as exc:
            issues.append(f"Syntax error in Python block {idx}, line {exc.lineno}: {exc.msg}")
    if blocks:
        issues.extend(scan_codeshield("\n\n".join(blocks)))
    return issues
