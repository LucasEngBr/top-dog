# DEVELOPMENT_PLAN

Status em 02/12/2026.

| Fase | Entrega | Status |
|---|---|---|
| 1 — Fundação comercial | 12 fichas de técnicas com fontes; SALES_BRAIN; SALES_POLICY; matriz de seleção; AGENTS/CLAUDE.md | **feito** |
| 2 — Produtos | esquema de catálogo, validador de preços/condições, catálogo demo | **feito (demo)** — falta catálogo real |
| 3 — Motor de conversação | orquestrador, memória, RAG dos livros, guardrails, aprovação | **feito (MVP)** |
| 4 — Integrações | webhook WhatsApp Cloud API + fila de aprovação | **esqueleto** — falta conta oficial, CRM |
| 5 — Simulação | 15 perfis + juiz + relatório | **feito** — falta rodar com chave de API e iterar |
| 6 — Autonomia | follow-ups agendados, relatórios, aprendizado governado | pendente |

## Próximos passos (ordem)
1. Configurar `ANTHROPIC_API_KEY` e rodar `python -m vendedor.evals.run` → primeiro relatório de base.
2. Decidir pendências do §19 (segmento, produto real, público, B2B/B2C, CRM, WhatsApp, hospedagem).
3. Substituir o catálogo demo pelo real (com `evidence` reais, se houver).
4. Iterar fichas/prompt guiado pelo relatório até zero falhas críticas.
5. Piloto nível 1 (humano aprova tudo) via CLI ou `/approvals`.
6. Migrar SQLite → PostgreSQL/pgvector; Redis para follow-ups; integração de CRM.
7. Painel simples de aprovação (hoje é API/CLI).

## Dívidas conhecidas
- Capítulos no índice são heurísticos (sumários confundem a detecção); páginas só em PDF.
- PDF de *Objeções* é tradução automática — vale substituir por edição limpa.
- Webhook processa só mensagens de texto; sem deduplicação de reentrega do WhatsApp.
- Follow-up proativo ainda não é agendado (exige fila + checagem de consentimento/opt-out).
