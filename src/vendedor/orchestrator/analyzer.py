"""Interpretação da mensagem: etapa, intenção, objeção, indecisão, fatos novos."""
from __future__ import annotations

from ..models import CustomerState, TurnAnalysis
from ..products.catalog import Catalog
from ..providers.base import LLMProvider

ANALYZER_SYSTEM = """Você é o analista comercial de um agente de vendas. Você NÃO conversa com o cliente:
apenas lê a conversa e devolve um diagnóstico estruturado da ÚLTIMA mensagem do cliente.

Etapas (stage):
- prospecting: contato iniciado por nós sem conversa ainda
- opening: primeira(s) mensagem(ns), cliente ainda não explicou o contexto
- discovery: cliente explicando situação/problema
- education: cliente não percebe o problema, ou compara itens não equivalentes só por preço
- presentation: necessidade explícita identificada; hora de mostrar a solução
- objection: resistência (preço, confiança, prazo, concorrente, autoridade, status quo, ajuste...)
- negotiation: discute condições, desconto, escopo
- decision: tem interesse mas não consegue decidir (indecisão)
- closing: sinais de compra (como pagar, prazo de entrega, "quero")
- post_sale: já comprou
- follow_up: retomando conversa parada
- lost: recusa clara e definitiva

Objeções (Jeb Blount):
- prospecting_reflex: reação automática a abordagem ("não tenho interesse", "manda por e-mail")
- red_herring: pergunta lateral que desvia do objetivo
- micro_commitment: resistência a um passo pequeno (agendar, mandar dado)
- buying_commitment: objeção real à compra (price, budget, trust, competitor, timing, authority, status_quo, fit)
"Tá caro" pode ser budget (não cabe) ou price (não vê valor) — use suspected_cause para a hipótese, só com base.

Indecisão (JOLT) — só se houver interesse + dificuldade de decidir:
- valuation_problem: não sabe comparar/valorar opções
- lack_of_information: sente que precisa pesquisar mais
- outcome_uncertainty: teme que não funcione para ele
Indecisão NÃO é desinteresse.

Regras:
- new_facts: apenas informações NOVAS desta mensagem. stated_by_customer=true só se dito explicitamente.
  Nunca transforme suposição em fato.
- needs_human=true para: reclamação grave, questão jurídica, pedido fora da política, assunto que o
  catálogo não cobre e exige especialista, ou pedido explícito de humano.
- products_mentioned: use somente ids do catálogo informado.
"""


def _state_summary(state: CustomerState) -> str:
    facts = "; ".join(f"{f.key}={f.value} ({f.source}, conf {f.confidence:.1f})" for f in state.facts.values()) or "nenhum"
    objs = "; ".join(f"{o.type}/{o.status}: {o.stated}" for o in state.objections) or "nenhuma"
    return (f"Etapa anterior: {state.stage} | Interesse: {state.intent} | Necessidades: {state.customer_needs or 'nenhuma'}\n"
            f"Problema principal: {state.main_problem or 'desconhecido'} | Produtos de interesse: {state.products_of_interest}\n"
            f"Fatos: {facts}\nObjeções: {objs}")


def analyze(provider: LLMProvider, *, state: CustomerState, history: list[dict], message: str,
            catalog: Catalog, effort: str = "low") -> TurnAnalysis:
    convo = "\n".join(f"{'CLIENTE' if m['role'] == 'user' else 'AGENTE'}: {m['content']}" for m in history)
    products = ", ".join(f"{pid} ({p['name']})" for pid, p in catalog.products.items())
    user = (f"Produtos do catálogo: {products}\n\nMemória do cliente:\n{_state_summary(state)}\n\n"
            f"Conversa recente:\n{convo or '(início)'}\n\nÚLTIMA MENSAGEM DO CLIENTE:\n{message}")
    return provider.generate_structured(
        system=ANALYZER_SYSTEM,
        messages=[{"role": "user", "content": user}],
        schema_model=TurnAnalysis,
        effort=effort,
    )
