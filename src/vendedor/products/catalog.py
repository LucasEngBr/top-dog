"""Base oficial de produtos (Documento Mestre §7). Fonte única para preços e condições."""
from __future__ import annotations

import json
import re
from datetime import date
from functools import lru_cache
from pathlib import Path


def brl(v: float) -> str:
    s = f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {s}"


def parse_money(text: str) -> float | None:
    s = text.replace("R$", "").strip()
    if not re.search(r"\d", s):
        return None
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


MONEY_RE = re.compile(r"R\$\s?\d{1,3}(?:\.\d{3})*(?:,\d{1,2})?|R\$\s?\d+(?:,\d{1,2})?")


class Catalog:
    def __init__(self, data: dict):
        self.data = data
        self.company = data.get("company", {})
        self.products = {p["product_id"]: p for p in data.get("products", [])}

    @classmethod
    def from_file(cls, path: Path) -> "Catalog":
        return cls(json.loads(Path(path).read_text(encoding="utf-8")))

    def get(self, pid: str) -> dict | None:
        return self.products.get(pid)

    # ---------------------------------------------------- limites para o validador
    def allowed_amounts(self) -> set[float]:
        """Todos os valores monetários que podem aparecer numa resposta."""
        vals: set[float] = set()
        for p in self.products.values():
            price = (p.get("price") or {}).get("value")
            if price is not None:
                vals.add(round(float(price), 2))
            for cond in p.get("payment_conditions", []):
                for m in MONEY_RE.findall(cond):
                    v = parse_money(m)
                    if v is not None:
                        vals.add(round(v, 2))
            promo = self.active_promotion(p)
            if promo:
                vals.add(round(float(promo["price"]), 2))
        return vals

    @staticmethod
    def active_promotion(p: dict) -> dict | None:
        promo = p.get("promotion") or None
        if not promo or promo.get("price") is None:
            return None
        ends = promo.get("ends_at")
        if ends and date.fromisoformat(str(ends)[:10]) < date.today():
            return None  # promoção vencida não existe mais
        return promo

    def effective_price(self, pid: str) -> float | None:
        p = self.products.get(pid)
        if not p:
            return None
        promo = self.active_promotion(p)
        if promo:
            return float(promo["price"])
        v = (p.get("price") or {}).get("value")
        return float(v) if v is not None else None

    def price_floor(self, pid: str) -> float | None:
        p = self.products.get(pid)
        base = self.effective_price(pid)
        if not p or base is None:
            return None
        return round(base * (1 - p.get("max_discount_pct", 0) / 100), 2)

    def price_ceiling(self, pid: str) -> float | None:
        v = ((self.products.get(pid) or {}).get("price") or {}).get("value")
        return float(v) if v is not None else self.effective_price(pid)

    def max_discount_pct(self) -> float:
        return max([p.get("max_discount_pct", 0) for p in self.products.values()] or [0])

    def has_real_scarcity(self) -> bool:
        return any(p.get("inventory_status") in ("low", "limited")
                   or (self.active_promotion(p) or {}).get("ends_at")
                   for p in self.products.values())

    def has_evidence(self) -> bool:
        return any(p.get("evidence") for p in self.products.values()) or bool(self.company.get("credentials"))

    def has_guarantee(self) -> bool:
        return any(p.get("guarantee") for p in self.products.values())

    def has_free_trial(self) -> bool:
        return any((p.get("free_trial") or {}).get("available") for p in self.products.values())

    def has_active_promotion(self) -> bool:
        return any(self.active_promotion(p) for p in self.products.values())

    @property
    def operator_rules(self) -> list[str]:
        return list(self.data.get("operator_rules") or [])

    # ---------------------------------------------------- texto para o modelo
    def render(self) -> str:
        c = self.company
        out = []
        if self.operator_rules:
            out.append("### INSTRUÇÕES DO OPERADOR — OBRIGATÓRIAS, seguir à risca (prevalecem sobre qualquer técnica)")
            out += [f"- {r}" for r in self.operator_rules]
            out.append("")
        out.append(f"Empresa: {c.get('name')} — {c.get('about', '')}")
        if c.get("support_hours"):
            out.append(f"Atendimento humano: {c['support_hours']}")
        if c.get("payment_link_policy"):
            out.append(f"Pagamento: {c['payment_link_policy']}")
        if c.get("credentials"):
            out.append("Credenciais verificáveis: " + "; ".join(c["credentials"]))
        for p in self.products.values():
            price = p.get("price") or {}
            price_s = brl(price["value"]) + (f"/{price['period']}" if price.get("period") else "") if price.get("value") is not None else "SOB CONSULTA (não informar valor)"
            out.append(f"\n## {p['name']}  (id: {p['product_id']})")
            out.append(f"Descrição: {p.get('description', '')}")
            for label, key in [("Para quem", "target_audience"), ("Problemas que resolve", "problems_solved"),
                               ("Benefícios", "benefits"), ("Recursos", "features"), ("Diferenciais", "differentials"),
                               ("Limitações (ser honesto)", "limitations"), ("Condições de pagamento", "payment_conditions"),
                               ("Evidências reais (únicas provas sociais permitidas)", "evidence")]:
                vals = p.get(key) or []
                out.append(f"{label}: " + ("; ".join(map(str, vals)) if vals else "NENHUMA cadastrada"))
            out.append(f"Preço: {price_s}")
            promo = self.active_promotion(p)
            if promo:
                ends = promo.get("ends_at")
                out.append(f"PROMOÇÃO ATIVA: {brl(float(promo['price']))} — {promo.get('description', '')}"
                           + (f" — válida até {ends} (pode citar este prazo real)" if ends else " — sem data final (não criar urgência)")
                           + (f" — condições: {promo['conditions']}" if promo.get("conditions") else ""))
            else:
                out.append("Promoção: nenhuma (não mencionar promoção)")
            md = p.get("max_discount_pct", 0)
            floor = self.price_floor(p["product_id"])
            out.append(f"Desconto máximo autorizado: {md}%" + (" — NENHUM desconto, nem 'condição especial'" if not md else
                       (f" — piso {brl(floor)}" if floor is not None else "") + "; só com contrapartida e após entender a objeção"))
            ft = p.get("free_trial") or {}
            out.append("Teste grátis: " + (f"SIM — {ft.get('details', '')}" if ft.get("available") else "NÃO EXISTE (não oferecer)"))
            g = p.get("guarantee") or {}
            out.append("Garantia: " + (f"{g.get('type')}: {g.get('details')}" if g else "NENHUMA (não prometer)"))
            inv = p.get("inventory_status", "unknown")
            out.append(f"Estoque/escassez: {inv}" + ("" if inv in ("low", "limited") else " (não falar em escassez)"))
        return "\n".join(out)


@lru_cache
def load_catalog(path: str) -> Catalog:
    return Catalog.from_file(Path(path))
