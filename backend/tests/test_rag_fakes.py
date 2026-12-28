"""Shared fakes for RAG tests: a scriptable Groq/NIM SDK client and a scriptable LLMClient.

No network: every LLM interaction in the RAG test-suite goes through these.
"""
import json
from types import SimpleNamespace

import groq
import httpx

from app.services.rag.llm_provider import LLMResult

_REQUEST = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")


def status_error(cls: type, code: int) -> Exception:
    return cls(f"HTTP {code}", response=httpx.Response(code, request=_REQUEST), body=None)


def timeout_error() -> Exception:
    return groq.APITimeoutError(request=_REQUEST)


def sdk_response(content: str = "", tool_calls: list[tuple[str, dict]] | None = None,
                 prompt_tokens: int = 10, completion_tokens: int = 5):
    calls = [
        SimpleNamespace(id=f"call_{i}", function=SimpleNamespace(name=name, arguments=json.dumps(args)))
        for i, (name, args) in enumerate(tool_calls or [])
    ]
    message = SimpleNamespace(content=content, tool_calls=calls or None)
    usage = SimpleNamespace(prompt_tokens=prompt_tokens, completion_tokens=completion_tokens)
    return SimpleNamespace(choices=[SimpleNamespace(message=message)], usage=usage)


class SdkStream:
    """Async iterator mimicking a Groq streaming response; optionally fails after N tokens."""

    def __init__(self, tokens: list[str], fail_after: int | None = None, error: Exception | None = None):
        self.tokens, self.fail_after, self.error = tokens, fail_after, error

    async def __aiter__(self):
        for index, token in enumerate(self.tokens):
            if self.fail_after is not None and index == self.fail_after:
                raise self.error
            yield SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content=token))], usage=None, x_groq=None)
        usage = SimpleNamespace(prompt_tokens=20, completion_tokens=len(self.tokens))
        yield SimpleNamespace(choices=[], usage=None, x_groq=SimpleNamespace(usage=usage))


class FakeGroqSDK:
    """Stands in for AsyncGroq. `script[model]` is a list of responses/exceptions consumed in order
    (the last entry repeats)."""

    def __init__(self, script: dict[str, list]):
        self.script = script
        self.calls: list[dict] = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    async def _create(self, *, model: str, messages: list[dict], **kwargs):
        self.calls.append({"model": model, "messages": messages, **kwargs})
        actions = self.script[model]
        action = actions.pop(0) if len(actions) > 1 else actions[0]
        if isinstance(action, BaseException):
            raise action
        return action

    def models_called(self) -> list[str]:
        return [call["model"] for call in self.calls]


class FakeLLMClient:
    """Stands in for LLMClient at the pipeline level."""

    def __init__(self, complete_results: list[LLMResult] | None = None, stream_tokens: list[str] | None = None,
                 model: str = "openai/gpt-oss-120b", fallback_used: bool = False,
                 stream_error: Exception | None = None, provider: str = "groq"):
        self.complete_results = list(complete_results or [])
        self.stream_tokens = stream_tokens or ["Answer [1]."]
        self.model, self.fallback_used, self.stream_error = model, fallback_used, stream_error
        self.provider = provider
        self.complete_calls: list[dict] = []
        self.stream_calls: list[list[dict]] = []

    async def complete(self, messages, config=None, **kwargs) -> LLMResult:
        self.complete_calls.append({"messages": list(messages), **kwargs})
        if not self.complete_results:
            return LLMResult(content="", model=self.model)
        result = self.complete_results.pop(0)
        if isinstance(result, BaseException):
            raise result
        return result

    async def stream(self, messages, result: LLMResult, config=None, **kwargs):
        self.stream_calls.append(messages)
        if self.stream_error:
            raise self.stream_error
        result.model, result.fallback_used, result.provider = self.model, self.fallback_used, self.provider
        for token in self.stream_tokens:
            result.content += token
            yield token
        result.prompt_tokens, result.completion_tokens = 100, len(self.stream_tokens)


def tool_result(content: str = "", calls: list[tuple[str, dict]] | None = None) -> LLMResult:
    return LLMResult(
        content=content,
        tool_calls=[{"id": f"call_{i}", "name": n, "arguments": json.dumps(a)} for i, (n, a) in enumerate(calls or [])],
        model="openai/gpt-oss-120b",
        prompt_tokens=50,
        completion_tokens=10,
    )


def chunk(chunk_id: str, content: str, source: str = "doc.md", score: float = 0.5) -> dict:
    return {"id": chunk_id, "content": content, "source": source, "page": None, "score": score,
            "chunk_index": 0, "document_id": "d1"}


def test_fakes_are_importable():
    assert sdk_response("hi").choices[0].message.content == "hi"
