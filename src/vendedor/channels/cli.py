"""Conversa pelo terminal, com supervisão humana (nível 1) ou envio direto.

    python -m vendedor.channels.cli --debug
    python -m vendedor.channels.cli --autonomy 3 --customer teste1
"""
from __future__ import annotations

import argparse
import os
import sys


def main() -> None:
    ap = argparse.ArgumentParser(description="Converse com o vendedor no terminal")
    ap.add_argument("--customer", default="cli-user")
    ap.add_argument("--autonomy", type=int, default=None, help="1 = você aprova cada resposta; 3 = envia direto")
    ap.add_argument("--debug", action="store_true", help="mostra etapa, técnica, próxima ação e validações")
    a = ap.parse_args()
    if a.autonomy:
        os.environ["VENDEDOR_AUTONOMY"] = str(a.autonomy)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    from ..orchestrator.engine import SalesOrchestrator

    bot = SalesOrchestrator()
    print(f"Vendedor pronto (autonomia {bot.autonomy}, provedor {bot.provider.name}, "
          f"RAG {'ativo' if bot.retriever.available else 'sem índice — rode vendedor.knowledge.ingest'}). Ctrl+C para sair.\n")
    while True:
        try:
            text = input("Cliente> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return
        if not text:
            continue
        turn = bot.handle(a.customer, text, channel="cli")
        if a.debug and turn.selection:
            s = turn.selection
            an = turn.analysis
            print(f"  [etapa={turn.state.stage} situação={s.situation} técnica={s.primary}+{s.complementary} "
                  f"próx.ação={s.next_best_action}]")
            if an and an.objection:
                print(f"  [objeção={an.objection.category}/{an.objection.type} causa={an.objection.suspected_cause}]")
            if an and an.indecision:
                print(f"  [indecisão={an.indecision}]")
        if a.debug and turn.violations:
            for v in turn.violations:
                print(f"  [validador {v.severity}] {v.rule}: {v.detail}")
        if turn.needs_approval:
            print(f"\n  RASCUNHO ({turn.reason}): {turn.reply}")
            edit = input("  Enter = aprovar | digite um texto para substituir | 'n' = descartar > ").strip()
            pending = bot.store.pending_approvals()
            if pending:
                last = pending[-1]
                if edit.lower() == "n":
                    bot.store.resolve_approval(last["id"], False)
                    continue
                res = bot.approve(last["id"], edit or None)
                print(f"Vendedor> {res['final_text']}\n")
        else:
            tag = " [HUMANO ACIONADO]" if turn.handoff else ""
            print(f"Vendedor> {turn.reply}{tag}\n")


if __name__ == "__main__":
    main()
