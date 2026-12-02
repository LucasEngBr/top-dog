"""Camada A — fichas operacionais de técnicas (knowledge/technique_cards/*.yaml)."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import yaml

from ..config import Settings


@lru_cache
def load_cards(cards_dir: str | None = None) -> dict[str, dict]:
    d = Path(cards_dir) if cards_dir else Settings().cards_dir
    cards = {}
    for f in sorted(d.glob("*.yaml")):
        card = yaml.safe_load(f.read_text(encoding="utf-8"))
        cards[card["name"]] = card
    return cards


def render_card(card: dict, compact: bool = False) -> str:
    """Converte a ficha em texto instrucional para o modelo."""
    src = "; ".join(f"{s['book']} ({s['author']})" for s in card.get("sources", []))
    lines = [f"### {card['title']}  [{card['name']}]", f"Fonte: {src}", f"Objetivo: {card['objective']}"]
    proc = card.get("procedure")
    if isinstance(proc, list):
        lines.append("Procedimento:")
        for p in proc:
            lines.append(f"- {p.get('step')}: {p.get('how')}")
    elif isinstance(proc, dict):
        lines.append("Procedimento por tipo:")
        for k, steps in proc.items():
            lines.append(f"- {k}: " + " → ".join(steps))
    if card.get("cause_specific"):
        lines.append("Por causa da objeção:")
        for k, v in card["cause_specific"].items():
            lines.append(f"- {k}: {v}")
    if card.get("diagnosis") and not compact:
        lines.append("Diagnóstico: " + "; ".join(f"{k} = {v}" for k, v in card["diagnosis"].items()))
    if card.get("examples") and not compact:
        lines.append("Exemplos:")
        for ex in card["examples"]:
            lines.append(f"- Situação: {ex.get('situation')} | Boa: {ex.get('good')}" +
                         (f" | Ruim: {ex['bad']}" if ex.get("bad") else ""))
    if card.get("dont"):
        lines.append("Não fazer: " + "; ".join(card["dont"]))
    if card.get("restrictions"):
        lines.append("Restrições: " + ", ".join(card["restrictions"]))
    return "\n".join(lines)
