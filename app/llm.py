"""Thin wrapper around a chat model: Azure AI Foundry in the cloud, or any
OpenAI-compatible server (Ollama, LM Studio, vLLM) running on-prem."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Protocol


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict


@dataclass
class LLMReply:
    content: str | None
    tool_calls: list[ToolCall] = field(default_factory=list)


class LLM(Protocol):
    def complete(self, messages: list[dict], tools: list[dict]) -> LLMReply: ...


class ChatCompletionsLLM:
    """Any client exposing the OpenAI chat-completions API."""

    def __init__(self, client, model: str, temperature: float | None = None):
        self._client = client
        self._deployment = model
        self._temperature = temperature

    def complete(self, messages, tools):
        kwargs: dict = {"tools": tools} if tools else {}
        if self._temperature is not None:  # some newer models only accept the default
            kwargs["temperature"] = self._temperature
        response = self._client.chat.completions.create(
            model=self._deployment,
            messages=messages,
            **kwargs,
        )
        message = response.choices[0].message
        calls = []
        for tc in message.tool_calls or []:
            try:
                args = json.loads(tc.function.arguments or "{}")
            except json.JSONDecodeError:
                args = {}
            calls.append(ToolCall(id=tc.id, name=tc.function.name, arguments=args))
        return LLMReply(content=message.content, tool_calls=calls)


class AzureOpenAILLM(ChatCompletionsLLM):
    def __init__(self, endpoint: str, api_key: str, deployment: str,
                 api_version: str = "2025-04-01-preview", temperature: float | None = None):
        from openai import AzureOpenAI

        super().__init__(
            AzureOpenAI(azure_endpoint=endpoint, api_key=api_key, api_version=api_version),
            deployment, temperature,
        )


class OpenAICompatibleLLM(ChatCompletionsLLM):
    """A model served on the client's own hardware, e.g. Ollama at
    http://localhost:11434/v1. Nothing leaves the building."""

    def __init__(self, base_url: str, model: str, api_key: str | None = None,
                 temperature: float | None = None):
        from openai import OpenAI

        # Local servers usually ignore the key, but the client library requires one.
        super().__init__(OpenAI(base_url=base_url, api_key=api_key or "not-needed"),
                         model, temperature)
