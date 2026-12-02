"""Oferta ativa definida pelo OPERADOR (Documento Mestre §7 e §10.1).

O operador diz, em linguagem natural, o que está vendendo e em que condições ("o produto X custa R$ 200,
promoção de R$ 150 até sexta, desconto até 10%, sem teste grátis"). A IA anfitriã converte isso neste
formato e registra com `python -m vendedor.tools offer set`. A partir daí:

- o validador aplica no código: valores permitidos, piso de desconto, teste grátis, garantia, promoção, escassez;
- as regras em texto livre (`operator_rules`) entram no prompt como OBRIGATÓRIAS.

Padrões são RESTRITIVOS: o que o operador não autorizou não existe (desconto 0%, sem teste, sem garantia,
sem promoção, sem prova social). `assumed_defaults()` lista o que foi assumido, para confirmar com o operador.
"""
from __future__ import annotations

import json
import re
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator


class Price(BaseModel):
    value: Optional[float] = Field(None, description="null = sob consulta (o vendedor não informa valor)")
    currency: str = "BRL"
    period: Optional[str] = Field(None, description="ex.: mês, ano; null para pagamento único")


class Promotion(BaseModel):
    price: float
    description: str = ""
    ends_at: Optional[date] = Field(None, description="data final real (AAAA-MM-DD); null = sem prazo")
    conditions: str = ""

    def is_active(self, today: date | None = None) -> bool:
        return self.ends_at is None or self.ends_at >= (today or date.today())


class FreeTrial(BaseModel):
    available: bool = False
    details: str = ""


class Guarantee(BaseModel):
    type: str
    details: str = ""


class OfferProduct(BaseModel):
    product_id: str
    name: str
    description: str = ""
    target_audience: list[str] = []
    problems_solved: list[str] = []
    benefits: list[str] = []
    features: list[str] = []
    differentials: list[str] = []
    limitations: list[str] = []
    price: Price = Field(default_factory=Price)
    payment_conditions: list[str] = []
    max_discount_pct: float = Field(0, ge=0, le=100, description="0 = nenhuma tolerância de desconto")
    promotion: Optional[Promotion] = None
    free_trial: FreeTrial = Field(default_factory=FreeTrial)
    guarantee: Optional[Guarantee] = None
    evidence: list[str] = Field([], description="provas sociais REAIS (depoimentos, números). Vazio = proibido citar")
    inventory_status: Literal["unknown", "available", "low", "limited", "out_of_stock"] = "unknown"
    competitors: list[str] = []
    common_objections: list[str] = []

    @field_validator("product_id")
    @classmethod
    def _slug(cls, v: str) -> str:
        return re.sub(r"[^a-z0-9_]+", "_", v.lower()).strip("_")


class Company(BaseModel):
    name: str
    about: str = ""
    credentials: list[str] = []
    support_hours: str = ""
    payment_link_policy: str = "Link de pagamento/fechamento é feito por um humano após o cliente confirmar."


class Offer(BaseModel):
    company: Company
    products: list[OfferProduct]
    operator_rules: list[str] = Field([], description="instruções do operador em texto, seguidas à risca")
    agent_name: Optional[str] = None
    set_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    source: str = "operator"

    def assumed_defaults(self, raw: dict) -> list[str]:
        """O que o operador NÃO informou e foi assumido no modo restritivo."""
        notes = []
        raw_products = {re.sub(r"[^a-z0-9_]+", "_", p.get("product_id", "").lower()).strip("_"): p
                        for p in raw.get("products", [])}
        for p in self.products:
            r = raw_products.get(p.product_id, {})
            if "max_discount_pct" not in r:
                notes.append(f"{p.name}: desconto não informado → 0% (nenhum desconto)")
            if "free_trial" not in r:
                notes.append(f"{p.name}: teste grátis não informado → NÃO existe")
            if "guarantee" not in r:
                notes.append(f"{p.name}: garantia não informada → NÃO existe")
            if p.price.value is None:
                notes.append(f"{p.name}: sem preço → 'sob consulta' (vendedor não informa valor)")
            if not p.evidence:
                notes.append(f"{p.name}: sem provas sociais cadastradas → vendedor não pode citar depoimentos/números")
            if p.promotion and p.promotion.ends_at is None:
                notes.append(f"{p.name}: promoção sem data final → vendedor NÃO pode criar urgência com ela")
        return notes


def save_offer(offer: Offer, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(offer.model_dump_json(indent=2), encoding="utf-8")


def load_offer_dict(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))
