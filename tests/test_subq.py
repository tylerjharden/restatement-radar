import asyncio
import json

import httpx
import pytest

from restatement_radar.subq import (
    CONCURRENT_INPUT_TOKEN_LIMIT,
    DEADLINE_S,
    MAX_TOKENS,
    MODEL,
    REASONING_EFFORT,
    DeadlineExceeded,
    SubQClient,
    SubQError,
    TokenBudget,
    TokenLimitExceeded,
    apply_event,
    feed_sse,
)


class Clock:
    def __init__(self) -> None:
        self.now = 0.0
        self.slept: list[float] = []

    def monotonic(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += seconds


def _sse(content: str, reasoning: str = "") -> bytes:
    delta = {"content": content}
    if reasoning:
        delta["reasoning_content"] = reasoning
    payload = json.dumps({"choices": [{"delta": delta}]})
    return f"data: {payload}\n\ndata: [DONE]\n\n".encode()


def test_sse_frames_split_across_chunks_and_reject_non_json():
    buffer = bytearray(b'data: {"choices":[{"delta":{"content":"ab')
    assert feed_sse(buffer) == []
    buffer.extend(b'c"}}]}\n\ndata: [DONE]\n\n')
    payloads = feed_sse(buffer)
    content: list[str] = []
    reasoning: list[str] = []
    assert apply_event(payloads[0], content, reasoning) is False
    assert apply_event(payloads[1], content, reasoning) is True
    assert "".join(content) == "abc"
    with pytest.raises(SubQError):
        apply_event("not-json", [], [])


def test_locked_request_defaults():
    assert MODEL == "subq-savant-1.4"
    assert REASONING_EFFORT == "high"
    assert MAX_TOKENS == 64000
    assert DEADLINE_S == 1800
    assert CONCURRENT_INPUT_TOKEN_LIMIT == 5_000_000


def test_complete_sends_the_locked_body_and_keeps_reasoning_apart():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["body"] = json.loads(request.content)
        seen["auth"] = request.headers["authorization"]
        return httpx.Response(200, content=_sse("answer", "trace"))

    async def run() -> None:
        client = SubQClient(
            base_url="https://example.test",
            api_key="super-secret",
            transport=httpx.MockTransport(handler),
            counter=lambda _prompt: 12,
        )
        result = await client.complete("prompt")
        assert result.content == "answer"
        assert result.reasoning == "trace"
        assert result.input_tokens == 12

    asyncio.run(run())
    assert seen["body"]["model"] == MODEL
    assert seen["body"]["reasoning_effort"] == "high"
    assert seen["body"]["max_tokens"] == 64000
    assert seen["body"]["stream"] is True
    assert seen["auth"] == "Bearer super-secret"


def test_429_uses_retry_after_then_stops_when_the_deadline_would_be_exceeded():
    clock = Clock()
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] < 3:
            return httpx.Response(429, headers={"retry-after": "1"})
        return httpx.Response(200, content=_sse("ok"))

    async def run() -> None:
        client = SubQClient(
            base_url="https://example.test",
            api_key="k",
            transport=httpx.MockTransport(handler),
            counter=lambda _prompt: 1,
            sleep=clock.sleep,
            monotonic=clock.monotonic,
            deadline_s=10,
        )
        result = await client.complete("prompt")
        assert result.content == "ok"

    asyncio.run(run())
    assert clock.slept == [1.0, 1.0]

    def late(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, headers={"retry-after": "30"})

    async def expire() -> None:
        client = SubQClient(
            base_url="https://example.test",
            api_key="k",
            transport=httpx.MockTransport(late),
            counter=lambda _prompt: 1,
            sleep=clock.sleep,
            monotonic=clock.monotonic,
            deadline_s=5,
        )
        with pytest.raises(DeadlineExceeded):
            await client.complete("prompt")

    clock.now = 0
    clock.slept.clear()
    asyncio.run(expire())
    assert clock.slept == []


def test_error_body_redacts_the_api_key_and_a_huge_prompt_never_acquires():
    secret = "super-secret-value"

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, content=f"bad {secret}".encode())

    async def run() -> None:
        client = SubQClient(
            base_url="https://example.test",
            api_key=secret,
            transport=httpx.MockTransport(handler),
            counter=lambda _prompt: 4,
        )
        with pytest.raises(SubQError) as caught:
            await client.complete("prompt")
        assert secret not in str(caught.value)
        assert "[redacted]" in str(caught.value)

    asyncio.run(run())

    called = {"n": 0}

    def forbidden(request: httpx.Request) -> httpx.Response:
        called["n"] += 1
        return httpx.Response(200, content=_sse("no"))

    async def too_big() -> None:
        client = SubQClient(
            base_url="https://example.test",
            api_key="k",
            transport=httpx.MockTransport(forbidden),
            counter=lambda _prompt: CONCURRENT_INPUT_TOKEN_LIMIT + 1,
        )
        with pytest.raises(TokenLimitExceeded):
            await client.complete("prompt")

    asyncio.run(too_big())
    assert called["n"] == 0


def test_second_request_waits_until_the_budget_has_room():
    async def run() -> None:
        budget = TokenBudget(limit=100)
        await budget.acquire(80)
        finished = asyncio.Event()

        async def second() -> None:
            await budget.acquire(30)
            finished.set()

        task = asyncio.create_task(second())
        for _ in range(10):
            await asyncio.sleep(0)
        assert budget.in_use == 80
        assert not finished.is_set()
        await budget.release(80)
        await task
        assert finished.is_set()
        assert budget.in_use == 30
        await budget.release(30)

    asyncio.run(run())
