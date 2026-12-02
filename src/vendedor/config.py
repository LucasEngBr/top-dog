"""Configuração central. Tudo vem de variáveis de ambiente com padrões seguros."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]  # .../vendedor


def project_home() -> Path | None:
    """Pasta do projeto onde o Top Dog foi ativado (`.top-dog/`), definida por VENDEDOR_HOME. None = modo serviço."""
    h = os.environ.get("VENDEDOR_HOME")
    return Path(h) if h else None


def active_offer_path() -> Path:
    if os.environ.get("VENDEDOR_ACTIVE_OFFER"):
        return Path(os.environ["VENDEDOR_ACTIVE_OFFER"])
    home = project_home()
    return home / "active_offer.json" if home else ROOT / "catalog" / "active_offer.json"


def default_db_path() -> Path:
    if os.environ.get("VENDEDOR_DB"):
        return Path(os.environ["VENDEDOR_DB"])
    home = project_home()
    return home / "vendedor.db" if home else ROOT / "data" / "vendedor.db"


def default_catalog_path() -> Path:
    """Prioridade: VENDEDOR_CATALOG > oferta ativa do operador > catálogo demo."""
    if os.environ.get("VENDEDOR_CATALOG"):
        return Path(os.environ["VENDEDOR_CATALOG"])
    offer = active_offer_path()
    return offer if offer.exists() else ROOT / "catalog" / "demo_catalog.json"


def _env(name: str, default: str) -> str:
    return os.environ.get(name, default)


@dataclass
class Settings:
    provider: str = field(default_factory=lambda: _env("VENDEDOR_PROVIDER", "anthropic"))  # anthropic | openai | fake
    model: str = field(default_factory=lambda: _env("VENDEDOR_MODEL", "claude-opus-5-5"))
    analyzer_model: str = field(default_factory=lambda: _env("VENDEDOR_ANALYZER_MODEL", "claude-opus-5-5"))
    reply_effort: str = field(default_factory=lambda: _env("VENDEDOR_REPLY_EFFORT", "medium"))
    analyzer_effort: str = field(default_factory=lambda: _env("VENDEDOR_ANALYZER_EFFORT", "low"))
    refusal_fallbacks: bool = field(default_factory=lambda: _env("VENDEDOR_FALLBACKS", "1") == "1")
    db_path: Path = field(default_factory=default_db_path)
    catalog_path: Path = field(default_factory=default_catalog_path)
    books_dir: Path = field(default_factory=lambda: Path(_env("VENDEDOR_BOOKS_DIR", str(ROOT.parent / "livros de venda"))))
    books_index: Path = field(default_factory=lambda: Path(_env("VENDEDOR_BOOKS_INDEX", str(ROOT / "knowledge" / "books" / "index.jsonl"))))
    cards_dir: Path = ROOT / "knowledge" / "technique_cards"
    config_dir: Path = ROOT / "config"
    autonomy_level: int | None = field(
        default_factory=lambda: int(os.environ["VENDEDOR_AUTONOMY"]) if os.environ.get("VENDEDOR_AUTONOMY") else None
    )
    history_turns: int = 20  # mensagens recentes enviadas ao modelo


@lru_cache
def load_yaml(name: str) -> dict:
    with open(ROOT / "config" / name, encoding="utf-8") as f:
        return yaml.safe_load(f)


def policy() -> dict:
    return load_yaml("policy.yaml")


def selection_matrix() -> dict:
    return load_yaml("selection_matrix.yaml")


def books_registry() -> list[dict]:
    return load_yaml("books.yaml")["books"]
