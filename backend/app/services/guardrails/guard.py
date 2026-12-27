"""Input/output guardrail checks driven by platform settings."""
import asyncio
from dataclasses import dataclass

from app.core.config import settings
from app.services.guardrails.classifier import (
    UNSAFE_INPUT_MESSAGE,
    UNSAFE_OUTPUT_MESSAGE,
    get_guardrails_classifier,
)
from app.services.guardrails.injection import (
    PROMPT_INJECTION_MESSAGE,
    detect_prompt_injection,
    leaks_system_prompt,
)
from app.services.guardrails.prompt_guard import injection_score

SYSTEM_PROMPT_LEAK_MESSAGE = "The response was withheld because it exposed internal configuration."


@dataclass
class GuardResult:
    blocked: bool = False
    reason: str | None = None
    message: str | None = None


@dataclass
class GuardConfig:
    enabled: bool = True
    toxicity_threshold: float = 0.7
    prompt_injection_enabled: bool = True


async def _is_toxic(text: str, threshold: float) -> bool:
    classifier = get_guardrails_classifier()
    return not await asyncio.to_thread(classifier.is_safe, text, threshold)


async def check_input(text: str, config: GuardConfig, history: list[str] | None = None) -> GuardResult:
    """Injection heuristics run on the message and client-supplied history; toxicity on the message."""
    if not config.enabled:
        return GuardResult()
    if config.prompt_injection_enabled:
        for candidate in [text, *(history or [])]:
            reason = detect_prompt_injection(candidate)
            if reason:
                return GuardResult(True, f"prompt_injection:{reason}", PROMPT_INJECTION_MESSAGE)
        score = await injection_score(text)
        if score is not None and score >= settings.PROMPT_GUARD_THRESHOLD:
            return GuardResult(True, "prompt_injection:classifier", PROMPT_INJECTION_MESSAGE)
    if await _is_toxic(text, config.toxicity_threshold):
        return GuardResult(True, "toxicity", UNSAFE_INPUT_MESSAGE)
    return GuardResult()


def check_output_leak(answer: str, system_prompt: str, canary: str, config: GuardConfig) -> GuardResult:
    """Cheap synchronous check, safe to run on partial streamed text."""
    if not config.enabled or not leaks_system_prompt(answer, system_prompt, canary):
        return GuardResult()
    return GuardResult(True, "system_prompt_leak", SYSTEM_PROMPT_LEAK_MESSAGE)


async def check_output(answer: str, system_prompt: str, canary: str, config: GuardConfig) -> GuardResult:
    leak = check_output_leak(answer, system_prompt, canary, config)
    if leak.blocked or not config.enabled:
        return leak
    if await _is_toxic(answer, config.toxicity_threshold):
        return GuardResult(True, "toxicity", UNSAFE_OUTPUT_MESSAGE)
    return GuardResult()
