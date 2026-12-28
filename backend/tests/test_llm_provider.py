import groq
import httpx
import openai
import pytest

from app.core.config import settings
from app.services.rag import llm_provider
from app.services.rag.llm_provider import CircuitBreaker, LLMClient, LLMConfig, LLMError, LLMResult
from tests.test_rag_fakes import FakeGroqSDK, SdkStream, sdk_response, status_error, timeout_error

PRIMARY, FALLBACK, NIM_MODEL = "openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen4-35b-a3b"
CONFIG = LLMConfig(PRIMARY, FALLBACK, True)
NIM_CONFIG = LLMConfig(PRIMARY, FALLBACK, True, nim_enabled=True, nim_model=NIM_MODEL)
_NIM_REQUEST = httpx.Request("POST", "https://integrate.api.nvidia.com/v1/chat/completions")


@pytest.fixture(autouse=True)
def fast_backoff(monkeypatch):
    monkeypatch.setattr(settings, "LLM_BACKOFF_BASE_SECONDS", 0.0)
    monkeypatch.setattr(settings, "LLM_MAX_RETRIES", 1)


def make_client(script: dict, threshold: int = 3, cooldown: float = 30.0) -> tuple[LLMClient, FakeGroqSDK]:
    sdk = FakeGroqSDK(script)
    return LLMClient(client=sdk, breaker=CircuitBreaker(threshold, cooldown)), sdk


def make_tiered(groq_script: dict, nim_script: list) -> tuple[LLMClient, FakeGroqSDK, FakeGroqSDK]:
    groq_sdk, nim_sdk = FakeGroqSDK(groq_script), FakeGroqSDK({NIM_MODEL: nim_script})
    client = LLMClient(client=groq_sdk, breaker=CircuitBreaker(3, 30.0), nim_client=nim_sdk)
    return client, groq_sdk, nim_sdk


GROQ_EXHAUSTED = {PRIMARY: [status_error(groq.RateLimitError, 429)], FALLBACK: [status_error(groq.RateLimitError, 429)]}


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
        await LLMClient().complete([{"role": "user", "content": "hi"}], CONFIG)


def test_tool_calls_are_parsed():
    response = sdk_response("", tool_calls=[("search_knowledge_base", {"query": "pricing"})])
    calls = llm_provider._parse_tool_calls(response.choices[0].message)
    assert calls == [{"id": "call_0", "name": "search_knowledge_base", "arguments": '{"query": "pricing"}'}]


# --- NVIDIA NIM last-resort tier ---------------------------------------------------------------

async def test_three_tier_order_groq_primary_then_groq_fallback_then_nim():
    client, groq_sdk, nim_sdk = make_tiered(GROQ_EXHAUSTED, [sdk_response("from nim", prompt_tokens=7, completion_tokens=2)])
    result = await client.complete([{"role": "user", "content": "hi"}], NIM_CONFIG)
    assert groq_sdk.models_called() == [PRIMARY, FALLBACK]
    assert nim_sdk.models_called() == [NIM_MODEL]
    assert (result.content, result.model, result.provider, result.fallback_used) == ("from nim", NIM_MODEL, "nim", True)
    assert (result.prompt_tokens, result.completion_tokens) == (7, 2)
    # thinking disabled so reasoning tokens never eat max_tokens; no Groq-only kwargs leak to NIM
    assert nim_sdk.calls[0]["extra_body"] == {"chat_template_kwargs": {"enable_thinking": False}}
    assert "reasoning_effort" not in nim_sdk.calls[0]


@pytest.mark.parametrize("error", [status_error(groq.InternalServerError, 503), timeout_error(),
                                   status_error(groq.NotFoundError, 404), status_error(groq.APIStatusError, 413)])
async def test_nim_used_after_any_fall_back_worthy_groq_failure(error):
    client, _, nim_sdk = make_tiered({PRIMARY: [error], FALLBACK: [error]}, [sdk_response("nim")])
    result = await client.complete([{"role": "user", "content": "hi"}], NIM_CONFIG)
    assert result.provider == "nim" and nim_sdk.models_called() == [NIM_MODEL]


async def test_groq_success_never_touches_nim():
    client, _, nim_sdk = make_tiered({PRIMARY: [status_error(groq.RateLimitError, 429)], FALLBACK: [sdk_response("20b")]},
                                     [sdk_response("nim")])
    result = await client.complete([{"role": "user", "content": "hi"}], NIM_CONFIG)
    assert (result.model, result.provider) == (FALLBACK, "groq")
    assert nim_sdk.calls == []


async def test_non_fallback_groq_error_is_not_masked_by_nim():
    client, _, nim_sdk = make_tiered({PRIMARY: [status_error(groq.BadRequestError, 400)]}, [sdk_response("nim")])
    with pytest.raises(groq.BadRequestError):
        await client.complete([{"role": "user", "content": "hi"}], NIM_CONFIG)
    assert nim_sdk.calls == []


@pytest.mark.parametrize("config", [LLMConfig(PRIMARY, FALLBACK, True, nim_enabled=False, nim_model=NIM_MODEL),
                                    LLMConfig(PRIMARY, FALLBACK, False, nim_enabled=True, nim_model=NIM_MODEL)])
async def test_nim_skipped_when_disabled_or_fallback_off(config):
    client, _, nim_sdk = make_tiered(GROQ_EXHAUSTED, [sdk_response("nim")])
    with pytest.raises(LLMError):
        await client.complete([{"role": "user", "content": "hi"}], config)
    assert nim_sdk.calls == []


async def test_nim_not_configured_raises_llm_error(monkeypatch):
    monkeypatch.setattr(settings, "NIM_API_KEY", None)
    client, groq_sdk = make_client(GROQ_EXHAUSTED)  # no injected NIM client
    assert [provider for _, provider, _ in client._model_plan(NIM_CONFIG)] == ["groq", "groq"]
    with pytest.raises(LLMError):
        await client.complete([{"role": "user", "content": "hi"}], NIM_CONFIG)
    assert groq_sdk.models_called() == [PRIMARY, FALLBACK]


async def test_nim_configured_by_env_key_is_planned_last(monkeypatch):
    monkeypatch.setattr(settings, "NIM_API_KEY", "nvapi-test-not-a-real-key")
    client, _ = make_client({})
    assert client._model_plan(NIM_CONFIG) == [(PRIMARY, "groq", False), (FALLBACK, "groq", True), (NIM_MODEL, "nim", True)]


async def test_circuit_open_plan_skips_primary_but_keeps_nim_last():
    client, _, _ = make_tiered({}, [])
    for _ in range(3):
        client.breaker.record_failure(PRIMARY)
    assert client._model_plan(NIM_CONFIG) == [(FALLBACK, "groq", True), (NIM_MODEL, "nim", True)]


async def test_nim_failure_becomes_llm_error_not_raw_sdk_error():
    nim_error = openai.InternalServerError("HTTP 502", response=httpx.Response(502, request=_NIM_REQUEST), body=None)
    client, _, nim_sdk = make_tiered(GROQ_EXHAUSTED, [nim_error])
    with pytest.raises(LLMError):
        await client.complete([{"role": "user", "content": "hi"}], NIM_CONFIG)
    assert nim_sdk.models_called() == [NIM_MODEL]  # single attempt, no retries on the slow tier


async def test_nim_uses_its_own_longer_timeout(monkeypatch):
    seen = {}

    async def fake_wait_for(coro, timeout):
        seen.setdefault("timeouts", []).append(timeout)
        return await coro

    monkeypatch.setattr(settings, "NIM_TIMEOUT_SECONDS", 60.0)
    monkeypatch.setattr(llm_provider.asyncio, "wait_for", fake_wait_for)
    client, _, _ = make_tiered(GROQ_EXHAUSTED, [sdk_response("nim")])
    await client.complete([{"role": "user", "content": "hi"}], NIM_CONFIG)
    assert seen["timeouts"][-1] == 65.0
    assert settings.LLM_TIMEOUT_SECONDS + 5 in seen["timeouts"][:-1]


async def test_stream_falls_back_to_nim_before_first_token():
    client, _, nim_sdk = make_tiered(
        {PRIMARY: [status_error(groq.RateLimitError, 429)],
         FALLBACK: [SdkStream(["never"], fail_after=0, error=status_error(groq.InternalServerError, 503))]},
        [SdkStream(["Slow", " but", " fine"])],
    )
    result = LLMResult()
    tokens = [t async for t in client.stream([{"role": "user", "content": "hi"}], result, NIM_CONFIG)]
    assert tokens == ["Slow", " but", " fine"]
    assert (result.model, result.provider, result.fallback_used) == (NIM_MODEL, "nim", True)
    assert nim_sdk.calls[0]["stream_options"] == {"include_usage": True}


async def test_stream_from_groq_reports_groq_provider():
    client, _, nim_sdk = make_tiered({PRIMARY: [SdkStream(["hi"])]}, [SdkStream(["nim"])])
    result = LLMResult()
    assert [t async for t in client.stream([{"role": "user", "content": "x"}], result, NIM_CONFIG)] == ["hi"]
    assert (result.provider, result.fallback_used) == ("groq", False) and nim_sdk.calls == []


async def test_nim_tool_calling_round_trip_is_parsed():
    reply = sdk_response("", tool_calls=[("search_knowledge_base", {"query": "pricing"})])
    client, _, nim_sdk = make_tiered(GROQ_EXHAUSTED, [reply])
    result = await client.complete([{"role": "user", "content": "hi"}], NIM_CONFIG, tools=[{"type": "function"}],
                                   tool_choice="auto")
    assert result.provider == "nim"
    assert result.tool_calls == [{"id": "call_0", "name": "search_knowledge_base", "arguments": '{"query": "pricing"}'}]
    assert nim_sdk.calls[0]["tools"] == [{"type": "function"}]
