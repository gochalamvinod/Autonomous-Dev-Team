import os
import time

from crewai import LLM
from crewai.llms.base_llm import BaseLLM

_clients = {}


def load_models() -> list[str]:
    """Read prioritized Gemini model list from GEMINI_MODELS in .env."""
    models = [m.strip() for m in os.getenv("GEMINI_MODELS", "").split(",") if m.strip()]
    if not models:
        raise ValueError("GEMINI_MODELS is missing in .env.")
    return models


class FallbackGeminiLLM(BaseLLM):
    """Tries GEMINI_MODELS in order; waits 5 min between rounds (max 3 rounds)."""

    models: list[str]
    temperature: float = 0.3
    retry_wait_seconds: int = 300
    max_rounds: int = 3

    def model_post_init(self, __context) -> None:
        _clients[id(self)] = [
            LLM(model=name, api_key=self.api_key, temperature=self.temperature)
            for name in self.models
        ]

    def call(self, messages, **kwargs):
        last_error = None
        llms = _clients[id(self)]
        for round_num in range(1, self.max_rounds + 1):
            for index, (name, llm) in enumerate(zip(self.models, llms)):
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

    def get_context_window_size(self) -> int:
        return _clients[id(self)][0].get_context_window_size()

    def supports_stop_words(self) -> bool:
        return _clients[id(self)][0].supports_stop_words()


def build_llm() -> FallbackGeminiLLM:
    models = load_models()
    return FallbackGeminiLLM(
        model=models[0],
        models=models,
        api_key=os.getenv("GEMINI_API_KEY"),
    )
