import groq
import pytest

from app.core.config import settings
from app.services.rag import llm_provider
from app.services.rag.llm_provider import CircuitBreaker, GroqClient, LLMConfig, LLMError, LLMResult
from tests.test_rag_fakes import FakeGroqSDK, SdkStream, sdk_response, status_error, timeout_error

PRIMARY, FALLBACK = "openai/gpt-oss-120b", "openai/gpt-oss-20b"
CONFIG = LLMConfig(PRIMARY, FALLBACK, True)


@pytest.fixture(autouse=True)
def fast_backoff(monkeypatch):
    monkeypatch.setattr(settings, "LLM_BACKOFF_BASE_SECONDS", 0.0)
    monkeypatch.setattr(settings, "LLM_MAX_RETRIES", 1)


def make_client(script: dict, threshold: int = 3, cooldown: float = 30.0) -> tuple[GroqClient, FakeGroqSDK]:
    sdk = FakeGroqSDK(script)
    return GroqClient(client=sdk, breaker=CircuitBreaker(threshold, cooldown)), sdk


async def test_primary_success_returns_usage_and_model():
    client, sdk = make_client({PRIMARY: [sdk_response("hello", prompt_tokens=12, completion_tokens=3)]})
    result = await client.complete([{"role": "user", "content": "hi"}], CONFIG)
    assert (result.content, result.model, result.fallback_used) == ("hello", PRIMARY, False)
    assert (result.prompt_tokens, result.completion_tokens) == (12, 3)
    assert sdk.models_called() == [PRIMARY]


async def test_rate_limit_falls_back_immediately_without_retry():
    client, sdk = make_client({
        PRIMARY: [status_error(groq.RateLimitError, 429)],
        FALLBACK: [sdk_response("from fallback")],
    })
    result = await client.complete([{"role": "user", "content": "hi"}], CONFIG)
    assert result.fallback_used is True and result.model == FALLBACK
    assert sdk.models_called() == [PRIMARY, FALLBACK]


@pytest.mark.parametrize("error", [status_error(groq.InternalServerError, 503), timeout_error()])
async def test_transient_errors_retry_then_fall_back(error):
    client, sdk = make_client({PRIMARY: [error], FALLBACK: [sdk_response("ok")]})
    result = await client.complete([{"role": "user", "content": "hi"}], CONFIG)
    assert result.fallback_used is True
    # 1 attempt + LLM_MAX_RETRIES retries on primary, then fallback
    assert sdk.models_called() == [PRIMARY, PRIMARY, FALLBACK]


async def test_retry_recovers_on_primary():
    client, sdk = make_client({PRIMARY: [status_error(groq.InternalServerError, 500), sdk_response("second try")]})
    result = await client.complete([{"role": "user", "content": "hi"}], CONFIG)
    assert result.content == "second try" and result.fallback_used is False
    assert sdk.models_called() == [PRIMARY, PRIMARY]


async def test_fallback_disabled_raises():
    client, sdk = make_client({PRIMARY: [status_error(groq.RateLimitError, 429)], FALLBACK: [sdk_response("x")]})
    with pytest.raises(LLMError):
        await client.complete([{"role": "user", "content": "hi"}], LLMConfig(PRIMARY, FALLBACK, False))
    assert FALLBACK not in sdk.models_called()


async def test_non_transient_error_is_not_masked_by_fallback():
    client, sdk = make_client({PRIMARY: [status_error(groq.BadRequestError, 400)], FALLBACK: [sdk_response("x")]})
    with pytest.raises(groq.BadRequestError):
        await client.complete([{"role": "user", "content": "hi"}], CONFIG)
    assert sdk.models_called() == [PRIMARY]


async def test_all_models_failing_raises_llm_error():
    client, _ = make_client({PRIMARY: [status_error(groq.RateLimitError, 429)],
                             FALLBACK: [status_error(groq.RateLimitError, 429)]})
    with pytest.raises(LLMError):
        await client.complete([{"role": "user", "content": "hi"}], CONFIG)


async def test_circuit_breaker_routes_to_fallback_then_half_opens(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(llm_provider.time, "monotonic", lambda: now[0])
    client, sdk = make_client(
        {PRIMARY: [status_error(groq.RateLimitError, 429)], FALLBACK: [sdk_response("fb")]},
        threshold=2, cooldown=30.0,
    )
    for _ in range(2):
        await client.complete([{"role": "user", "content": "hi"}], CONFIG)
    assert client.breaker.is_open(PRIMARY)

    sdk.calls.clear()
    result = await client.complete([{"role": "user", "content": "hi"}], CONFIG)
    assert result.fallback_used is True
    assert sdk.models_called() == [FALLBACK]  # primary skipped while open

    now[0] += 31  # cooldown elapsed -> half-open probe of primary
    sdk.script[PRIMARY] = [sdk_response("primary back")]
    sdk.calls.clear()
    result = await client.complete([{"role": "user", "content": "hi"}], CONFIG)
    assert result.model == PRIMARY and result.fallback_used is False
    assert not client.breaker.is_open(PRIMARY)


async def test_half_open_failure_reopens_circuit(monkeypatch):
    now = [0.0]
    monkeypatch.setattr(llm_provider.time, "monotonic", lambda: now[0])
    breaker = CircuitBreaker(failure_threshold=3, cooldown_seconds=10)
    for _ in range(3):
        breaker.record_failure(PRIMARY)
    assert breaker.is_open(PRIMARY)
    now[0] = 11
    assert not breaker.is_open(PRIMARY)
    breaker.record_failure(PRIMARY)  # a single failed probe re-opens it
    assert breaker.is_open(PRIMARY)


async def test_stream_falls_back_when_failure_happens_before_first_token():
    client, sdk = make_client({
        PRIMARY: [SdkStream(["never"], fail_after=0, error=status_error(groq.InternalServerError, 502))],
        FALLBACK: [SdkStream(["Hello", " world"])],
    })
    result = LLMResult()
    tokens = [t async for t in client.stream([{"role": "user", "content": "hi"}], result, CONFIG)]
    assert tokens == ["Hello", " world"]
    assert result.model == FALLBACK and result.fallback_used is True
    assert result.content == "Hello world" and result.completion_tokens == 2


async def test_stream_does_not_fall_back_after_first_token():
    client, sdk = make_client({
        PRIMARY: [SdkStream(["Hello", " there"], fail_after=1, error=timeout_error())],
        FALLBACK: [SdkStream(["fallback"])],
    })
    result = LLMResult()
    tokens = []
    with pytest.raises(LLMError):
        async for token in client.stream([{"role": "user", "content": "hi"}], result, CONFIG):
            tokens.append(token)
    assert tokens == ["Hello"]
    assert FALLBACK not in sdk.models_called()


async def test_unconfigured_client_raises(monkeypatch):
    monkeypatch.setattr(settings, "GROQ_API_KEY", None)
    with pytest.raises(llm_provider.LLMUnconfiguredError):
        await GroqClient().complete([{"role": "user", "content": "hi"}], CONFIG)


def test_tool_calls_are_parsed():
    response = sdk_response("", tool_calls=[("search_knowledge_base", {"query": "pricing"})])
    calls = llm_provider._parse_tool_calls(response.choices[0].message)
    assert calls == [{"id": "call_0", "name": "search_knowledge_base", "arguments": '{"query": "pricing"}'}]
