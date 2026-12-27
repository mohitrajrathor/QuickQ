"""Normalise citation markers to the ASCII [n] form the clients render.

gpt-oss models often cite with full-width brackets (【1】, ［1］) or the browsing style
【1†L3-L5】. The renderer and evals only understand [n], so the generator rewrites
them before any text is released.
"""
import re

_CITATION_VARIANT = re.compile(r"[【［]\s*(\d{1,2})\s*(?:†[^】］\n]{0,40})?[】］]")
# An opening full-width bracket that has not been closed yet (the rest may arrive in the next token).
_PENDING_CITATION = re.compile(r"[【［][^】］\n]{0,45}$")


def normalize_citations(text: str) -> str:
    return _CITATION_VARIANT.sub(r"[\1]", text)


def split_pending_citation(text: str) -> tuple[str, str]:
    """Split text into (ready, pending) where pending is a trailing, still-open citation."""
    match = _PENDING_CITATION.search(text)
    if not match:
        return text, ""
    return text[: match.start()], text[match.start():]
