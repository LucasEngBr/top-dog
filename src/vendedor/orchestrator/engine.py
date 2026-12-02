"""Sales Orchestrator — fluxo de execução do Documento Mestre §4.3.

MENSAGEM → IDENTIFICAR CLIENTE → HISTÓRICO → (guardrails pré) → INTERPRETAR → ETAPA → ATUALIZAR PERFIL
→ DIAGNOSTICAR → SELECIONAR HABILIDADE → CONHECIMENTO/PRODUTOS → GERAR E VALIDAR → ENVIAR OU APROVAÇÃO → REGISTRAR
"""
from __future__ import annotations

import logging
import re

from ..config import Settings, policy
from ..guardrails.post import critical, validate_reply
from ..guardrails.pre import handoff_message, opt_out_message, pre_check
from ..knowledge.cards import load_cards
from ..knowledge.retrieval import get_retriever
from ..memory.store import MemoryStore
from ..models import AgentTurn, Fact, ObjectionRecord, CustomerState, Selection, TurnAnalysis, Violation, now
from ..products.catalog import Catalog, load_catalog
from ..providers import get_provider
from ..providers.base import LLMProvider
from . import analyzer, composer, selector

log = logging.getLogger("vendedor")

SAFE_FALLBACK = "Deixa eu confirmar essa informação com a equipe e já te retorno por aqui, combinado?"
PROMISED_FOLLOWUP_RE = re.compile(
    r"(confirmar|verificar|levar|passar|consultar|checar)[^.!?]{0,60}\b(equipe|time|respons[aá]vel)\b"
    r"|te (retorno|respondo|aviso)", re.I)
DELICATE = {"objection", "negotiation", "competitor_comparison", "closing", "refusal"}


class SalesOrchestrator:
    def __init__(self, provider: LLMProvider | None = None, store: MemoryStore | None = None,
                 catalog: Catalog | None = None, settings: Settings | None = None, pol: dict | None = None):
        self.s = settings or Settings()
        self.provider = provider or get_provider(self.s)
        self.store = store or MemoryStore(self.s.db_path)
        self.catalog = catalog or load_catalog(str(self.s.catalog_path))
        self.pol = pol or policy()
        self.cards = load_cards(str(self.s.cards_dir))
        self.retriever = get_retriever(str(self.s.books_index))
        self.autonomy = self.s.autonomy_level or int(self.pol.get("autonomy_level", 1))
        self.system_prompt = composer.build_system(
            self.catalog.company.get("name") or self.pol.get("company_name", "empresa"),
            self.catalog.data.get("agent_name") or self.pol.get("agent_name", "Assistente"), self.cards, self.catalog)

    # ------------------------------------------------------------------ API pública
    def handle(self, customer_id: str, text: str, channel: str = "whatsapp") -> AgentTurn:
        state = self.store.get_state(customer_id, channel)
        history = self.store.history(customer_id, self.s.history_turns)
        self.store.add_message(customer_id, "user", text)
        state.turns += 1
        state.followups_without_reply = 0

        # 1. Segurança, consentimento e regras (determinístico)
        pre = pre_check(text, self.pol)
        if pre.opt_out:
            state.opted_out = True
            state.stage = "opted_out"
            state.consent.marketing = False
            state.consent.status = "denied"
            state.consent.at = now()
            state.next_best_action = "respect_opt_out"
            return self._finish(state, opt_out_message(self.catalog.company.get("name", "nossa empresa")),
                                send=True, reason="opt_out")
        if pre.must_handoff:
            return self._handoff(state, sensitive=pre.sensitive, reason="sensitive" if pre.sensitive else "customer_requested_human")

        # 2–5. Interpretar, etapa, memória, diagnóstico
        try:
            a = analyzer.analyze(self.provider, state=state, history=history, message=text,
                                 catalog=self.catalog, effort=self.s.analyzer_effort)
        except Exception as e:  # falha do modelo nunca vira resposta inventada
            log.exception("falha na análise")
            return self._finish(state, SAFE_FALLBACK, send=False, approval=True, reason=f"analysis_error: {e}")
        self._update_state(state, a)
        if a.needs_human:
            return self._handoff(state, sensitive=False, reason=a.needs_human_reason or "analyzer_needs_human", analysis=a)

        # 6. Selecionar metodologia
        sel = selector.select(a, state)
        state.next_best_action = sel.next_best_action

        # 7. Recuperar conhecimento dos livros
        passages = self._retrieve(a, sel)

        # 8–9. Gerar e validar
        reply, violations = self._generate(state, a, sel, passages, history, text, pre.asks_if_bot)
        crit = critical(violations)

        # 10. Enviar ou solicitar aprovação
        approval, reason = self._needs_approval(sel, violations)
        if crit:
            reply, approval, reason = SAFE_FALLBACK, True, "validation_failed"
        if a.objection:
            for o in state.objections:
                if o.type == a.objection.type and o.status == "open":
                    o.retakes += 1
        self._remember_question(state, reply)
        return self._finish(state, reply, send=not approval, approval=approval, reason=reason,
                            analysis=a, selection=sel, violations=violations, passages=passages)

    # ------------------------------------------------------------------ etapas internas
    def _update_state(self, state: CustomerState, a: TurnAnalysis) -> None:
        state.stage = "lost" if a.clear_refusal else a.stage
        if a.interest_level != "unknown":
            state.intent = a.interest_level
        if a.buyer_profile:
            state.buyer_profile = a.buyer_profile
        for need in a.needs:
            if need not in state.customer_needs:
                state.customer_needs.append(need)
        if a.needs and not state.main_problem:
            state.main_problem = a.needs[0]
        for f in a.new_facts:
            src = "customer_said" if f.stated_by_customer else "inferred"
            conf = max(0.0, min(1.0, f.confidence if f.stated_by_customer else min(f.confidence, 0.6)))
            existing = state.facts.get(f.key)
            if existing and existing.source == "customer_said" and src == "inferred":
                continue  # inferência nunca sobrescreve fato declarado
            state.facts[f.key] = Fact(key=f.key, value=f.value, source=src, confidence=conf)
            if f.key in ("nome", "name") and f.stated_by_customer:
                state.name = f.value
        for pid in a.products_mentioned:
            if pid in self.catalog.products and pid not in state.products_of_interest:
                state.products_of_interest.append(pid)
        if a.objection:
            o = a.objection
            same = [x for x in state.objections if x.type == o.type and x.status == "open"]
            for x in same:  # causa revelada depois atualiza a objeção já aberta
                if o.suspected_cause:
                    x.suspected_cause = o.suspected_cause
            if not same:
                state.objections.append(ObjectionRecord(category=o.category, type=o.type, stated=o.stated,
                                                        suspected_cause=o.suspected_cause))
        elif a.buying_signal:
            for x in state.objections:
                x.status = "resolved"
        state.indecision_type = a.indecision
        if a.black_swan:
            state.decision_blocker = a.black_swan
        if a.explicit_need and state.product_fit == "unknown":
            state.product_fit = "under_evaluation"

    def _retrieve(self, a: TurnAnalysis, sel: Selection) -> list[dict]:
        if not self.retriever.available:
            return []
        kw = []
        for s in sel.skills:
            kw += self.cards.get(s, {}).get("retrieval_keywords", [])[:4]
        q = " ".join([a.summary, a.objection.stated if a.objection else "", a.indecision or "", *kw])
        return self.retriever.search(q, skills=[s for s in [sel.primary, *sel.complementary] if s],
                                     books=sel.books, k=3)

    def _generate(self, state, a, sel, passages, history, text, asks_if_bot) -> tuple[str, list[Violation]]:
        messages = self._as_messages(history + [{"role": "user", "content": text}])
        feedback = None
        reply, violations = "", []
        for _ in range(2):  # 1 tentativa + 1 correção
            briefing = composer.build_briefing(
                selection=sel, analysis=a, state=state, cards=self.cards, passages=passages,
                asks_if_bot=asks_if_bot, max_retakes=int(self.pol.get("max_retakes_per_objection", 1)),
                feedback=feedback)
            reply = self.provider.generate_reply(system=self.system_prompt, messages=messages,
                                                 briefing=briefing, effort=self.s.reply_effort)
            violations = validate_reply(reply, self.catalog, self.pol, customer_text=text)
            if not critical(violations):
                break
            feedback = critical(violations)
        return reply, violations

    @staticmethod
    def _as_messages(history: list[dict]) -> list[dict]:
        """Garante alternância user/assistant exigida pela API (mescla mensagens consecutivas)."""
        out: list[dict] = []
        for m in history:
            role = "assistant" if m["role"] == "assistant" else "user"
            if out and out[-1]["role"] == role:
                out[-1]["content"] += "\n" + m["content"]
            else:
                out.append({"role": role, "content": m["content"]})
        while out and out[0]["role"] != "user":
            out.pop(0)
        return out

    def _needs_approval(self, sel: Selection, violations: list[Violation]) -> tuple[bool, str | None]:
        if self.autonomy <= 1:
            return True, "autonomy_level_1"
        if any(v.rule == "discount_amount" for v in violations) and self.autonomy < 3:
            return True, "discount_requires_approval"
        if self.autonomy == 2 and sel.situation in DELICATE:
            return True, f"delicate_situation:{sel.situation}"
        return False, None

    @staticmethod
    def _remember_question(state: CustomerState, reply: str) -> None:
        qs = re.findall(r"[^.!?\n]*\?", reply)
        for q in qs[:2]:
            q = q.strip()
            if q and q not in state.topics_asked:
                state.topics_asked.append(q[:140])
        state.topics_asked = state.topics_asked[-15:]

    def _handoff(self, state: CustomerState, sensitive: bool, reason: str, analysis: TurnAnalysis | None = None) -> AgentTurn:
        state.human_handoff = True
        state.next_best_action = "hand_off_to_human"
        return self._finish(state, handoff_message(sensitive), send=True, handoff=True, reason=reason, analysis=analysis)

    def _finish(self, state: CustomerState, reply: str, *, send: bool, approval: bool = False, handoff: bool = False,
                reason: str | None = None, analysis=None, selection=None, violations=None, passages=None) -> AgentTurn:
        cid = state.customer_id
        if send:
            self.store.add_message(cid, "assistant", reply, {"reason": reason})
        if approval:
            self.store.queue_approval(cid, reply, reason or "")
        if handoff:
            self.store.queue_approval(cid, "[HANDOFF] cliente aguardando atendimento humano\n" + self._case_summary(state),
                                      reason or "handoff")
        if send and PROMISED_FOLLOWUP_RE.search(reply):
            # O agente prometeu retorno da equipe: a promessa vira tarefa para um humano.
            self.store.queue_approval(cid, "[RETORNO] agente prometeu retorno da equipe\nResposta enviada: " + reply
                                      + "\n" + self._case_summary(state), "promised_followup")
        if send and state.stage == "closing" and not any(
                a["customer_id"] == cid and a["draft"].startswith("[PEDIDO]") for a in self.store.pending_approvals()):
            # Pagamento/ativação são feitos por humano (catálogo: payment_link_policy).
            self.store.queue_approval(cid, "[PEDIDO] cliente pronto para fechar\n" + self._case_summary(state), "order_ready")
        self.store.save_state(state)
        self.store.log_event(cid, "turn", {
            "reason": reason, "send": send, "approval": approval, "handoff": handoff,
            "analysis": analysis.model_dump() if analysis else None,
            "selection": selection.model_dump() if selection else None,
            "violations": [v.model_dump() for v in (violations or [])],
            "sources": [{"book": p["book"], "chapter": p.get("chapter"), "page": p.get("page")} for p in (passages or [])],
            "reply": reply,
        })
        return AgentTurn(customer_id=cid, reply=reply, send=send, needs_approval=approval, handoff=handoff,
                         reason=reason, analysis=analysis, selection=selection, violations=violations or [], state=state)

    def _case_summary(self, state: CustomerState) -> str:
        last = [m["content"] for m in self.store.history(state.customer_id, 6) if m["role"] == "user"]
        facts = "; ".join(f"{f.key}={f.value}" for f in state.facts.values() if f.is_fact)
        return (f"Última mensagem: {last[-1] if last else '-'}\nProdutos: {', '.join(state.products_of_interest) or '-'}"
                f" | Etapa: {state.stage} | Necessidades: {'; '.join(state.customer_needs) or '-'}\nFatos: {facts or '-'}")

    # ------------------------------------------------------------------ aprovação
    def approve(self, approval_id: int, final_text: str | None = None) -> dict | None:
        res = self.store.resolve_approval(approval_id, True, final_text)
        if res and not res["final_text"].startswith(("[HANDOFF]", "[PEDIDO]", "[RETORNO]")):
            self.store.add_message(res["customer_id"], "assistant", res["final_text"], {"approved": approval_id})
        return res
