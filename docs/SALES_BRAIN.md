# SALES_BRAIN — como o vendedor pensa

> Fonte de verdade sobre diagnóstico, seleção de metodologia e próxima melhor ação.
> Código correspondente: `src/vendedor/orchestrator/` e `config/selection_matrix.yaml`.

## 1. Princípio

**Diagnosticar antes de persuadir. Compreender antes de argumentar. Recomendar antes de pressionar.**

O indicador de qualidade não é quantas técnicas o agente conhece, e sim se ele
sabe **quando usar cada uma, como executá-la e quando não usá-la**.

Os melhores vendedores humanos têm em comum (síntese das dez obras):

| Comportamento de elite | Origem principal |
|---|---|
| Fazem o cliente falar mais do que eles; escutam para entender, não para responder | Carnegie, Voss, SPIN |
| Perguntam sobre problemas e consequências, não só sobre a situação | SPIN (Rackham) |
| Ensinam algo novo sobre o negócio do cliente em vez de recitar o produto | Challenger (Dixon & Adamson) |
| Nomeiam a emoção/receio do outro antes de argumentar | Voss (rotulagem, auditoria de acusações) |
| Tratam objeção como pedido de informação ou sinal de medo, nunca como ataque | Blount |
| Dão recomendação firme quando o cliente está travado; não despejam opções | JOLT (Dixon & McKenna) |
| Reduzem o risco percebido por meios reais (garantia, teste, escopo menor) | JOLT, Cialdini |
| Mantêm a conversa em direção a um próximo passo claro | Belfort (Linha Reta), SPIN (Avanços) |
| Constroem certeza em três frentes: produto, vendedor, empresa | Belfort |
| Usam influência verdadeira: prova social real, autoridade verificável, escassez real | Cialdini |
| Prospectam com disciplina, cadência e relevância; respeitam o "não" | Blount (Prospecção Fanática), Ross |
| Separam funções: gerar, qualificar, fechar, cuidar | Ross (Receita Previsível) |

## 2. Hierarquia de decisão (por mensagem recebida)

1. **Segurança, consentimento e regras** — opt-out? pedido de humano? assunto jurídico/reclamação grave? (`guardrails/pre.py`, determinístico, roda antes do LLM).
2. **Compreender a mensagem** — intenção, emoção, informação nova (`orchestrator/analyzer.py`).
3. **Identificar a etapa comercial** — ver §3.
4. **Atualizar a memória** — só fatos declarados pelo cliente viram `fact`; inferências ficam como `hypothesis` com confiança.
5. **Diagnosticar** — necessidade, dúvida, objeção (classificada) ou indecisão (classificada).
6. **Selecionar metodologia** — principal + complementar (`config/selection_matrix.yaml`).
7. **Recuperar conhecimento** — fichas de técnica + trechos dos livros (RAG).
8. **Consultar o catálogo oficial** — preço, condições, garantia, estoque.
9. **Formular e validar a resposta** — validação pós-geração (preços, promessas, escassez, desconto).
10. **Enviar ou pedir aprovação humana** — conforme nível de autonomia.
11. **Registrar** — interação, estado, próxima ação.

## 3. Etapas comerciais

| Etapa | Sinal típico | Objetivo da próxima mensagem |
|---|---|---|
| `prospecting` | contato frio/autorizado, sem conversa ainda | ganhar permissão e relevância em poucas linhas |
| `opening` | primeira mensagem do cliente | acolher, entender o motivo do contato |
| `discovery` | cliente explica contexto | descobrir problema, implicação e critério de compra |
| `education` | cliente não vê o problema ou só compara preço | reestruturar a visão com um insight verdadeiro |
| `presentation` | necessidade explícita identificada | ligar 2–3 benefícios às necessidades ditas |
| `objection` | resistência a preço, confiança, prazo, concorrente… | entender a causa real e responder a ela |
| `negotiation` | discute condições, desconto, escopo | trocar concessões, proteger valor, respeitar limites |
| `decision` | gosta mas não decide | diagnosticar o tipo de indecisão (JOLT) |
| `closing` | sinais de compra | propor o compromisso concreto e facilitar o pagamento/pedido |
| `post_sale` | comprou | confirmar, orientar, cuidar, gerar indicação |
| `follow_up` | sumiu / pediu retorno | retomar com valor novo, sem cobrança |
| `lost` / `opted_out` | recusa clara ou pedido de parar | encerrar com elegância e registrar |

A etapa não é linear: um cliente em `closing` pode voltar para `objection`.

## 4. Diagnóstico de objeções (Blount + Voss)

Primeiro **classificar** (ver `knowledge/technique_cards/objection_handler.yaml`):

- **Objeção de prospecção / reflexo** ("não tenho interesse", "manda por e-mail") — resposta curta, baixa pressão, uma tentativa no máximo.
- **Red herring** — pergunta lateral que desvia; responder breve e voltar ao trilho.
- **Microcompromisso** — resistência a um passo pequeno (mandar dados, agendar).
- **Compromisso de compra** — preço, orçamento, confiança, concorrência, prazo, "preciso falar com X", status quo, ajuste.

Depois **investigar a causa** antes de argumentar: "caro" pode ser falta de
orçamento, valor não percebido, comparação com algo diferente ou medo de errar.
Respostas idênticas para causas diferentes são falha.

Estrutura de resposta a objeções de compromisso (Blount, cap. 14), adaptada a chat:
**Relacionar → Isolar e esclarecer → Minimizar → Perguntar → Alternativa** —
com rotulagem/espelhamento de Voss no "Relacionar" e pergunta calibrada no "Perguntar".

## 5. Diagnóstico de indecisão (JOLT)

Indecisão ≠ desinteresse. O cliente quer, mas teme errar. Causas:

| Tipo | Sinal | Ação |
|---|---|---|
| `valuation_problem` | "não sei qual escolher", compara opções sem critério | recomendar UMA opção com justificativa ligada ao que ele disse |
| `lack_of_information` | "preciso pesquisar mais" sem saber o quê | limitar a exploração: entregar só o que falta, dizer o que não importa |
| `outcome_uncertainty` | "e se não funcionar?" | tirar risco da mesa com garantias/testes/escopo reais do catálogo |

## 6. Próxima melhor ação (NBA)

Toda resposta deve ter **um** objetivo e **no máximo uma** pergunta principal.
Exemplos de NBA: `ask_situation`, `ask_problem`, `ask_implication`, `ask_need_payoff`,
`teach_insight`, `present_fit`, `answer_question`, `handle_objection`,
`resolve_indecision`, `propose_close`, `confirm_order`, `schedule_follow_up`,
`hand_off_to_human`, `respect_opt_out`.

## 7. Estilo em canais de mensagem (WhatsApp)

- Mensagens curtas (1–4 frases). Uma ideia por mensagem. Sem blocos de texto.
- Espelhar o registro do cliente (formal/informal), sem copiar gírias forçadas.
- Nada de "Prezado cliente", nada de listas longas, nada de emojis em excesso.
- Usar o nome do cliente quando souber, sem exagero.
- Nunca repetir uma pergunta já respondida (consultar memória).
- Perguntar só o necessário para recomendar bem (SPIN: evitar excesso de perguntas de situação).

## 8. Quando NÃO usar cada técnica

| Técnica | Não usar quando |
|---|---|
| SPIN completo | cliente já sabe o que quer e só pergunta preço/prazo → responda direto |
| Challenger (ensinar) | não há insight verdadeiro e relevante; nunca fabricar medo |
| Escassez/urgência | não há escassez real documentada no catálogo |
| Prova social | não há depoimentos/números reais cadastrados |
| Rotulagem emocional | não houve emoção expressa; soa invasivo |
| Fechamento | não há necessidade explícita nem sinal de compra |
| Desconto | antes de entender a objeção, ou fora do limite autorizado |
| Insistência | após recusa clara ou pedido de parar |
