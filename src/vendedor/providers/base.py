"""Camada de abstração de modelos (Documento Mestre §8.1): o cérebro comercial não depende do provedor."""
from __future__ import annotations

import copy
from abc import ABC, abstractmethod
from typing import Any, TypeVar

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


class LLMProvider(ABC):
    name: str = "base"

    @abstractmethod
    def generate_structured(self, *, system: str, messages: list[dict], schema_model: type[T],
                            effort: str = "low", model: str | None = None) -> T:
        """Retorna uma instância validada de `schema_model`."""

    @abstractmethod
    def generate_reply(self, *, system: str, messages: list[dict], briefing: str,
                       effort: str = "medium", model: str | None = None) -> str:
        """Gera a mensagem ao cliente.

        `system` é estável (cacheável). `briefing` é a orientação volátil do turno
        (habilidades, estado, conhecimento recuperado) e deve ser entregue ao modelo
        como instrução do operador — nunca como fala do cliente.
        """


def strict_json_schema(model: type[BaseModel]) -> dict[str, Any]:
    """JSON Schema estrito (sem $ref, additionalProperties=false, todos os campos required)."""
    schema = model.model_json_schema()
    defs = schema.pop("$defs", {})

    def resolve(node: Any) -> Any:
        if isinstance(node, dict):
            if "$ref" in node:
                ref = node["$ref"].split("/")[-1]
                merged = copy.deepcopy(defs[ref])
                extra = {k: v for k, v in node.items() if k != "$ref"}
                merged.update(extra)
                return resolve(merged)
            out = {k: resolve(v) for k, v in node.items() if k not in ("title", "default")}
            if out.get("type") == "object" and "properties" in out:
                out["additionalProperties"] = False
                out["required"] = list(out["properties"].keys())
            return out
        if isinstance(node, list):
            return [resolve(x) for x in node]
        return node

    return resolve(schema)
