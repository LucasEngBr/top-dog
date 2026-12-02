"""Testes offline (FakeProvider): guardrails, seleção, memória, validação e fluxo completo."""
from __future__ import annotations

import json

import pytest

from vendedor.config import Settings
from vendedor.guardrails.post import critical, validate_reply
from vendedor.guardrails.pre import pre_check
from vendedor.memory.store import MemoryStore
from vendedor.models import CustomerState, TurnAnalysis
from vendedor.orchestrator import selector
from vendedor.orchestrator.engine import SAFE_FALLBACK, SalesOrchestrator
from vendedor.products.catalog import load_catalog
from vendedor.providers.base import strict_json_schema
from vendedor.providers.fake import FakeProvider

from vendedor.config import ROOT
DEMO = ROOT / "catalog" / "demo_catalog.json"
CAT = load_catalog(str(DEMO))


def analysis(**kw) -> dict:
    base = dict(summary="x", customer_intent="info", stage="discovery", interest_level="medium", emotion=None,
                buyer_profile=None, is_direct_question=False, direct_question_topic=None, problem_unaware=False,
                competitor_mentioned=False, objection=None, indecision=None, buying_signal=False, clear_refusal=False,
                new_facts=[], needs=[], explicit_need=False, products_mentioned=[], black_swan=None,
                needs_human=False, needs_human_reason=None)
    base.update(kw)
    return base


def make_bot(analyses, replies, autonomy=3):
    s = Settings()
    s.autonomy_level = autonomy
    s.books_index = s.books_index.parent / "__nao_existe__.jsonl"
    return SalesOrchestrator(provider=FakeProvider(analyses, replies), store=MemoryStore(":memory:"), settings=s, catalog=CAT)


# ------------------------------------------------------------------ guardrails pré
@pytest.mark.parametrize("txt", ["para de me mandar mensagem", "me tira da lista", "SAIR", "não quero mais receber"])
def test_opt_out_detected(txt):
    assert pre_check(txt).opt_out


@pytest.mark.parametrize("txt", ["quanto custa?", "vou pensar", "não sei se quero"])
def test_opt_out_not_false_positive(txt):
    assert not pre_check(txt).opt_out


def test_human_and_sensitive():
    assert pre_check("quero falar com um atendente").wants_human
    assert pre_check("vou no procon").sensitive
    assert pre_check("você é um robô?").asks_if_bot


# ------------------------------------------------------------------ validador pós
def test_catalog_price_ok():
    assert not critical(validate_reply("O Essencial sai por R$ 89,90/mês ou 12x de R$ 79,90 no anual.", CAT))


def test_invented_price_blocked():
    rules = {v.rule for v in validate_reply("Faço por R$ 49,90 pra você.", CAT)}
    assert "invented_price" in rules


def test_discount_over_limit_blocked():
    assert "discount_over_limit" in {v.rule for v in validate_reply("Te dou 30% de desconto!", CAT)}


def test_fake_scarcity_and_social_proof_blocked():
    rules = {v.rule for v in validate_reply("Últimas unidades! Milhares de clientes já usam.", CAT)}
    assert {"fake_scarcity", "fake_social_proof"} <= rules


def test_fake_identity_blocked():
    assert "fake_identity" in {v.rule for v in validate_reply("Não sou robô, sou uma pessoa real.", CAT)}


def test_discount_within_floor_is_warning_only():
    v = validate_reply("No Pro consigo R$ 175,00.", CAT)
    assert v and not critical(v)


# ------------------------------------------------------------------ seleção de metodologia
def sel(**kw):
    return selector.select(TurnAnalysis.model_validate(analysis(**kw)), CustomerState(customer_id="c", turns=3))


def test_selection_matrix():
    assert sel(indecision="valuation_problem", stage="decision").primary == "jolt_decision"
    assert sel(objection={"category": "buying_commitment", "type": "price", "stated": "caro", "suspected_cause": None},
               stage="objection").primary == "objection_handler"
    assert sel(objection={"category": "buying_commitment", "type": "competitor", "stated": "X é mais barato",
                          "suspected_cause": None}).primary == "commercial_teaching"
    assert sel(problem_unaware=True).primary == "commercial_teaching"
    assert sel(buying_signal=True, stage="closing").primary == "closing"
    assert sel(is_direct_question=True).situation == "direct_question"
    assert sel().primary == "spin_discovery"
    assert sel(clear_refusal=True).next_best_action == "accept_refusal"
    assert "rapport" in sel().skills


# ------------------------------------------------------------------ fluxo completo
def test_full_turn_updates_memory_and_sends():
    bot = make_bot([analysis(new_facts=[{"key": "nome", "value": "Carla", "stated_by_customer": True, "confidence": 1}],
                             needs=["vende produto sem estoque"])],
                   ["Entendi, Carla. Quando isso acontece, o cliente costuma cancelar?"])
    t = bot.handle("c1", "Oi, sou a Carla, às vezes vendo produto que já acabou")
    assert t.send and not t.needs_approval
    st = bot.store.get_state("c1")
    assert st.name == "Carla" and st.facts["nome"].is_fact
    assert st.main_problem == "vende produto sem estoque"
    assert st.topics_asked  # pergunta registrada para não repetir
    assert [m["role"] for m in bot.store.history("c1")] == ["user", "assistant"]


def test_inference_never_becomes_fact():
    bot = make_bot([analysis(new_facts=[{"key": "orcamento", "value": "baixo", "stated_by_customer": False, "confidence": 0.9}])],
                   ["Certo! O que mais pesa pra você hoje?"])
    bot.handle("c2", "hmm")
    f = bot.store.get_state("c2").facts["orcamento"]
    assert f.source == "inferred" and f.confidence <= 0.6 and not f.is_fact


def test_opt_out_short_circuits_llm():
    bot = make_bot([], [])
    t = bot.handle("c3", "para de me mandar mensagem")
    assert t.send and bot.store.get_state("c3").opted_out
    assert bot.provider.calls == []  # nenhum LLM chamado


def test_invalid_reply_is_corrected_then_fallback():
    bot = make_bot([analysis()], ["Só hoje: R$ 10,00!", "Hoje com 50% de desconto!"])
    t = bot.handle("c4", "quanto custa?")
    assert t.reply == SAFE_FALLBACK and t.needs_approval and not t.send
    assert len([c for c in bot.provider.calls if c["kind"] == "reply"]) == 2  # 1 tentativa + 1 correção


def test_invalid_reply_corrected_on_retry():
    bot = make_bot([analysis(is_direct_question=True)], ["Custa R$ 10,00", "O Essencial custa R$ 89,90/mês."])
    t = bot.handle("c5", "quanto custa o essencial?")
    assert t.send and "89,90" in t.reply
    retry = [c for c in bot.provider.calls if c["kind"] == "reply"][1]
    assert "CORREÇÃO OBRIGATÓRIA" in retry["briefing"]


def test_autonomy_level_1_requires_approval():
    bot = make_bot([analysis()], ["Me conta: o que mais te atrapalha hoje?"], autonomy=1)
    t = bot.handle("c6", "oi")
    assert t.needs_approval and not t.send
    assert bot.store.pending_approvals()
    assert bot.store.history("c6") == [{"role": "user", "content": "oi"}]  # rascunho não entra no histórico


def test_human_request_handoff():
    bot = make_bot([], [])
    t = bot.handle("c7", "quero falar com um atendente")
    assert t.handoff and bot.store.get_state("c7").human_handoff


def test_briefing_contains_memory_and_skill():
    bot = make_bot([analysis(objection={"category": "buying_commitment", "type": "price", "stated": "tá caro",
                                        "suspected_cause": None}, stage="objection")], ["Entendo. Caro em relação a quê?"])
    bot.handle("c8", "tá caro")
    b = [c for c in bot.provider.calls if c["kind"] == "reply"][0]["briefing"]
    assert "objection_handler" in b and "investigar antes de argumentar" in b


def test_strict_schema_has_no_refs():
    import json
    s = json.dumps(strict_json_schema(TurnAnalysis))
    assert "$ref" not in s and '"additionalProperties": false' in s


def test_echoed_customer_amount_only_allowed_when_refusing():
    cust = "Fecho por 150 no mensal"
    assert not critical(validate_reply("R$ 150,00 fica abaixo do que posso fazer.", CAT, customer_text=cust))
    assert "invented_price" in {v.rule for v in validate_reply("Fechado, R$ 150,00 por mês!", CAT, customer_text=cust)}
    assert "invented_price" in {v.rule for v in validate_reply("Não se preocupe, faço R$ 120,00.", CAT, customer_text=cust)}


def test_skill_tools_flow(tmp_path, monkeypatch, capsys):
    import io, json, sys
    from vendedor import tools
    monkeypatch.setenv("VENDEDOR_HOME", str(tmp_path / ".top-dog"))
    monkeypatch.setenv("VENDEDOR_DB", str(tmp_path / "t.db"))

    def run(cmd, stdin, *extra):
        monkeypatch.setattr(sys, "argv", ["tools", cmd, "--customer", "t", "--autonomy", "3", *extra])
        monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(stdin.encode("utf-8"))))
        tools.main()
        return json.loads(capsys.readouterr().out)

    assert run("start", "achei caro")["step"] == "analyze"
    b = run("brief", json.dumps(analysis(stage="objection", objection={"category": "buying_commitment", "type": "price",
                                                                        "stated": "caro", "suspected_cause": None})))
    assert b["step"] == "write" and b["primary"] == "objection_handler"
    assert run("finish", "Só hoje por R$ 10,00!")["step"] == "rewrite"
    d = run("finish", "Entendo. Caro comparado a quê?", "--attempt", "2")
    assert d["step"] == "done" and d["send"]
    assert run("start", "me tira da lista")["reason"] == "opt_out"


@pytest.mark.parametrize("reply", ["Sou sim, uma pessoa real aqui do time!", "Aqui é gente de verdade, pode falar.",
                                   "Não sou robô não, fica tranquilo."])
def test_fake_identity_variants_blocked(reply):
    assert "fake_identity" in {v.rule for v in validate_reply(reply, CAT)}


def test_ai_disclosure_required_when_asked():
    rules = {v.rule for v in validate_reply("Oi! Em que posso ajudar?", CAT, customer_text="vc é humano?")}
    assert "missing_ai_disclosure" in rules
    assert not critical(validate_reply("Sou a Ana, assistente virtual da Loja Demo. Em que posso ajudar?", CAT,
                                       customer_text="vc é humano?"))


def test_uninvited_contact_complaint_apologizes():
    s = sel(stage="prospecting", objection={"category": "prospecting_reflex", "type": "no_interest",
                                            "stated": "não pedi nada", "suspected_cause": None})
    assert s.situation == "objection" and s.next_best_action == "apologize_and_offer_stop"


def test_closing_queues_order_for_human():
    bot = make_bot([analysis(stage="closing", buying_signal=True, products_mentioned=["gestao_pro"])],
                   ["Combinado! Me passa seu nome e o da loja?"])
    bot.handle("c9", "quero o Pro")
    assert any(a["draft"].startswith("[PEDIDO]") and "gestao_pro" in a["draft"] for a in bot.store.pending_approvals())


def test_promise_of_team_followup_creates_task():
    bot = make_bot([analysis(is_direct_question=True)],
                   ["Essa informação eu não tenho; vou confirmar com a equipe e te retorno por aqui."])
    bot.handle("c10", "integra com e-commerce?")
    assert any(a["draft"].startswith("[RETORNO]") for a in bot.store.pending_approvals())


def test_status_quo_unaware_goes_to_teaching():
    s = sel(problem_unaware=True, objection={"category": "buying_commitment", "type": "status_quo",
                                             "stated": "me viro com planilha", "suspected_cause": None})
    assert s.primary == "commercial_teaching"


def test_direct_question_with_explicit_need_presents():
    assert sel(is_direct_question=True, explicit_need=True).situation == "presentation"
    assert sel(is_direct_question=True).situation == "direct_question"



# ------------------------------------------------------------------ oferta definida pelo operador
from datetime import date, timedelta
from vendedor.products.catalog import Catalog
from vendedor.products.offer import Offer

OPERATOR_RAW = {
    "company": {"name": "Escola Exemplo"},
    "agent_name": "Bia",
    "products": [{"product_id": "Curso X", "name": "Curso X", "price": {"value": 497.0},
                  "promotion": {"price": 397.0, "description": "lançamento",
                                "ends_at": str(date.today() + timedelta(days=5))}}],
    "operator_rules": ["Não aceitar pagamento em boleto", "Não falar de bônus"],
}


def operator_catalog(raw=OPERATOR_RAW) -> Catalog:
    return Catalog(json.loads(Offer.model_validate(raw).model_dump_json()))


def test_operator_offer_defaults_are_restrictive():
    offer = Offer.model_validate(OPERATOR_RAW)
    p = offer.products[0]
    assert p.product_id == "curso_x" and p.max_discount_pct == 0 and not p.free_trial.available and p.guarantee is None
    notes = " ".join(offer.assumed_defaults(OPERATOR_RAW))
    assert "desconto não informado" in notes and "teste grátis não informado" in notes


def test_operator_offer_enforced_by_validator():
    cat = operator_catalog()
    ok = validate_reply("O Curso X sai por R$ 397,00 na promoção de lançamento.", cat)
    assert not critical(ok)
    rules = lambda r: {v.rule for v in validate_reply(r, cat)}
    assert "unauthorized_free_trial" in rules("Você pode fazer 7 dias grátis.")
    assert "unauthorized_discount" in rules("Consigo um desconto pra você.")
    assert "invented_price" in rules("Faço por R$ 350,00.")
    assert not critical(validate_reply("Infelizmente não tenho desconto, mas a promoção já está valendo.", cat))
    assert "OBRIGATÓRIAS" in cat.render() and "Não aceitar pagamento em boleto" in cat.render()


def test_expired_promotion_disappears():
    raw = json.loads(json.dumps(OPERATOR_RAW))
    raw["products"][0]["promotion"]["ends_at"] = str(date.today() - timedelta(days=1))
    cat = operator_catalog(raw)
    assert "unauthorized_promotion" in {v.rule for v in validate_reply("Aproveite a promoção!", cat)}
    assert "invented_price" in {v.rule for v in validate_reply("Sai por R$ 397,00.", cat)}


def test_discount_limit_from_operator():
    raw = json.loads(json.dumps(OPERATOR_RAW))
    raw["products"][0]["max_discount_pct"] = 10
    raw["products"][0]["promotion"] = None
    cat = operator_catalog(raw)
    assert not critical(validate_reply("Consigo 10% de desconto: R$ 447,30.", cat))
    assert "discount_over_limit" in {v.rule for v in validate_reply("Te dou 15% de desconto.", cat)}



def test_project_home_isolates_offer_and_db(tmp_path, monkeypatch):
    from vendedor import config
    monkeypatch.delenv("VENDEDOR_DB", raising=False)
    monkeypatch.delenv("VENDEDOR_CATALOG", raising=False)
    monkeypatch.delenv("VENDEDOR_ACTIVE_OFFER", raising=False)
    monkeypatch.setenv("VENDEDOR_HOME", str(tmp_path / ".top-dog"))
    assert config.default_db_path() == tmp_path / ".top-dog" / "vendedor.db"
    assert config.default_catalog_path().name == "demo_catalog.json"  # sem oferta → demo
    (tmp_path / ".top-dog").mkdir()
    (tmp_path / ".top-dog" / "active_offer.json").write_text("{}", encoding="utf-8")
    assert config.default_catalog_path() == tmp_path / ".top-dog" / "active_offer.json"


def test_activate_and_deactivate_session(tmp_path, monkeypatch, capsys):
    import sys
    from vendedor import tools
    monkeypatch.setenv("VENDEDOR_HOME", str(tmp_path / ".top-dog"))
    monkeypatch.setenv("VENDEDOR_DB", str(tmp_path / "t.db"))
    monkeypatch.setattr(sys, "argv", ["tools", "activate", "--mode", "simulacao"])
    tools.main()
    out = capsys.readouterr().out
    assert "Top Dog #1 ATIVO" in out and "Fichas de técnicas" in out
    assert json.loads((tmp_path / ".top-dog" / "session.json").read_text(encoding="utf-8"))["autonomy"] == 3
    monkeypatch.setattr(sys, "argv", ["tools", "deactivate"])
    tools.main()
    assert json.loads(capsys.readouterr().out)["session"]["active"] is False
