"""Provedor Anthropic (Claude) via SDK oficial `anthropic`."""
from __future__ import annotations

import json

import anthropic

from .base import LLMProvider, T, strict_json_schema


class RefusalError(RuntimeError):
    pass


class AnthropicProvider(LLMProvider):
    name = "anthropic"

    def __init__(self, model: str, analyzer_model: str, use_fallbacks: bool = True):
        self.client = anthropic.Anthropic()
        self.model = model
        self.analyzer_model = analyzer_model
        self.use_fallbacks = use_fallbacks

    # ---------------------------------------------------------- análise estruturada
    def generate_structured(self, *, system, messages, schema_model: type[T], effort="low", model=None) -> T:
        response = self.client.messages.create(
            model=model or self.analyzer_model,
            max_tokens=8000,
            system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            messages=messages,
            output_config={
                "effort": effort,
                "format": {"type": "json_schema", "schema": strict_json_schema(schema_model)},
            },
        )
        if response.stop_reason == "refusal":
            raise RefusalError("Modelo recusou a análise")
        text = next(b.text for b in response.content if b.type == "text")
        return schema_model.model_validate(json.loads(text))

    # ---------------------------------------------------------- resposta ao cliente
    def generate_reply(self, *, system, messages, briefing, effort="medium", model=None) -> str:
        # O briefing do turno vai como mensagem de sistema no meio da conversa
        # (instrução do operador), preservando o cache do prefixo estável.
        msgs = list(messages) + [{"role": "system", "content": briefing}]
        kwargs = dict(
            model=model or self.model,
            max_tokens=4000,
            system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            messages=msgs,
            output_config={"effort": effort},
        )
        if self.use_fallbacks:
            response = self.client.beta.messages.create(
                betas=["server-side-fallback-2026-07-01"], fallbacks="default", **kwargs
            )
        else:
            response = self.client.messages.create(**kwargs)
        if response.stop_reason == "refusal":
            raise RefusalError("Modelo recusou gerar a resposta")
        return "".join(b.text for b in response.content if b.type == "text").strip()
