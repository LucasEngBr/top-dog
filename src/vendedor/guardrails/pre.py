"""Verificações determinísticas ANTES do LLM (hierarquia de decisão, passo 1)."""
from __future__ import annotations

import re
from dataclasses import dataclass

from ..config import policy


@dataclass
class PreCheck:
    opt_out: bool = False
    wants_human: bool = False
    sensitive: bool = False
    asks_if_bot: bool = False

    @property
    def must_handoff(self) -> bool:
        return self.wants_human or self.sensitive


def _any(patterns: list[str], text: str) -> bool:
    return any(re.search(p, text, re.IGNORECASE) for p in patterns)


def pre_check(text: str, pol: dict | None = None) -> PreCheck:
    p = pol or policy()
    return PreCheck(
        opt_out=_any(p["opt_out_patterns"], text),
        wants_human=_any(p["human_request_patterns"], text),
        sensitive=_any(p["sensitive_patterns"], text),
        asks_if_bot=_any(p["bot_question_patterns"], text),
    )


def opt_out_message(company: str) -> str:
    return (f"Combinado, não vou mais te enviar mensagens. Se um dia precisar de algo da {company}, "
            "é só chamar aqui. Obrigado e desculpe o incômodo!")


def handoff_message(sensitive: bool) -> str:
    if sensitive:
        return ("Entendo, e quero que isso seja tratado com toda a atenção. Já passei o resumo do seu caso para "
                "uma pessoa da nossa equipe, que vai te responder por aqui.")
    return ("Claro! Já passei o resumo da nossa conversa para uma pessoa da equipe, então você não vai precisar "
            "repetir nada. Ela continua com você por aqui.")
