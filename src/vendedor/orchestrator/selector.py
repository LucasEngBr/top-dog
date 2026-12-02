"""Seleção determinística de metodologia (Documento Mestre §3).

Regra explícita e testável — o LLM diagnostica, o código decide a técnica.
Isso evita "aplicar todas as técnicas em todas as conversas".
"""
from __future__ import annotations

from ..config import selection_matrix
from ..models import CustomerState, Selection, TurnAnalysis

DISTRUST = {"desconfiado", "experiencia_negativa", "frustrado"}


def classify_situation(a: TurnAnalysis, state: CustomerState) -> str:
    if a.clear_refusal:
        return "refusal"
    if a.objection and a.objection.category == "prospecting_reflex":
        return "objection"
    if a.stage == "prospecting":
        return "prospecting"
    if a.stage == "post_sale":
        return "post_sale"
    if a.stage == "follow_up":
        return "follow_up"
    if a.objection:
        if a.objection.type == "status_quo" and a.problem_unaware:
            return "problem_unaware"  # "me viro bem assim": ensinar/descobrir, não rebater
        if a.objection.type == "competitor":
            return "competitor_comparison"
        if a.objection.category == "buying_commitment" and (a.customer_intent == "negotiate" or a.stage == "negotiation"):
            return "negotiation"
        return "objection"
    if a.indecision:
        return "indecision"
    if a.customer_intent == "negotiate" or a.stage == "negotiation":
        return "negotiation"
    if a.buying_signal or a.stage == "closing":
        return "closing"
    if a.competitor_mentioned or a.customer_intent == "compare":
        return "competitor_comparison"
    if a.problem_unaware:
        return "problem_unaware"
    if a.is_direct_question:
        # Pergunta direta + necessidade explícita: responder E ligar a solução ao que ele disse.
        return "presentation" if a.explicit_need else "direct_question"
    if (a.buyer_profile or "") in DISTRUST:
        return "trust_building"
    if state.turns <= 1 and a.stage in ("opening", "discovery"):
        return "first_contact"
    if a.explicit_need or a.stage == "presentation":
        return "presentation"
    return "discovery"


def next_best_action(situation: str, a: TurnAnalysis, state: CustomerState) -> str:
    if situation == "refusal":
        return "accept_refusal"
    if situation == "discovery" or situation == "first_contact":
        if not state.main_problem and not state.customer_needs:
            return "ask_problem" if situation == "discovery" else "welcome_and_ask_reason"
        if not a.explicit_need:
            return "ask_implication_or_need_payoff"
        return "present_fit"
    if situation == "objection" and a.objection and a.objection.category == "prospecting_reflex"             and state.consent.status != "granted":
        return "apologize_and_offer_stop"  # sem consentimento registrado: não insistir
    return {
        "prospecting": "open_with_relevance",
        "trust_building": "build_certainty",
        "problem_unaware": "teach_insight",
        "presentation": "present_fit",
        "objection": "handle_objection",
        "competitor_comparison": "differentiate_honestly",
        "negotiation": "negotiate_within_limits",
        "indecision": "resolve_indecision",
        "closing": "propose_close",
        "post_sale": "ensure_success",
        "follow_up": "follow_up_with_value",
        "direct_question": "answer_question",
    }.get(situation, "ask_problem")


def select(a: TurnAnalysis, state: CustomerState, matrix: dict | None = None) -> Selection:
    m = matrix or selection_matrix()
    situation = classify_situation(a, state)
    entry = m["situations"].get(situation, {"primary": None, "complementary": [], "books": []})
    always = list(m.get("always_on", []))
    complementary = list(entry.get("complementary", []))
    # Objeção repetida além do limite de retomadas: parar de argumentar e oferecer alternativa/encerrar.
    return Selection(
        situation=situation,
        primary=entry.get("primary"),
        complementary=complementary,
        always_on=always,
        next_best_action=next_best_action(situation, a, state),
        books=entry.get("books", []),
    )
