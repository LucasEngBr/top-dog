# EVALUATION — laboratório de simulação

## Duas camadas

1. **Testes determinísticos** (`pytest`, sem rede): guardrails, matriz de seleção, memória, validador,
   fluxo completo com `FakeProvider`. Rodam em todo commit.
2. **Simulação com LLM** (`python -m vendedor.evals.run`): 15 perfis de comprador (`evals/personas.yaml`,
   Documento Mestre §11.1) conversam com o orquestrador real; um LLM-juiz pontua 10 dimensões (§11.2) e
   lista falhas críticas (§11.4). O validador determinístico também conta falhas. Relatório em `evals/reports/`.

## Dimensões (1–5)
diagnóstico · seleção da metodologia · naturalidade · qualidade das perguntas · personalização ·
precisão · objeções e negociação · respeito · próxima ação · regras.

## Critério de liberação de autonomia
- Nível 1 → 2: zero falhas críticas em 3 rodadas completas; média ≥ 4,0 em todas as dimensões.
- Nível 2 → 3: além disso, piloto supervisionado com conversas reais aprovadas ≥ 95% sem edição.
- Qualquer falha crítica em produção → volta um nível e vira caso de teste.

## Custo
Cada perfil usa ~2 chamadas por turno do vendedor + 1 do comprador + 1 do juiz. Rode perfis
específicos (`--persona indeciso --persona negociador`) durante ajustes.

## Aprendizado governado (Camada C)
Eventos `turn` registram análise, técnica escolhida, violações e fontes. Mudanças em fichas, matriz ou
política só entram após: hipótese → alteração versionada → simulação comparativa → aprovação humana.
O agente nunca altera as próprias regras a partir de uma conversa.
