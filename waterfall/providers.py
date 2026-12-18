"""Model-agnostic LLM provider abstraction for Waterfall."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
import json
from typing import Any, Callable
from loguru import logger


@dataclass
class ProviderResponse:
    """Normalized response from any LLM backend."""

    text: str
    tool_calls: list[dict[str, Any]]


class BaseLLMProvider(ABC):
    """Common interface so Waterfall's harness works with any LLM."""

    @abstractmethod
    def chat_with_tools(
        self,
        messages: list[dict[str, Any]],
        tool_schemas: list[dict[str, Any]],
    ) -> ProviderResponse:
        """Send conversation history + tool schemas and return normalized text/tool calls."""


class OpenAICompatibleProvider(BaseLLMProvider):
    """Works with OpenAI, Groq, OpenRouter, Together, and local Ollama (/v1)."""

    def __init__(self, api_key: str, model: str, base_url: str | None = None):
        from openai import OpenAI

        self.model = model
        self.client = OpenAI(api_key=api_key or "ollama", base_url=base_url)

    def chat_with_tools(
        self,
        messages: list[dict[str, Any]],
        tool_schemas: list[dict[str, Any]],
    ) -> ProviderResponse:
        response = self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            tools=tool_schemas,
        )
        msg = response.choices[0].message
        calls: list[dict[str, Any]] = []
        for tc in msg.tool_calls or []:
            try:
                args = json.loads(tc.function.arguments or "{}")
            except json.JSONDecodeError:
                args = {}
            calls.append({"id": tc.id, "name": tc.function.name, "args": args})
        return ProviderResponse(text=msg.content or "", tool_calls=calls)


class GeminiStandardProvider(BaseLLMProvider):
    """Standard request/response Gemini provider (used for text/turn-based mode)."""

    def __init__(self, api_key: str, model: str, tool_callables: list[Callable[..., Any]]):
        from google import genai
        from google.genai import types

        self.model = model
        self.client = genai.Client(api_key=api_key)
        self.types = types
        self.tool_callables = tool_callables

    def chat_with_tools(
        self,
        messages: list[dict[str, Any]],
        tool_schemas: list[dict[str, Any]],
    ) -> ProviderResponse:
        prompt_lines = [f"{m['role'].upper()}: {m.get('content', '')}" for m in messages]
        config = self.types.GenerateContentConfig(
            tools=self.tool_callables,
        )
        resp = self.client.models.generate_content(
            model=self.model,
            contents="\n".join(prompt_lines),
            config=config,
        )
        calls: list[dict[str, Any]] = []
        for fc in resp.function_calls or []:
            calls.append({"id": fc.name, "name": fc.name, "args": dict(fc.args or {})})
        return ProviderResponse(text=resp.text or "", tool_calls=calls)


def build_provider(
    provider_name: str,
    api_key: str,
    model: str,
    base_url: str | None = None,
    tool_callables: list[Callable[..., Any]] | None = None,
) -> BaseLLMProvider:
    """Factory that returns the requested LLM backend for Waterfall."""
    name = provider_name.strip().lower()
    if name == "gemini":
        return GeminiStandardProvider(api_key=api_key, model=model, tool_callables=tool_callables or [])
    if name in ("ollama", "local"):
        return OpenAICompatibleProvider(
            api_key="ollama",
            model=model or "llama3.1",
            base_url=base_url or "http://localhost:11434/v1",
        )
    if name == "groq":
        return OpenAICompatibleProvider(
            api_key=api_key,
            model=model or "llama-3.3-70b-versatile",
            base_url=base_url or "https://api.groq.com/openai/v1",
        )
    if name == "openrouter":
        return OpenAICompatibleProvider(
            api_key=api_key,
            model=model or "meta-llama/llama-3.3-70b-instruct",
            base_url=base_url or "https://openrouter.ai/api/v1",
        )
    logger.info(f"Using OpenAI-compatible provider '{name}' with base_url={base_url}")
    return OpenAICompatibleProvider(api_key=api_key, model=model, base_url=base_url)
