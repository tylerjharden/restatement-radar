"""Streaming client for the SubQ Savant chat endpoint. The default model is subq-savant-1.4.

The request always sends reasoning_effort high, max_tokens 64000, and a
1800 second wall-clock deadline. HTTP 429 waits with exponential backoff.
In-flight prompts share a 5_000_000 input-token budget.
"""

from __future__ import annotations

import asyncio
import json
import random
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

import httpx

from restatement_radar.tokens import count_tokens

MODEL = "subq-savant-1.4"
REASONING_EFFORT = "high"
MAX_TOKENS = 64000
DEADLINE_S = 1800.0
CONCURRENT_INPUT_TOKEN_LIMIT = 5_000_000


class SubQError(Exception):
    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


class DeadlineExceeded(SubQError):
    pass


class TokenLimitExceeded(SubQError):
    pass


@dataclass(frozen=True)
class Completion:
    content: str
    reasoning: str
    input_tokens: int
    usage: dict | None = None


class TokenBudget:
    def __init__(self, limit: int = CONCURRENT_INPUT_TOKEN_LIMIT):
        self.limit = limit
        self.in_use = 0
        self._condition = asyncio.Condition()

    async def acquire(self, tokens: int) -> None:
        if tokens > self.limit:
            raise TokenLimitExceeded(
                f"prompt tokens {tokens} exceed the concurrent limit {self.limit}"
            )
        async with self._condition:
            while self.in_use + tokens > self.limit:
                await self._condition.wait()
            self.in_use += tokens

    async def release(self, tokens: int) -> None:
        async with self._condition:
            if tokens > self.in_use:
                raise RuntimeError("token budget released more than it held")
            self.in_use -= tokens
            self._condition.notify_all()


def feed_sse(buffer: bytearray) -> list[str]:
    """Pull complete SSE data payloads out of a byte buffer. Incomplete tail stays."""
    payloads: list[str] = []
    while True:
        sep = _find_sep(buffer)
        if sep is None:
            return payloads
        index, width = sep
        block = bytes(buffer[:index]).decode("utf-8", errors="replace")
        del buffer[: index + width]
        data_lines = []
        for line in block.splitlines():
            if line.startswith("data:"):
                data_lines.append(line[5:].lstrip(" "))
        if data_lines:
            payloads.append("\n".join(data_lines))


def _find_sep(buffer: bytearray) -> tuple[int, int] | None:
    crlf = buffer.find(b"\r\n\r\n")
    lf = buffer.find(b"\n\n")
    if crlf < 0 and lf < 0:
        return None
    if crlf < 0:
        return lf, 2
    if lf < 0 or crlf < lf:
        return crlf, 4
    return lf, 2


def apply_event(
    payload: str,
    content: list[str],
    reasoning: list[str],
    usage: list[dict] | None = None,
) -> bool:
    """Apply one SSE data payload. Return True when the stream is done.

    A usage object, which the final event carries when the request asks for it,
    is appended to usage when a list is given.
    """
    if payload == "[DONE]":
        return True
    try:
        event = json.loads(payload)
    except json.JSONDecodeError as exc:
        raise SubQError("response stream contained a non-JSON event") from exc
    if usage is not None and isinstance(event.get("usage"), dict):
        usage.append(event["usage"])
    choices = event.get("choices") or []
    if not choices:
        return False
    delta = choices[0].get("delta") or {}
    piece = delta.get("content")
    if isinstance(piece, str):
        content.append(piece)
    for key in ("reasoning", "reasoning_content"):
        note = delta.get(key)
        if isinstance(note, str):
            reasoning.append(note)
    return False


def _redact(text: str, secret: str) -> str:
    if secret and secret in text:
        return text.replace(secret, "[redacted]")
    return text


def _retry_after_seconds(value: str | None) -> float | None:
    if value is None or not value.strip():
        return None
    try:
        return float(value.strip())
    except ValueError:
        return None


class SubQClient:
    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        budget: TokenBudget | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        deadline_s: float = DEADLINE_S,
        model: str = MODEL,
        counter: Callable[[str], int] | None = None,
        sleep: Callable[[float], Awaitable[None]] | None = None,
        monotonic: Callable[[], float] | None = None,
        rng: random.Random | None = None,
    ):
        if not base_url:
            raise ValueError("base_url is required")
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.budget = budget or TokenBudget()
        self.transport = transport
        self.deadline_s = deadline_s
        self.model = model
        self.counter = counter or _default_counter
        self._sleep = sleep or asyncio.sleep
        self._monotonic = monotonic or time.monotonic
        self._rng = rng or random.Random()

    async def complete(self, prompt: str) -> Completion:
        tokens = self.counter(prompt)
        await self.budget.acquire(tokens)
        try:
            content, reasoning, usage = await self._complete_body(prompt)
            return Completion(content=content, reasoning=reasoning, input_tokens=tokens, usage=usage)
        finally:
            await self.budget.release(tokens)

    async def _complete_body(self, prompt: str) -> tuple[str, str, dict | None]:
        started = self._monotonic()
        attempt = 0
        async with httpx.AsyncClient(transport=self.transport, trust_env=False) as client:
            while True:
                remaining = self.deadline_s - (self._monotonic() - started)
                if remaining <= 0:
                    raise DeadlineExceeded(f"deadline of {self.deadline_s}s elapsed")
                request = client.build_request(
                    "POST",
                    f"{self.base_url}/v1/chat/completions",
                    headers={
                        "Authorization": f"Bearer {self.api_key}",
                        "Accept": "text/event-stream",
                    },
                    json={
                        "model": self.model,
                        "messages": [{"role": "user", "content": prompt}],
                        "max_tokens": MAX_TOKENS,
                        "reasoning_effort": REASONING_EFFORT,
                        "stream": True,
                        "stream_options": {"include_usage": True},
                    },
                    timeout=httpx.Timeout(remaining),
                )
                response = await client.send(request, stream=True)
                try:
                    if response.status_code == 429:
                        delay = self._backoff(attempt, response.headers.get("retry-after"))
                        attempt += 1
                        if delay > remaining:
                            raise DeadlineExceeded(
                                f"deadline of {self.deadline_s}s elapsed during HTTP 429 backoff"
                            )
                        await self._sleep(delay)
                        continue
                    if response.status_code != 200:
                        body = (await response.aread()).decode("utf-8", errors="replace")[:500]
                        raise SubQError(
                            _redact(f"model request failed with HTTP {response.status_code}: {body}", self.api_key),
                            status=response.status_code,
                        )
                    return await self._read_stream(response, started)
                finally:
                    await response.aclose()

    def _backoff(self, attempt: int, retry_after: str | None) -> float:
        parsed = _retry_after_seconds(retry_after)
        if parsed is not None:
            return max(0.0, parsed)
        base = min(60.0, 2.0**attempt)
        return base * self._rng.random()

    async def _read_stream(self, response: httpx.Response, started: float) -> tuple[str, str, dict | None]:
        buffer = bytearray()
        content: list[str] = []
        reasoning: list[str] = []
        usage: list[dict] = []
        async for chunk in response.aiter_bytes():
            if self._monotonic() - started > self.deadline_s:
                raise DeadlineExceeded(f"deadline of {self.deadline_s}s elapsed while reading")
            buffer.extend(chunk)
            for payload in feed_sse(buffer):
                if apply_event(payload, content, reasoning, usage):
                    return "".join(content), "".join(reasoning), (usage[-1] if usage else None)
        for payload in feed_sse(buffer + b"\n\n"):
            if payload and apply_event(payload, content, reasoning, usage):
                break
        return "".join(content), "".join(reasoning), (usage[-1] if usage else None)


def _default_counter(text: str) -> int:
    return count_tokens(text)
