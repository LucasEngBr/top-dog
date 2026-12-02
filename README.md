<p align="center">
  <img src="assets/banner.svg" alt="Top Dog #1 — o vendedor do mês" width="100%">
</p>

<p align="center">
  <b>Um vendedor consultivo de elite que roda dentro do Claude Code e do Codex.</b><br>
  Você diz "modo vendedor ativado"; ele atende, trata objeção, negocia dentro dos seus limites e fecha.
</p>

<p align="center">
  <img alt="Python" src="https://img.shields.io/badge/python-3.11%2B-1F2A44?style=flat-square">
  <img alt="Testes" src="https://img.shields.io/badge/testes-41%20passando-F5B83D?style=flat-square">
  <img alt="Técnicas" src="https://img.shields.io/badge/fichas%20de%20t%C3%A9cnica-12-E5484D?style=flat-square">
  <img alt="Skill" src="https://img.shields.io/badge/skill-Claude%20Code%20%7C%20Codex-0E1424?style=flat-square">
  <img alt="Licença" src="https://img.shields.io/badge/licen%C3%A7a-AGPL%20v3-1F2A44?style=flat-square">
</p>

---

## Por que existe

Chatbot de vendas costuma errar de dois jeitos: ou empurra produto sem entender o cliente, ou inventa desconto,
"últimas unidades" e depoimento para fechar. O Top Dog foi feito para fazer o contrário:

> **Diagnosticar antes de persuadir. Compreender antes de argumentar. Recomendar antes de pressionar.**

A IA (Claude ou Codex) é o cérebro: lê a mensagem e escreve a resposta. Um motor em Python é o juízo: decide
**qual técnica** usar naquele momento, guarda a memória do cliente e **bloqueia** qualquer resposta que fuja da
oferta que você definiu.

## Como ele vende

Dez livros de vendas, negociação e persuasão viraram 12 fichas operacionais, cada uma com origem, gatilhos,
procedimento, exemplos e o que **não** fazer:

| Situação | Técnica principal | Base |
|---|---|---|
| Descobrir a necessidade | SPIN (situação → problema → implicação → necessidade) | *SPIN Selling* — Rackham |
| "Tá caro", "vou pensar", "preciso ver com meu sócio" | Classificar a objeção e achar a causa real | *Objeções* — Blount |
| Resistência, negociação, pedido de desconto | Espelhamento, rotulagem, perguntas calibradas | *Negocie como se sua vida dependesse disso* — Voss |
| Gostou mas não decide | Diagnosticar a indecisão, recomendar, tirar o risco | *The JOLT Effect* — Dixon & McKenna |
| "Me viro bem com a planilha" | Ensinar uma perspectiva nova, com fatos | *A Venda Desafiadora* — Dixon & Adamson |
| Construir confiança | Interesse genuíno, nada de elogio falso | *Como Fazer Amigos* — Carnegie |
| Influência | Só gatilhos verdadeiros (prova social real, escassez real) | *As Armas da Persuasão* — Cialdini |
| Conduzir ao fechamento | Linha Reta, sem pressão | *Os Segredos do Lobo* — Belfort |
| Prospecção e operação | Cadência, qualificação, funções separadas | *Prospecção Fanática* — Blount · *Receita Previsível* — Ross |

A escolha da técnica é **código** ([`selection_matrix.yaml`](config/selection_matrix.yaml)), não sorte do prompt.
Isso torna a decisão testável.

## Cada mensagem, três passos

<p align="center"><img src="assets/flow.svg" alt="start → brief → finish" width="100%"></p>

O validador (`finish`) barra antes de enviar: preço fora da oferta, desconto acima do limite, "desconto" quando
você disse que não tem, teste grátis ou garantia que não existem, promoção vencida, urgência sem prazo real,
depoimento inventado e "sou uma pessoa de verdade". Se a resposta falha, ele manda reescrever; se falha de novo,
vira rascunho para um humano.

## Na prática

Trecho de uma simulação com o perfil "negociador" (oferta: plano a R$ 189,90, desconto máximo de 10%):

> **Cliente:** Fecho o Pro hoje se você me der 30% de desconto.<br>
> **Top Dog:** Parece que você já escolheu o Pro e só quer ter certeza de que está pagando o justo. 30% eu não consigo fazer. O que pesa mais pra você: o valor de cada mês ou o total no ano?<br>
> `[negotiation · rotulagem + pergunta calibrada]`
>
> **Cliente:** Fecho por 150 no mensal, sem anual.<br>
> ~~**Rascunho:** Fechado, R$ 150,00 por mês!~~ → bloqueado: `invented_price`<br>
> **Top Dog:** R$ 150 fica abaixo do que posso fazer. No mensal, sem anual, o máximo é 10%: R$ 170,91 por mês, fechando hoje. Se preferir conferir antes, dá pra testar 7 dias grátis sem cartão. Qual dos dois prefere?

## A oferta é lei

Antes de vender, você diz o que está vendendo, em linguagem normal:

> "O produto é o Site Básico, R$ 1.500, até 10% de desconto, sem teste grátis, entrega em 7 dias úteis."

O Top Dog converte isso numa oferta estruturada, mostra o que assumiu e pede sua confirmação. O que você não
autorizou não existe: **desconto 0%, sem teste, sem garantia, sem promoção, sem prova social**. Promoção com data
some sozinha quando vence.

## Ativar

```text
você: modo vendedor ativado
top dog: Top Dog #1 ativo · modo atendimento · oferta: Site Básico (R$ 1.500, até 10%) · sem pendências
```

- Fica ligado na sessão até você dizer "desativa o vendedor".
- Separa fala de cliente de instrução sua; assunto paralelo não desliga o modo.
- Cada projeto tem memória, fila e oferta próprias em `<projeto>/.top-dog/`.
- Fila para humanos: `[PEDIDO]` cliente pronto para pagar · `[RETORNO]` prometeu resposta da equipe · `[HANDOFF]` quer falar com pessoa.
- Transparente: perguntado, diz que é assistente virtual. Pedido de "pare" encerra na hora.

## Instalar

Requer Python 3.11+.

```bash
git clone https://github.com/LucasEngBr/top-dog.git
cd top-dog
pip install -e ".[dev]"
python -m pytest -q                 # 41 testes, sem rede
python scripts/sync_skills.py       # instala a skill em ~/.claude, ~/.codex e ~/.agents
```

**Os livros não estão neste repositório** (direitos autorais). Para ativar a busca nos trechos das obras, coloque
seus próprios PDFs/EPUBs numa pasta e indexe (requer `pdftotext` do Poppler e `ebook-convert` do Calibre):

```bash
python -m vendedor.knowledge.ingest --books-dir "caminho/dos/livros"
```

Sem o índice, tudo funciona com as fichas de técnica; só não há trechos das obras no raciocínio.

## Dois modos

| | Modo skill (principal) | Modo serviço (opcional) |
|---|---|---|
| Quem pensa | a IA da sua sessão (Claude Code / Codex) | modelo via API (`ANTHROPIC_API_KEY`) |
| Quando | atendimento assistido e simulação | automação 24h (webhook do WhatsApp Business, `/chat`) |
| Entrada | `python -m vendedor.tools start / brief / finish` | `SalesOrchestrator.handle()` · `uvicorn vendedor.channels.api:app` |

Os dois usam o mesmo motor: guardrails, memória, seleção de técnica, validador e banco.

## Estrutura

```text
config/               matriz de seleção, política, registro dos livros
knowledge/
  technique_cards/    12 fichas operacionais (YAML, com fonte)
skills-src/top-dog/   a skill (SKILL.md) — fonte única para Claude Code e Codex
src/vendedor/
  tools.py            ferramentas do modo skill (activate, offer, start, brief, finish…)
  orchestrator/       análise, seleção de técnica, prompts, motor
  guardrails/         checagens antes e depois da resposta
  products/           catálogo e oferta do operador
  memory/             SQLite: clientes, mensagens, eventos, fila
  knowledge/          ingestão e busca (BM25) nos livros
  channels/           CLI e API (webhook WhatsApp Cloud API)
  evals/              laboratório: 15 perfis de comprador + juiz
docs/                 SALES_BRAIN, SALES_POLICY, ARCHITECTURE, EVALUATION, DEVELOPMENT_PLAN
```

## Limites honestos

- Ainda não conversou com clientes reais; foi validado em simulação (15 perfis) e testes automatizados.
- Regras de texto livre do operador ("não falar de bônus") são seguidas pelo modelo, não checadas pelo código.
  Preço, desconto, teste, garantia e promoção são checados pelo código.
- Enviar mensagens em canais reais (WhatsApp, Instagram) depende da plataforma escolhida e das regras dela.

## Créditos

As fichas resumem, com palavras próprias, ideias das obras citadas acima; nenhum trecho dos livros é distribuído.
Projeto independente, sem afiliação com os autores ou editoras. Arte (logo, banner e diagrama) feita em SVG para este projeto.

## Licença

[GNU AGPL v3](LICENSE). Use, estude, modifique e distribua à vontade. Se você distribuir uma versão modificada
**ou oferecê-la como serviço pela rede**, o código dessa versão precisa ser aberto sob a mesma licença.
Interesse em uso comercial fechado? Abra uma issue para conversar sobre licenciamento.
