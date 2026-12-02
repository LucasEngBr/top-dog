"""Modelos de dados: estado comercial do cliente, análise de turno e resultado do agente."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal, Optional

from pydantic import BaseModel, Field

Stage = Literal[
    "prospecting", "opening", "discovery", "education", "presentation", "objection",
    "negotiation", "decision", "closing", "post_sale", "follow_up", "lost", "opted_out",
]
ObjectionCategory = Literal["prospecting_reflex", "red_herring", "micro_commitment", "buying_commitment"]
ObjectionType = Literal[
    "price", "budget", "trust", "competitor", "timing", "authority", "status_quo", "fit",
    "no_interest", "send_info", "other",
]
IndecisionType = Literal["valuation_problem", "lack_of_information", "outcome_uncertainty"]


def now() -> datetime:
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------- memória
class Fact(BaseModel):
    """Toda informação tem origem, data e grau de confiança (Documento Mestre §6)."""
    key: str
    value: str
    source: Literal["customer_said", "inferred", "system"] = "customer_said"
    confidence: float = 1.0
    at: datetime = Field(default_factory=now)

    @property
    def is_fact(self) -> bool:
        return self.source in ("customer_said", "system") and self.confidence >= 0.8


class ObjectionRecord(BaseModel):
    category: ObjectionCategory
    type: ObjectionType
    stated: str
    suspected_cause: Optional[str] = None
    status: Literal["open", "resolved"] = "open"
    retakes: int = 0
    at: datetime = Field(default_factory=now)


class Consent(BaseModel):
    marketing: bool = False
    status: Literal["not_confirmed", "granted", "denied"] = "not_confirmed"
    source: Optional[str] = None
    at: Optional[datetime] = None


class CustomerState(BaseModel):
    customer_id: str
    channel: str = "whatsapp"
    name: Optional[str] = None
    stage: Stage = "opening"
    intent: Literal["unknown", "low", "medium", "high"] = "unknown"
    customer_needs: list[str] = []
    main_problem: Optional[str] = None
    facts: dict[str, Fact] = {}
    objections: list[ObjectionRecord] = []
    products_of_interest: list[str] = []
    product_fit: Literal["unknown", "under_evaluation", "good", "poor"] = "unknown"
    decision_blocker: Optional[str] = None
    indecision_type: Optional[IndecisionType] = None
    buyer_profile: Optional[str] = None
    consent: Consent = Field(default_factory=Consent)
    opted_out: bool = False
    human_handoff: bool = False
    next_best_action: Optional[str] = None
    topics_asked: list[str] = []          # perguntas já feitas pelo agente (evitar repetição)
    followups_without_reply: int = 0
    turns: int = 0
    updated_at: datetime = Field(default_factory=now)

    def open_objections(self) -> list[ObjectionRecord]:
        return [o for o in self.objections if o.status == "open"]


# ---------------------------------------------------------------- análise do turno (saída do LLM)
class NewFact(BaseModel):
    key: str = Field(description="snake_case, ex.: nome, segmento, num_lojas, orcamento, prazo, decisor, ferramenta_atual")
    value: str
    stated_by_customer: bool = Field(description="true se o cliente disse explicitamente; false se é inferência")
    confidence: float = Field(description="0 a 1")


class ObjectionAnalysis(BaseModel):
    category: ObjectionCategory
    type: ObjectionType
    stated: str = Field(description="o que o cliente disse, resumido")
    suspected_cause: Optional[str] = Field(description="hipótese da causa real; null se não houver base")


class TurnAnalysis(BaseModel):
    summary: str = Field(description="1 frase: o que o cliente quis dizer")
    customer_intent: Literal["buy", "info", "compare", "object", "negotiate", "decline", "chat", "complaint", "other"]
    stage: Stage = Field(description="etapa comercial atual após esta mensagem")
    interest_level: Literal["unknown", "low", "medium", "high"]
    emotion: Optional[str] = Field(description="emoção expressa (ex.: frustração, desconfiança, empolgação) ou null")
    buyer_profile: Optional[str] = Field(description="desconfiado, indeciso, sensível a preço, comparador, objetivo, comunicativo, desinteressado, exigente, negociador, frustrado, nao_consciente, experiencia_negativa, precisa_consultar, pronto_para_comprar ou null")
    is_direct_question: bool = Field(description="cliente pediu uma informação objetiva (preço, prazo, característica)")
    direct_question_topic: Optional[str]
    problem_unaware: bool = Field(description="cliente não percebe o problema/custo ou compara itens não equivalentes só por preço")
    competitor_mentioned: bool
    objection: Optional[ObjectionAnalysis]
    indecision: Optional[IndecisionType] = Field(description="preencher só se há interesse + dificuldade de decidir")
    buying_signal: bool
    clear_refusal: bool = Field(description="recusa clara e definitiva da compra/conversa")
    new_facts: list[NewFact]
    needs: list[str] = Field(description="necessidades/problemas declarados nesta mensagem")
    explicit_need: bool = Field(description="cliente declarou desejo claro de resolver algo")
    products_mentioned: list[str] = Field(description="product_id do catálogo citados ou claramente pretendidos")
    black_swan: Optional[str] = Field(description="informação inesperada relevante (decisor oculto, prazo real, restrição) ou null")
    needs_human: bool
    needs_human_reason: Optional[str]


# ---------------------------------------------------------------- saída do motor
class Selection(BaseModel):
    situation: str
    primary: Optional[str]
    complementary: list[str]
    always_on: list[str]
    next_best_action: str
    books: list[str] = []

    @property
    def skills(self) -> list[str]:
        out = [s for s in [self.primary, *self.complementary, *self.always_on] if s]
        return list(dict.fromkeys(out))


class Violation(BaseModel):
    rule: str
    detail: str
    severity: Literal["critical", "warning"] = "critical"


class AgentTurn(BaseModel):
    customer_id: str
    reply: str
    send: bool                     # pode enviar automaticamente?
    needs_approval: bool
    handoff: bool = False
    reason: Optional[str] = None
    analysis: Optional[TurnAnalysis] = None
    selection: Optional[Selection] = None
    violations: list[Violation] = []
    state: Optional[CustomerState] = None
