# AGENTS.md — instruções compartilhadas (Codex e Claude Code)

Projeto Vendedor: agente comercial de IA. Leia antes de mudar qualquer coisa:
`docs/SALES_BRAIN.md`, `docs/SALES_POLICY.md`, `docs/ARCHITECTURE.md`.
Documento mestre original: `../guia e refencia/Projeto_Vendedor_Documento_Mestre.docx`.

## Atuar como vendedor (Top Dog #1)
Skill **Top Dog #1** (`top-dog`): só quando pedirem explicitamente ("top dog", "modo top dog", "modo vendedor"),
siga `skills-src/top-dog/SKILL.md` (instalada no usuário por `scripts/sync_skills.py`). Você é o cérebro;
`python -m vendedor.tools` faz memória, seleção de técnica, RAG, validação e registro.

## Regras de desenvolvimento
- Nenhum ambiente cria lógica comercial própria: técnicas vivem em `knowledge/technique_cards/`,
  a escolha de técnica em `config/selection_matrix.yaml` + `orchestrator/selector.py`, regras em `config/policy.yaml`.
- Toda técnica nova precisa de ficha com `sources` (livro, autor, capítulo) — rastreabilidade obrigatória.
- Nunca relaxe guardrails (`guardrails/`) para "melhorar conversão". Falhas críticas do §11.4 bloqueiam autonomia.
- O LLM diagnostica; o código decide técnica, limites e envio.
- Rode `python -m pytest -q` antes de concluir qualquer mudança. Mudanças de comportamento comercial:
  rode também `python -m vendedor.evals.run --persona <id>` nos perfis afetados.
- Textos ao cliente em português do Brasil. Código e identificadores em inglês; docs em português.
- Não versionar `knowledge/books/index.jsonl` nem os livros (direitos autorais), nem `.env`/`data/`.

## Comandos
```
pip install -e .[dev]
python -m pytest -q
python -m vendedor.knowledge.ingest            # indexa os livros
python -m vendedor.channels.cli --debug        # conversa no terminal
python -m vendedor.evals.run --persona indeciso
uvicorn vendedor.channels.api:app --reload
```
