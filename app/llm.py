"""Thin wrapper around a chat model deployed in Azure AI Foundry."""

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


class AzureOpenAILLM:
    def __init__(self, endpoint: str, api_key: str, deployment: str,
                 api_version: str = "2025-04-01-preview", temperature: float | None = None):
        from openai import AzureOpenAI

        self._client = AzureOpenAI(
            azure_endpoint=endpoint, api_key=api_key, api_version=api_version
        )
        self._deployment = deployment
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
