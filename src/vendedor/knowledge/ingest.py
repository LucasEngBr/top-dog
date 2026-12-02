"""Camada B — ingestão dos livros para o índice RAG.

Converte PDFs (pdftotext) e EPUBs (Calibre ebook-convert) em trechos com metadados:
livro, autor, capítulo (heurístico), página (PDF), habilidades relacionadas.

O índice gerado (knowledge/books/index.jsonl) contém texto das obras: é de uso
interno do agente e NÃO deve ser versionado/publicado (ver .gitignore).

Uso:  python -m vendedor.knowledge.ingest  [--books-dir PASTA]
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from ..config import Settings, books_registry

CHAPTER_RE = re.compile(
    r"^\s*(cap[ií]tulo|chapter|parte|part)\s+([0-9]+|[ivxlc]+|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)\b.*$",
    re.IGNORECASE,
)
NOISE_RE = re.compile(r"https?://\S+|translate\.googleusercontent\S*|\d{2}/\d{2}/\d{4}\s+Sem título|P[aá]gina \d+|\d+/\d+\s*$")

CHUNK_CHARS = 1400
OVERLAP_CHARS = 200


def _run(cmd: list[str]) -> None:
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def extract_text(path: Path, workdir: Path) -> list[tuple[int | None, str]]:
    """Retorna [(página|None, texto)]."""
    # Copia para nome curto (alguns nomes longos/unicode quebram ferramentas no Windows).
    tmp_in = workdir / ("in" + path.suffix.lower())
    shutil.copyfile(path, tmp_in)
    out = workdir / "out.txt"
    if path.suffix.lower() == ".pdf":
        if not shutil.which("pdftotext"):
            raise RuntimeError("pdftotext não encontrado (instale poppler)")
        _run(["pdftotext", "-enc", "UTF-8", "-layout", str(tmp_in), str(out)])
        raw = out.read_text(encoding="utf-8", errors="replace")
        return [(i + 1, p) for i, p in enumerate(raw.split("\f"))]
    if path.suffix.lower() == ".epub":
        conv = shutil.which("ebook-convert")
        if not conv:
            raise RuntimeError("ebook-convert (Calibre) não encontrado")
        _run([conv, str(tmp_in), str(out)])
        return [(None, out.read_text(encoding="utf-8", errors="replace"))]
    if path.suffix.lower() in (".txt", ".md"):
        return [(None, path.read_text(encoding="utf-8", errors="replace"))]
    raise ValueError(f"Formato não suportado: {path}")


def clean(text: str) -> str:
    lines = []
    for ln in text.splitlines():
        ln = NOISE_RE.sub("", ln)
        ln = re.sub(r"\s{2,}", " ", ln).strip()
        lines.append(ln)
    return "\n".join(lines)


def chunk_book(pages: list[tuple[int | None, str]], meta: dict) -> list[dict]:
    chunks: list[dict] = []
    chapter = None
    buf, buf_page = "", None

    def flush():
        nonlocal buf, buf_page
        text = re.sub(r"\n{2,}", "\n", buf).strip()
        if len(text) > 200:
            chunks.append({**meta, "chapter": chapter, "page": buf_page, "text": text})
        buf = buf[-OVERLAP_CHARS:] if len(buf) > OVERLAP_CHARS else ""

    for page, raw in pages:
        for ln in clean(raw).splitlines():
            if not ln:
                buf += "\n"
                continue
            if CHAPTER_RE.match(ln) and len(ln) < 90:
                if len(buf.strip()) > 200:
                    flush()
                chapter = ln.strip()
            if not buf.strip():
                buf_page = page
            buf += ln + " "
            if len(buf) >= CHUNK_CHARS:
                flush()
                buf_page = page
    if buf.strip():
        flush()
    for i, c in enumerate(chunks):
        c["id"] = f"{meta['book_key']}-{i:05d}"
    return chunks


def find_file(books_dir: Path, prefix: str) -> Path | None:
    for f in sorted(books_dir.iterdir()):
        if f.name.lower().startswith(prefix.lower()) and f.suffix.lower() in (".pdf", ".epub", ".txt"):
            return f
    return None


def ingest(books_dir: Path, out_path: Path) -> dict[str, int]:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    stats: dict[str, int] = {}
    with open(out_path, "w", encoding="utf-8") as out, tempfile.TemporaryDirectory() as td:
        for b in books_registry():
            f = find_file(books_dir, b["file_prefix"])
            if not f:
                print(f"[aviso] arquivo não encontrado para: {b['title']}", file=sys.stderr)
                continue
            book_key = re.sub(r"[^a-z0-9]+", "_", b["title"].lower()).strip("_")
            meta = {"book": b["title"], "author": b["author"], "book_key": book_key,
                    "language": b.get("language", "pt"), "skills": b.get("skills", [])}
            chunks = chunk_book(extract_text(f, Path(td)), meta)
            for c in chunks:
                out.write(json.dumps(c, ensure_ascii=False) + "\n")
            stats[b["title"]] = len(chunks)
            print(f"{b['title']}: {len(chunks)} trechos")
    return stats


def main() -> None:
    s = Settings()
    ap = argparse.ArgumentParser(description="Indexa os livros de vendas para o RAG")
    ap.add_argument("--books-dir", default=str(s.books_dir))
    ap.add_argument("--out", default=str(s.books_index))
    a = ap.parse_args()
    stats = ingest(Path(a.books_dir), Path(a.out))
    print(f"Total: {sum(stats.values())} trechos de {len(stats)} livros → {a.out}")


if __name__ == "__main__":
    main()
