"""Provedor OpenAI (opcional). Mantido para cumprir a independência de modelo (Documento Mestre §8.1).

Requer `pip install vendedor[openai]` e OPENAI_API_KEY. Defina VENDEDOR_MODEL com um modelo OpenAI.
"""
from __future__ import annotations

import json

from .base import LLMProvider, T, strict_json_schema


class OpenAIProvider(LLMProvider):
    name = "openai"

    def __init__(self, model: str, analyzer_model: str):
        from openai import OpenAI  # import tardio: dependência opcional

        self.client = OpenAI()
        self.model = model
        self.analyzer_model = analyzer_model

    def generate_structured(self, *, system, messages, schema_model: type[T], effort="low", model=None) -> T:
        resp = self.client.chat.completions.create(
            model=model or self.analyzer_model,
            messages=[{"role": "system", "content": system}, *messages],
            response_format={
                "type": "json_schema",
                "json_schema": {"name": schema_model.__name__, "strict": True,
                                "schema": strict_json_schema(schema_model)},
            },
        )
        return schema_model.model_validate(json.loads(resp.choices[0].message.content))

    def generate_reply(self, *, system, messages, briefing, effort="medium", model=None) -> str:
        resp = self.client.chat.completions.create(
            model=model or self.model,
            messages=[{"role": "system", "content": system}, *messages,
                      {"role": "system", "content": briefing}],
        )
        return (resp.choices[0].message.content or "").strip()
