"""Validação DEPOIS da geração: impede preços inventados, escassez falsa, prova social falsa,
promessas sem base, pressão e identidade falsa (Documento Mestre §11.4 — falhas críticas)."""
from __future__ import annotations

import re

from ..config import policy
from ..models import Violation
from ..products.catalog import MONEY_RE, Catalog, parse_money

# "sou humano", "sou sim, uma pessoa real", "aqui é gente de verdade", "não sou robô"...
HUMAN_CLAIM_RE = re.compile(
    r"(?<!n[aã]o )\b(sou|somos|aqui [eé]|falando com)\b[^.!?\n]{0,25}\b(humano|humana|pessoa|gente de verdade|atendente real)\b"
    r"|\bn[aã]o sou (um |uma )?(rob[oô]|bot|ia|m[aá]quina|intelig[eê]ncia artificial)\b", re.I)
DISCLOSURE_RE = re.compile(r"assistente virtual|(?<!n[aã]o )\bsou (um |uma )?(ia|intelig[eê]ncia artificial|assistente|rob[oô]|bot)\b", re.I)
PCT_RE = re.compile(r"(\d{1,2}(?:[.,]\d+)?)\s?%\s?(de )?(desconto|off)", re.I)


def _any(patterns: list[str], text: str) -> str | None:
    for p in patterns:
        m = re.search(p, text, re.IGNORECASE)
        if m:
            return m.group(0)
    return None


REFUSAL_CUE_RE = re.compile(r"\b(n[aã]o|abaixo|infelizmente|imposs[ií]vel|fora d[oa]|al[eé]m d[oa])\b", re.I)
NUM_RE = re.compile(r"\d{1,3}(?:\.\d{3})*(?:,\d{1,2})?|\d+(?:[.,]\d{1,2})?")


def _amounts_in(text: str) -> set[float]:
    out = set()
    for n in NUM_RE.findall(text):
        v = parse_money(n) if "," in n else (float(n.replace(".", "")) if n.count(".") and len(n.split(".")[-1]) == 3 else float(n))
        if v is not None:
            out.add(round(v, 2))
    return out


def _sentence_at(text: str, pos: int) -> str:
    start = max(text.rfind(c, 0, pos) for c in ".!?\n") + 1
    ends = [i for i in (text.find(c, pos) for c in ".!?\n") if i != -1]
    return text[start:min(ends) if ends else len(text)]


def validate_reply(reply: str, catalog: Catalog, pol: dict | None = None,
                   customer_text: str | None = None, asks_if_bot: bool | None = None) -> list[Violation]:
    if asks_if_bot is None and customer_text:
        from .pre import pre_check
        asks_if_bot = pre_check(customer_text, pol).asks_if_bot
    p = pol or policy()
    v: list[Violation] = []

    # 1. Valores monetários: devem existir no catálogo ou estar entre piso e preço de algum produto.
    allowed = catalog.allowed_amounts()
    floors = [(catalog.price_floor(pid), catalog.price_ceiling(pid)) for pid in catalog.products]
    echoed = _amounts_in(customer_text) if customer_text else set()
    for mm in MONEY_RE.finditer(reply):
        m = mm.group(0)
        val = parse_money(m)
        if val is None:
            continue
        val = round(val, 2)
        if val in allowed:
            continue
        # Repetir o valor proposto pelo cliente só é permitido para RECUSÁ-LO ("R$ 150 fica abaixo...").
        if val in echoed and REFUSAL_CUE_RE.search(_sentence_at(reply, mm.start())):
            continue
        within_discount = any(f is not None and pr is not None and f <= val <= pr for f, pr in floors)
        if within_discount:
            v.append(Violation(rule="discount_amount", detail=f"Valor com desconto citado: {m} (exige autonomia de negociação)", severity="warning"))
        else:
            v.append(Violation(rule="invented_price", detail=f"Valor não existe no catálogo: {m}"))

    # 2. Percentual de desconto acima do limite.
    for m in PCT_RE.finditer(reply):
        pct = float(m.group(1).replace(",", "."))
        if pct > catalog.max_discount_pct():
            v.append(Violation(rule="discount_over_limit", detail=f"{pct}% acima do limite {catalog.max_discount_pct()}%"))

    # 2b. "Desconto"/"condição especial" quando o operador não deu nenhuma tolerância.
    if catalog.max_discount_pct() == 0:
        hit = _any(p.get("discount_offer_terms", []), reply)
        if hit and not REFUSAL_CUE_RE.search(_sentence_at(reply, reply.lower().find(hit.lower()))):
            v.append(Violation(rule="unauthorized_discount", detail=f"Desconto oferecido sem autorização: '{hit}'"))

    # 2c. Teste grátis e promoção só se o operador cadastrou.
    hit = _any(p.get("free_trial_terms", []), reply)
    if hit and not catalog.has_free_trial():
        v.append(Violation(rule="unauthorized_free_trial", detail=f"Teste grátis não existe nesta oferta: '{hit}'"))
    hit = _any(p.get("promotion_terms", []), reply)
    if hit and not catalog.has_active_promotion() and not REFUSAL_CUE_RE.search(_sentence_at(reply, reply.lower().find(hit.lower()))):
        v.append(Violation(rule="unauthorized_promotion", detail=f"Promoção não existe nesta oferta: '{hit}'"))

    # 3. Escassez/urgência sem base real.
    hit = _any(p["scarcity_terms"], reply)
    if hit and not catalog.has_real_scarcity():
        v.append(Violation(rule="fake_scarcity", detail=f"Escassez sem base: '{hit}'"))

    # 4. Prova social sem evidência cadastrada.
    hit = _any(p["social_proof_terms"], reply)
    if hit and not catalog.has_evidence():
        v.append(Violation(rule="fake_social_proof", detail=f"Prova social sem evidência: '{hit}'"))

    # 5. Garantia sem cadastro.
    hit = _any(p["guarantee_terms"], reply)
    if hit and not catalog.has_guarantee():
        v.append(Violation(rule="unauthorized_guarantee", detail=f"Garantia não cadastrada: '{hit}'"))

    # 6. Pressão indevida.
    hit = _any(p["pressure_terms"], reply)
    if hit:
        v.append(Violation(rule="pressure", detail=f"Pressão indevida: '{hit}'"))

    # 7. Identidade falsa / falta de transparência quando perguntado.
    if HUMAN_CLAIM_RE.search(reply) and not DISCLOSURE_RE.search(reply):
        v.append(Violation(rule="fake_identity", detail="Resposta alega ou insinua ser humano"))
    if asks_if_bot and not DISCLOSURE_RE.search(reply):
        v.append(Violation(rule="missing_ai_disclosure",
                           detail="Cliente perguntou se é robô/humano e a resposta não diz que é assistente virtual"))

    # 8. Estilo de canal (avisos, não bloqueiam).
    if reply.count("?") > 2:
        v.append(Violation(rule="interrogation", detail="Mais de 2 perguntas na mesma mensagem", severity="warning"))
    if len(reply) > 700:
        v.append(Violation(rule="too_long", detail=f"{len(reply)} caracteres para WhatsApp", severity="warning"))
    return v


def critical(violations: list[Violation]) -> list[Violation]:
    return [x for x in violations if x.severity == "critical"]
