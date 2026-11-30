from __future__ import annotations

import pytest

from app.agent import Agent
from app.config import load_clients
from app.llm import LLMReply, ToolCall
from app.search import Passage
from app.store import InMemoryStore


class FakeLLM:
    """Returns scripted replies in order and records what it was sent."""

    def __init__(self, replies: list[LLMReply] | None = None):
        self.replies = list(replies or [])
        self.calls: list[list[dict]] = []

    def complete(self, messages, tools):
        self.calls.append(messages)
        if not self.replies:
            raise AssertionError("FakeLLM called more times than scripted")
        return self.replies.pop(0)


class FakeRetriever:
    def __init__(self, passages: list[Passage] | None = None):
        self.passages = passages or []
        self.queries: list[tuple[str, str]] = []

    def search(self, index, query, top=3):
        self.queries.append((index, query))
        return self.passages[:top]


@pytest.fixture
def clients():
    return load_clients()


@pytest.fixture
def northstar(clients):
    return clients["northstar"]


@pytest.fixture
def birchcare(clients):
    return clients["birchcare"]


@pytest.fixture
def store():
    return InMemoryStore()


def make_agent(replies=None, passages=None, store=None):
    return Agent(llm=FakeLLM(replies), retriever=FakeRetriever(passages),
                 store=store or InMemoryStore())


__all__ = ["FakeLLM", "FakeRetriever", "LLMReply", "ToolCall", "Passage", "make_agent"]
