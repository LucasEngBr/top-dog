from __future__ import annotations

from ..config import Settings
from .base import LLMProvider


def get_provider(settings: Settings | None = None) -> LLMProvider:
    s = settings or Settings()
    if s.provider == "anthropic":
        from .anthropic_provider import AnthropicProvider
        return AnthropicProvider(s.model, s.analyzer_model, s.refusal_fallbacks)
    if s.provider == "openai":
        from .openai_provider import OpenAIProvider
        return OpenAIProvider(s.model, s.analyzer_model)
    if s.provider == "fake":
        from .fake import FakeProvider
        return FakeProvider()
    raise ValueError(f"Provedor desconhecido: {s.provider}")
