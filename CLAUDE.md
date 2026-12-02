# CLAUDE.md

Siga `AGENTS.md` (instruções comuns a Codex e Claude Code). Específico do Claude Code:

- Código que chama Claude usa o SDK oficial `anthropic` (ver `src/vendedor/providers/anthropic_provider.py`);
  modelo padrão `claude-opus-5-5`, effort configurável, saída estruturada via `output_config.format`,
  briefing do turno como mensagem `system` no meio da conversa (preserva o cache do prompt estável).
- Use `FakeProvider` nos testes; nenhum teste deve depender de rede.
- Antes de alterar fichas ou matriz, releia o trecho do livro no índice RAG
  (`vendedor.knowledge.retrieval.BookRetriever`) para manter fidelidade à obra.
