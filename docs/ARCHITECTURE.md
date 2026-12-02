# ARCHITECTURE

Inclui também o conteúdo previsto para KNOWLEDGE_SYSTEM, MEMORY_SYSTEM e PRODUCT_SYSTEM (§17 do Documento Mestre).

## 0. Modos de execução

| Modo | Quem raciocina | Ponto de entrada | Quando usar |
|---|---|---|---|
| **Skill** (principal) | a IA anfitriã (Claude Code / Codex) | `skills-src/top-dog/SKILL.md` (Top Dog #1) + `python -m vendedor.tools start/brief/finish` | atendimento assistido, simulação, operação com o app aberto |
| **Serviço** | modelo via API (`providers/`) | `SalesOrchestrator.handle()` (CLI, `/chat`, webhook WhatsApp) | automação 24h sem pessoa/IA aberta |

Os dois modos compartilham o mesmo código determinístico (guardrails, memória, seletor, RAG, validador, banco).
No modo skill, os passos "analyzer" e "geração" abaixo são feitos pela IA anfitriã; o resto é igual.

## 1. Componentes (estado atual do MVP)

```
CANAL (WhatsApp webhook / CLI / POST /chat)          src/vendedor/channels/
  -> SalesOrchestrator.handle()                      src/vendedor/orchestrator/engine.py
       1. guardrails pré (regex, sem LLM)            guardrails/pre.py      opt-out, humano, jurídico, "é robô?"
       2. analyzer (LLM, saída JSON estrita)         orchestrator/analyzer.py  -> TurnAnalysis
       3. atualização de memória                     engine._update_state  (fato x hipótese, origem, confiança)
       4. selector (código determinístico)           orchestrator/selector.py + config/selection_matrix.yaml
       5. RAG dos livros (BM25 filtrado por skill)   knowledge/retrieval.py
       6. composer + LLM de resposta                 orchestrator/composer.py
       7. validador pós (preço, escassez, prova social, garantia, pressão, identidade)  guardrails/post.py
          -> 1 correção automática -> senão resposta segura + aprovação humana
       8. autonomia: enviar ou fila de aprovação     engine._needs_approval
       9. registro: mensagens, estado, evento com fontes usadas   memory/store.py (SQLite)
  -> MODEL PROVIDER (Anthropic | OpenAI | Fake)      src/vendedor/providers/
```

Duas chamadas de LLM por turno (análise + resposta), uma terceira só se o validador bloquear.

### Por que o LLM diagnostica mas o código escolhe a técnica
A seleção de metodologia é a decisão mais importante do vendedor (critério principal do Documento Mestre §18).
Mantê-la em código + YAML torna a decisão testável (`tests/test_core.py::test_selection_matrix`),
auditável e alterável sem reescrever prompts.

### Prompts e cache
- **System estável** (`composer.build_system`): identidade, regras, estilo, TODAS as fichas (versão compacta) e catálogo.
  É idêntico entre turnos → prompt caching.
- **Briefing volátil** (`composer.build_briefing`): enviado como mensagem `system` no meio da conversa
  (instrução do operador, não fala do cliente): situação, técnica, próxima ação, memória, trechos dos livros.

## 2. Sistema de conhecimento (KNOWLEDGE_SYSTEM)

| Camada | Onde | Conteúdo |
|---|---|---|
| A — fichas | `knowledge/technique_cards/*.yaml` | objetivo, fontes (livro/capítulo), gatilhos, diagnóstico, procedimento, exemplos, "não fazer", restrições, critérios de sucesso |
| B — RAG | `knowledge/books/index.jsonl` (gerado) | 4.102 trechos dos 10 livros com livro, autor, capítulo (heurístico), página (PDF), skills relacionadas |
| C — experiência | tabela `events` | análise, seleção, violações, fontes usadas e resposta de cada turno |

- Ingestão: `python -m vendedor.knowledge.ingest` (pdftotext + Calibre). Registro das obras em `config/books.yaml`.
- Rastreabilidade: cada evento `turn` grava `sources` (livro/capítulo/página) usados no turno.
- O índice contém texto das obras: uso interno, **não versionar nem publicar** (`.gitignore`).
- Evolução: busca híbrida (pgvector + BM25 + reclassificação); limpeza do PDF de *Objeções* (é tradução automática).

## 3. Memória (MEMORY_SYSTEM)

`CustomerState` (`models.py`), persistido como JSON por cliente:
etapa, interesse, necessidades, problema principal, `facts{key: Fact(source, confidence, at)}`, objeções
(categoria, tipo, causa suspeita, status, retomadas), produtos de interesse, indecisão, perfil, consentimento,
opt-out, handoff, próxima melhor ação, perguntas já feitas.

Regras: inferência tem confiança ≤ 0,6 e nunca sobrescreve fato declarado; perguntas feitas pelo agente são
registradas e reenviadas no briefing para não repetir.

## 4. Produtos (PRODUCT_SYSTEM)

### Oferta do operador (prioridade máxima)
O operador dita as condições em linguagem natural; a IA converte para `products/offer.py::Offer` e grava com
`vendedor.tools offer set` em `catalog/active_offer.json`. Ordem de carga: `VENDEDOR_CATALOG` > oferta ativa > demo.
Padrões restritivos (desconto 0%, sem teste grátis, sem garantia, sem promoção, sem prova social).
Aplicado em código pelo validador: valores permitidos (preço, promoção vigente, condições), piso de desconto,
"desconto"/"condição especial" quando a tolerância é 0, teste grátis, promoção (some ao vencer), garantia,
escassez (só com prazo real), prova social. `operator_rules` (texto livre) vai no topo do prompt como obrigatório —
essas regras dependem do modelo, não do validador.

### Catálogo

`catalog/*.json` no formato do Documento Mestre §7 + `max_discount_pct` e `promotion`.
É a única fonte de preços. O validador deriva dele os valores permitidos, o piso de desconto e se existem
escassez/evidência/garantia reais. Produto sem preço → "sob consulta" (o modelo é instruído a não informar valor).

## 5. Tecnologias

Atual: Python 3.12, Pydantic, SQLite, rank-bm25, FastAPI, SDK `anthropic` (padrão `claude-opus-5-5`).
Planejado (§8.2): PostgreSQL + pgvector, Redis/Celery para filas e follow-ups, observabilidade (OpenTelemetry).

## 6. Configuração (variáveis de ambiente)

| Variável | Padrão | Uso |
|---|---|---|
| `VENDEDOR_PROVIDER` | `anthropic` | `anthropic`, `openai`, `fake` |
| `VENDEDOR_MODEL` / `VENDEDOR_ANALYZER_MODEL` | `claude-opus-5-5` | modelos de resposta e análise |
| `VENDEDOR_REPLY_EFFORT` / `VENDEDOR_ANALYZER_EFFORT` | `medium` / `low` | profundidade de raciocínio |
| `VENDEDOR_FALLBACKS` | `1` | fallback server-side em caso de recusa (beta) |
| `VENDEDOR_AUTONOMY` | (policy.yaml: 1) | nível de autonomia |
| `VENDEDOR_CATALOG` | `catalog/demo_catalog.json` | catálogo |
| `VENDEDOR_DB` | `data/vendedor.db` | banco SQLite |
| `VENDEDOR_BOOKS_DIR` | `../livros de venda` | pasta dos livros |
| `ANTHROPIC_API_KEY` | — | credencial |
| `WHATSAPP_*`, `VENDEDOR_ADMIN_TOKEN` | — | ver `channels/api.py` |
