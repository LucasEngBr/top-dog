"""Provedor determinístico para testes offline (sem chamadas de rede)."""
from __future__ import annotations

from typing import Callable

from .base import LLMProvider, T


class FakeProvider(LLMProvider):
    name = "fake"

    def __init__(self, analyses: list | None = None, replies: list[str] | None = None,
                 reply_fn: Callable[[str, list[dict], str], str] | None = None):
        self.analyses = list(analyses or [])
        self.replies = list(replies or [])
        self.reply_fn = reply_fn
        self.calls: list[dict] = []

    def generate_structured(self, *, system, messages, schema_model: type[T], effort="low", model=None) -> T:
        self.calls.append({"kind": "structured", "messages": messages})
        item = self.analyses.pop(0) if self.analyses else {}
        return item if isinstance(item, schema_model) else schema_model.model_validate(item)

    def generate_reply(self, *, system, messages, briefing, effort="medium", model=None) -> str:
        self.calls.append({"kind": "reply", "messages": messages, "briefing": briefing, "system": system})
        if self.reply_fn:
            return self.reply_fn(system, messages, briefing)
        return self.replies.pop(0) if self.replies else "Entendi! Me conta um pouco mais?"
