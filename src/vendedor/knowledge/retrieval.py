"""Recuperação de trechos dos livros (BM25 textual, filtrado por habilidade).

MVP local sem dependências de infraestrutura. Evolução prevista (ARCHITECTURE.md):
busca híbrida pgvector + BM25 + reclassificação.
"""
from __future__ import annotations

import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

from rank_bm25 import BM25Okapi

STOP = set("""
a o os as um uma uns umas de do da dos das em no na nos nas por para pra com sem que se e ou mas
é ser foi era são isso isto esse essa este esta aquele aquela ele ela eles elas você voce eu nós
me te lhe nos vos seu sua seus suas meu minha não nao sim mais menos muito muita já ja também
the of and to in a is that for it as with was on be by this are or an at from you your
""".split())


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.lower())
    return "".join(c for c in s if not unicodedata.combining(c))


def tokenize(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]+", _norm(text)) if len(t) > 2 and t not in STOP]


TOC_RE = re.compile(r"\b(cap[ií]tulo|chapter|parte)\s+(\d+|[ivxl]+)\b", re.I)


def _looks_like_toc(chunk: dict) -> bool:
    """Sumários/índices poluem a busca: páginas iniciais com capítulos listados ou muitas menções a capítulo."""
    text = chunk["text"]
    hits = len(TOC_RE.findall(text))
    if re.search(r"\b(CONTE[UÚ]DO|SUM[AÁ]RIO|[IÍ]NDICE|CONTENTS)\b", text):
        return True
    page = chunk.get("page")
    return hits >= 3 or (page is not None and page <= 10 and hits >= 1)


class BookRetriever:
    def __init__(self, index_path: Path):
        self.chunks: list[dict] = []
        if index_path.exists():
            with open(index_path, encoding="utf-8") as f:
                self.chunks = [json.loads(line) for line in f if line.strip()]
        self.bm25 = BM25Okapi([tokenize(c["text"]) for c in self.chunks]) if self.chunks else None

    @property
    def available(self) -> bool:
        return self.bm25 is not None

    def search(self, query: str, skills: list[str] | None = None, books: list[str] | None = None,
               k: int = 3, max_chars: int = 700) -> list[dict]:
        if not self.bm25:
            return []
        scores = self.bm25.get_scores(tokenize(query))
        ranked = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)
        out, seen_books = [], {}
        for i in ranked:
            c = self.chunks[i]
            if scores[i] <= 0:
                break
            if _looks_like_toc(c):
                continue
            if skills and not set(c.get("skills", [])) & set(skills) and not (books and c["book"] in books):
                continue
            if books and c["book"] not in books and not (skills and set(c.get("skills", [])) & set(skills)):
                continue
            if seen_books.get(c["book"], 0) >= 2:  # diversidade de fontes
                continue
            seen_books[c["book"]] = seen_books.get(c["book"], 0) + 1
            out.append({**c, "score": float(scores[i]), "text": c["text"][:max_chars]})
            if len(out) >= k:
                break
        return out


@lru_cache
def get_retriever(index_path: str) -> BookRetriever:
    return BookRetriever(Path(index_path))
