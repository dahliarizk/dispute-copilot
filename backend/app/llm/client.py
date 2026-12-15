import json
from dataclasses import dataclass
from typing import Any

import anthropic
from pydantic import BaseModel

from app.config import settings
from app.prompts._shared.loader import LoadedPrompt


@dataclass(frozen=True)
class LLMResult[T: BaseModel]:
    """The parsed structured output of one LLM call, plus token usage."""

    output: T
    model: str
    input_tokens: int
    output_tokens: int
    stop_reason: str | None = None


def _render_examples(examples: list[dict[str, Any]]) -> str:
    if not examples:
        return ""
    blocks = [
        "Input: "
        + json.dumps(ex["input"], ensure_ascii=False)
        + "\nOutput: "
        + json.dumps(ex["output"], ensure_ascii=False)
        for ex in examples
    ]
    return "Examples:\n\n" + "\n\n".join(blocks) + "\n\n---\n\n"


class LLMError(RuntimeError):
    """An LLM call could not be completed: auth, connectivity, rate limit, or no usable output."""


def _client() -> anthropic.Anthropic:
    if not settings.anthropic_api_key:
        raise LLMError(
            "ANTHROPIC_API_KEY is not set. Add it to backend/.env before making LLM calls."
        )
    return anthropic.Anthropic(
        api_key=settings.anthropic_api_key,
        max_retries=settings.anthropic_max_retries,
        timeout=settings.anthropic_timeout,
    )


def call[T: BaseModel](
    prompt: LoadedPrompt, output_model: type[T], *, retry_on_truncation: bool = True
) -> LLMResult[T]:
    """Call the bundle's model and parse the result into output_model."""
    client = _client()
    user_content = _render_examples(prompt.examples) + prompt.user
    max_tokens = int(prompt.config.get("max_tokens", 1024))

    try:
        parsed = client.messages.parse(
            model=prompt.model,
            max_tokens=max_tokens,
            system=prompt.system,
            messages=[{"role": "user", "content": user_content}],
            output_format=output_model,
        )
    except anthropic.APIError as exc:
        raise LLMError(
            f"LLM call failed for bundle {prompt.bundle!r} (model {prompt.model!r}): {exc}"
        ) from exc

    output: T | None = None
    text_parts: list[str] = []
    for block in parsed.content:
        candidate = getattr(block, "parsed_output", None)
        if candidate is not None:
            output = candidate
            break
        text = getattr(block, "text", None)
        if text:
            text_parts.append(text)
    if output is None:
        stop = getattr(parsed, "stop_reason", "unknown")
        if stop == "max_tokens" and retry_on_truncation:
            # A fresh sample rarely repeats the same degenerate truncation.
            return call(prompt, output_model, retry_on_truncation=False)
        snippet = " ".join(text_parts)[:500]
        raise LLMError(
            f"Model returned no parsed output for {prompt.bundle!r} "
            f"(stop_reason={stop}). Raw text: {snippet!r}"
        )

    return LLMResult(
        output=output,
        model=prompt.model,
        input_tokens=parsed.usage.input_tokens,
        output_tokens=parsed.usage.output_tokens,
        stop_reason=getattr(parsed, "stop_reason", None),
    )


@dataclass(frozen=True)
class TextResult:
    """The plain-text output of one LLM call, plus token usage."""

    text: str
    model: str
    input_tokens: int
    output_tokens: int
    stop_reason: str | None = None


def call_text(prompt: LoadedPrompt, *, retry_on_truncation: bool = True) -> TextResult:
    """Call the bundle's model for free-form text (no structured parsing).

    Used for long generative output (drafts) where forcing the text through a
    JSON structured-output field would be fragile to truncation and escaping.
    A truncated generation (stop_reason == "max_tokens") is retried once: a
    fresh sample rarely repeats the same degenerate loop.
    """
    client = _client()
    user_content = _render_examples(prompt.examples) + prompt.user
    max_tokens = int(prompt.config.get("max_tokens", 1024))

    try:
        message = client.messages.create(
            model=prompt.model,
            max_tokens=max_tokens,
            system=prompt.system,
            messages=[{"role": "user", "content": user_content}],
        )
    except anthropic.APIError as exc:
        raise LLMError(
            f"LLM call failed for bundle {prompt.bundle!r} (model {prompt.model!r}): {exc}"
        ) from exc
    stop_reason = getattr(message, "stop_reason", None)
    if stop_reason == "max_tokens" and retry_on_truncation:
        return call_text(prompt, retry_on_truncation=False)

    text = "".join(getattr(block, "text", "") for block in message.content)
    return TextResult(
        text=text,
        model=prompt.model,
        input_tokens=message.usage.input_tokens,
        output_tokens=message.usage.output_tokens,
        stop_reason=stop_reason,
    )
