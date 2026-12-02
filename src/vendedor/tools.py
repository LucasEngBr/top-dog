"""Ferramentas para o MODO SKILL: a IA anfitriã (Claude Code ou Codex) é o cérebro do vendedor.

A IA anfitriã interpreta a mensagem e escreve a resposta; estas ferramentas fazem a parte determinística
(memória, guardrails, seleção de técnica, busca nos livros, validação, registro). Nenhuma chamada de API.

Fluxo por mensagem do cliente (texto sempre via stdin, em UTF-8):

    echo "<mensagem>"        | python -m vendedor.tools start  --customer C
    echo '<analysis JSON>'   | python -m vendedor.tools brief  --customer C
    echo "<resposta>"        | python -m vendedor.tools finish --customer C

Outros: system | state | schema | approvals | approve | reset
"""
from __future__ import annotations

import argparse
from pathlib import Path
import json
import os
import sys

from pydantic import ValidationError

from .guardrails.post import critical, validate_reply
from .guardrails.pre import opt_out_message, pre_check
from .models import TurnAnalysis, now
from .orchestrator import composer, selector
from .orchestrator.engine import SAFE_FALLBACK, SalesOrchestrator
from .providers.base import strict_json_schema
from .providers.fake import FakeProvider


def _out(obj) -> None:
    print(json.dumps(obj, ensure_ascii=False, indent=2, default=str))


INPUT_FILE: str | None = None  # --in: lê o texto de um arquivo UTF-8 (recomendado no PowerShell)


def _stdin() -> str:
    if INPUT_FILE:
        return Path(INPUT_FILE).read_text(encoding="utf-8-sig").strip()
    data = sys.stdin.buffer.read()
    return data.decode("utf-8-sig", errors="replace").strip()


def _bot(autonomy: int | None) -> SalesOrchestrator:
    if autonomy:
        os.environ["VENDEDOR_AUTONOMY"] = str(autonomy)
    return SalesOrchestrator(provider=FakeProvider())  # provedor nunca é chamado neste modo


def _last_user_text(bot: SalesOrchestrator, cid: str) -> str:
    for m in reversed(bot.store.history(cid, 10)):
        if m["role"] == "user":
            return m["content"]
    return ""


def _last_analysis(bot: SalesOrchestrator, cid: str) -> TurnAnalysis | None:
    ev = bot.store.events(cid, "analysis")
    return TurnAnalysis.model_validate(json.loads(ev[-1]["payload_json"])) if ev else None


# ------------------------------------------------------------------ passos do turno
def cmd_start(bot: SalesOrchestrator, cid: str, channel: str) -> None:
    text = _stdin()
    if not text:
        sys.exit("mensagem vazia no stdin")
    state = bot.store.get_state(cid, channel)
    history = bot.store.history(cid, bot.s.history_turns)
    bot.store.add_message(cid, "user", text)
    state.turns += 1
    state.followups_without_reply = 0
    pre = pre_check(text, bot.pol)

    if pre.opt_out:
        state.opted_out, state.stage = True, "opted_out"
        state.consent.marketing, state.consent.status, state.consent.at = False, "denied", now()
        state.next_best_action = "respect_opt_out"
        t = bot._finish(state, opt_out_message(bot.catalog.company.get("name", "nossa empresa")), send=True, reason="opt_out")
        return _out({"step": "done", "reply": t.reply, "send": True, "reason": "opt_out",
                     "note": "Envie exatamente esta resposta. Não continue a venda."})
    if pre.must_handoff:
        t = bot._handoff(state, sensitive=pre.sensitive, reason="sensitive" if pre.sensitive else "customer_requested_human")
        return _out({"step": "done", "reply": t.reply, "send": True, "handoff": True, "reason": t.reason,
                     "note": "Envie esta resposta e pare: um humano assume."})

    bot.store.save_state(state)
    _out({
        "step": "analyze",
        "instructions": "Analise a ÚLTIMA mensagem e envie o JSON de análise para `brief` (esquema: `python -m vendedor.tools schema`).",
        "message": text,
        "asks_if_bot": pre.asks_if_bot,
        "history": history,
        "memory": composer._memory_block(state),
        "catalog_product_ids": {pid: p["name"] for pid, p in bot.catalog.products.items()},
    })


def cmd_brief(bot: SalesOrchestrator, cid: str) -> None:
    raw = _stdin()
    try:
        a = TurnAnalysis.model_validate(json.loads(raw))
    except (json.JSONDecodeError, ValidationError) as e:
        return _out({"step": "error", "error": "análise inválida — corrija e reenvie", "detail": str(e)[:2000]})
    state = bot.store.get_state(cid)
    bot._update_state(state, a)
    bot.store.log_event(cid, "analysis", a.model_dump())
    if a.needs_human:
        t = bot._handoff(state, sensitive=False, reason=a.needs_human_reason or "analysis_needs_human", analysis=a)
        return _out({"step": "done", "reply": t.reply, "send": True, "handoff": True, "reason": t.reason})

    sel = selector.select(a, state)
    state.next_best_action = sel.next_best_action
    passages = bot._retrieve(a, sel)
    bot.store.save_state(state)
    bot.store.log_event(cid, "selection", {"selection": sel.model_dump(),
                                          "sources": [{"book": p["book"], "chapter": p.get("chapter"), "page": p.get("page")} for p in passages]})
    briefing = composer.build_briefing(
        selection=sel, analysis=a, state=state, cards=bot.cards, passages=passages,
        asks_if_bot=pre_check(_last_user_text(bot, cid), bot.pol).asks_if_bot,
        max_retakes=int(bot.pol.get("max_retakes_per_objection", 1)))
    _out({"step": "write", "situation": sel.situation, "primary": sel.primary,
          "complementary": sel.complementary, "next_best_action": sel.next_best_action,
          "briefing": briefing,
          "instructions": "Escreva a mensagem ao cliente seguindo o briefing e as regras do `system`; envie-a para `finish`."})


def cmd_finish(bot: SalesOrchestrator, cid: str, attempt: int) -> None:
    reply = _stdin()
    violations = validate_reply(reply, bot.catalog, bot.pol, customer_text=_last_user_text(bot, cid))
    crit = critical(violations)
    state = bot.store.get_state(cid)
    a = _last_analysis(bot, cid)
    if crit and attempt < 2:
        return _out({"step": "rewrite", "ok": False, "violations": [v.model_dump() for v in crit],
                     "instructions": "Reescreva sem esses problemas (só dados do catálogo) e chame finish com --attempt 2."})
    ev = bot.store.events(cid, "selection")
    sel = None
    if ev:
        from .models import Selection
        sel = Selection.model_validate(json.loads(ev[-1]["payload_json"])["selection"])
    approval, reason = bot._needs_approval(sel, violations) if sel else (bot.autonomy <= 1, "no_selection")
    if crit:
        reply, approval, reason = SAFE_FALLBACK, True, "validation_failed"
    if a and a.objection:
        for o in state.objections:
            if o.type == a.objection.type and o.status == "open":
                o.retakes += 1
    bot._remember_question(state, reply)
    t = bot._finish(state, reply, send=not approval, approval=approval, reason=reason,
                    analysis=a, selection=sel, violations=violations)
    _out({"step": "done", "ok": not crit, "reply": t.reply, "send": t.send, "needs_approval": t.needs_approval,
          "reason": reason, "warnings": [v.model_dump() for v in violations if v.severity == "warning"],
          "stage": state.stage})


def cmd_offer(action: str) -> None:
    from .config import active_offer_path
    from .products.offer import Offer, save_offer
    ACTIVE_OFFER = active_offer_path()
    if action == "set":
        raw_text = _stdin()
        try:
            raw = json.loads(raw_text)
            offer = Offer.model_validate(raw)
        except (json.JSONDecodeError, ValidationError) as e:
            return _out({"ok": False, "error": "oferta inválida — corrija e reenvie", "detail": str(e)[:2000]})
        save_offer(offer, ACTIVE_OFFER)
        from .products.catalog import Catalog
        cat = Catalog(json.loads(offer.model_dump_json()))
        return _out({"ok": True, "saved_to": str(ACTIVE_OFFER),
                     "assumed_defaults": offer.assumed_defaults(raw),
                     "summary": cat.render(),
                     "instructions": "Mostre o resumo e os padrões assumidos ao operador e peça confirmação. "
                                     "Depois rode `system` de novo: a oferta nova substitui a anterior."})
    if action == "clear":
        existed = ACTIVE_OFFER.exists()
        if existed:
            ACTIVE_OFFER.unlink()
        return _out({"ok": True, "cleared": existed, "note": "Voltou ao catálogo padrão (VENDEDOR_CATALOG ou demo)."})
    from .config import ROOT, Settings
    path = Settings().catalog_path
    if path == ROOT / "catalog" / "demo_catalog.json":
        print("AVISO: nenhuma oferta cadastrada neste projeto — usando catálogo de DEMONSTRAÇÃO (fictício).", file=sys.stderr)
    from .products.catalog import Catalog
    _out({"source": str(path), "is_operator_offer": path == ACTIVE_OFFER,
          "summary": Catalog.from_file(path).render()})


# ------------------------------------------------------------------ sessão do Top Dog no projeto
def _session_file() -> Path:
    return Path(os.environ["VENDEDOR_HOME"]) / "session.json"


def _read_session() -> dict:
    f = _session_file()
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {"active": False}


def _write_session(data: dict) -> None:
    f = _session_file()
    f.parent.mkdir(parents=True, exist_ok=True)
    (f.parent / ".gitignore").write_text("*\n", encoding="utf-8")
    f.write_text(json.dumps(data, ensure_ascii=False, indent=2, default=str), encoding="utf-8")


def _status_payload(bot: SalesOrchestrator) -> dict:
    from .config import ROOT, active_offer_path
    demo = bot.s.catalog_path == ROOT / "catalog" / "demo_catalog.json"
    n_customers = bot.store.conn.execute("SELECT COUNT(*) FROM customers").fetchone()[0]
    pending = bot.store.pending_approvals()
    return {
        "session": _read_session(),
        "project_home": os.environ["VENDEDOR_HOME"],
        "offer": {"source": "DEMONSTRAÇÃO (fictícia) — cadastre a oferta real com `offer set`" if demo
                  else ("oferta do operador" if bot.s.catalog_path == active_offer_path() else str(bot.s.catalog_path)),
                  "company": bot.catalog.company.get("name"),
                  "products": {pid: p["name"] for pid, p in bot.catalog.products.items()},
                  "operator_rules": bot.catalog.operator_rules},
        "autonomy": bot.autonomy,
        "books_rag": bot.retriever.available,
        "customers_in_memory": n_customers,
        "pending_tasks": [{"id": a["id"], "customer": a["customer_id"], "kind": a["draft"].split("\n")[0][:60]} for a in pending],
    }


def cmd_activate(mode: str, autonomy: int | None) -> None:
    from .models import now
    sess = {"active": True, "mode": mode, "autonomy": autonomy or (3 if mode == "simulacao" else None),
            "activated_at": now().isoformat()}
    _write_session(sess)
    bot = _bot(sess["autonomy"])
    print(json.dumps({"top_dog": "Top Dog #1 ATIVO neste projeto", **_status_payload(bot)},
                     ensure_ascii=False, indent=2, default=str))
    print("\n=================== SYSTEM (identidade, regras, fichas, oferta) ===================\n")
    print(bot.system_prompt)


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="vendedor.tools", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["system", "schema", "start", "brief", "finish", "state", "approvals", "approve",
                                        "reset", "offer", "offer-schema", "init",
                                        "activate", "deactivate", "status"])
    ap.add_argument("action", nargs="?", default="show", help="offer: set | show | clear")
    ap.add_argument("--customer", default="cliente-teste")
    ap.add_argument("--channel", default="chat")
    ap.add_argument("--autonomy", type=int, default=None)
    ap.add_argument("--mode", choices=["simulacao", "atendimento"], default="atendimento", help="activate")
    ap.add_argument("--attempt", type=int, default=1)
    ap.add_argument("--id", type=int, help="id da aprovação (approve)")
    ap.add_argument("--text", help="texto editado (approve)")
    ap.add_argument("--in", dest="in_file", help="arquivo UTF-8 com a mensagem/JSON (em vez do stdin)")
    a = ap.parse_args()
    global INPUT_FILE
    INPUT_FILE = a.in_file
    # Modo skill: cada projeto guarda memória, fila e oferta em <raiz do projeto>/.top-dog/
    os.environ.setdefault("VENDEDOR_HOME", str(Path.cwd() / ".top-dog"))
    c = a.command
    if c == "init":
        home = Path(os.environ["VENDEDOR_HOME"])
        home.mkdir(parents=True, exist_ok=True)
        (home / ".gitignore").write_text("*\n", encoding="utf-8")
        from .config import active_offer_path
        return _out({"ok": True, "home": str(home), "has_offer": active_offer_path().exists(),
                     "note": "Top Dog #1 ativo neste projeto. Cadastre a oferta com `offer set` antes de vender."})
    if c == "activate":
        return cmd_activate(a.mode, a.autonomy)
    if c == "deactivate":
        sess = {**_read_session(), "active": False}
        _write_session(sess)
        return _out({"top_dog": "Top Dog #1 DESATIVADO neste projeto", "session": sess,
                     "note": "Memória, fila e oferta continuam salvas em .top-dog/ para a próxima ativação."})
    if c == "offer":
        return cmd_offer(a.action)
    if c == "offer-schema":
        from .products.offer import Offer
        return _out(Offer.model_json_schema())
    bot = _bot(a.autonomy or _read_session().get("autonomy"))
    if c == "status":
        return _out(_status_payload(bot))
    if c == "system":
        print(bot.system_prompt)
    elif c == "schema":
        _out(strict_json_schema(TurnAnalysis))
    elif c == "start":
        cmd_start(bot, a.customer, a.channel)
    elif c == "brief":
        cmd_brief(bot, a.customer)
    elif c == "finish":
        cmd_finish(bot, a.customer, a.attempt)
    elif c == "state":
        _out(bot.store.get_state(a.customer).model_dump())
    elif c == "approvals":
        _out(bot.store.pending_approvals())
    elif c == "approve":
        _out(bot.approve(a.id, a.text))
    elif c == "reset":
        with bot.store.lock:
            for t in ("customers", "messages", "events", "approvals"):
                bot.store.conn.execute(f"DELETE FROM {t} WHERE customer_id=?", (a.customer,))
            bot.store.conn.commit()
        _out({"reset": a.customer})


if __name__ == "__main__":
    main()
