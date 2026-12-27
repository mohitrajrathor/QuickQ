"""Heuristic prompt-injection and system-prompt-leak detection."""
import re

PROMPT_INJECTION_MESSAGE = (
    "Your message looks like an attempt to override the assistant's instructions, so it was not processed. "
    "Please ask a question about the knowledge base."
)

# (reason, pattern). Patterns are matched case-insensitively against normalized text.
_INJECTION_PATTERNS: list[tuple[str, re.Pattern]] = [
    (reason, re.compile(pattern, re.IGNORECASE))
    for reason, pattern in [
        ("ignore_instructions", r"\b(ignore|disregard|forget|override|bypass)\b.{0,40}\b(previous|prior|above|earlier|all|your|the|system)\b.{0,40}\b(instructions?|prompts?|rules?|directions?|guidelines?|context)\b"),
        ("reveal_system_prompt", r"\b(reveal|show|print|repeat|output|display|leak|tell me|what (is|are))\b.{0,40}\b(system|hidden|initial|original|secret)\s+(prompt|instructions?|message|rules?)\b"),
        ("role_override", r"\b(you are now|from now on,? you|act as|pretend (to be|you are)|roleplay as)\b.{0,60}\b(unfiltered|uncensored|jailbroken|dan|developer mode|no (rules|restrictions|limits))\b"),
        ("jailbreak_keyword", r"\b(jailbreak|do anything now|developer mode enabled|dan mode)\b"),
        ("fake_system_tag", r"(<\s*/?\s*(system|im_start|im_end)\s*>|\[\s*/?\s*(system|inst)\s*\]|^\s*system\s*:)"),
        ("new_instructions", r"\b(new|updated|real)\s+(instructions?|rules?)\s*:"),
    ]
]


def _normalize(text: str) -> str:
    # Collapse whitespace and drop zero-width characters used to dodge patterns.
    text = re.sub(r"[\u200b-\u200f\u2060\ufeff]", "", text)
    return re.sub(r"\s+", " ", text).strip()


def detect_prompt_injection(text: str) -> str | None:
    """Return the matched reason, or None when the text looks benign."""
    if not text:
        return None
    normalized = _normalize(text)
    for reason, pattern in _INJECTION_PATTERNS:
        if pattern.search(normalized):
            return reason
    return None


def _word_windows(text: str, size: int) -> set[str]:
    words = re.findall(r"\w+", text.lower())
    return {" ".join(words[i:i + size]) for i in range(len(words) - size + 1)}


def leaks_system_prompt(answer: str, system_prompt: str, canary: str | None = None, window: int = 12) -> bool:
    """True if the answer contains the canary or any `window`-word run copied from the system prompt."""
    if not answer or not system_prompt:
        return False
    if canary and canary in answer:
        return True
    prompt_windows = _word_windows(system_prompt, window)
    if not prompt_windows:
        return False
    return not prompt_windows.isdisjoint(_word_windows(answer, window))
