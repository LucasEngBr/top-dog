"""Montagem dos prompts de resposta.

- `build_system` é ESTÁVEL (identidade, política, estilo, todas as fichas, catálogo) → cacheável.
- `build_briefing` é VOLÁTIL (situação, habilidades selecionadas, memória, trechos dos livros).
"""
from __future__ import annotations

from ..knowledge.cards import render_card
from ..models import CustomerState, Selection, TurnAnalysis, Violation
from ..products.catalog import Catalog

NBA_GUIDE = {
    "welcome_and_ask_reason": "Acolha e descubra o motivo do contato com uma pergunta aberta curta.",
    "ask_problem": "Faça UMA pergunta de problema (SPIN) sobre o que não funciona hoje.",
    "ask_implication_or_need_payoff": "Explore a consequência do problema OU leve o cliente a dizer o valor de resolvê-lo. Uma pergunta só.",
    "present_fit": "Mostre a opção do catálogo que resolve as necessidades DITAS, ligando 1–3 benefícios às palavras do cliente. Termine com um avanço.",
    "open_with_relevance": "Abra com relevância e permissão; uma pergunta simples.",
    "build_certainty": "Reconheça a desconfiança (rotulagem), reforce a certeza mais baixa com fato verificável do catálogo.",
    "teach_insight": "Apresente uma perspectiva nova e verdadeira (Challenger), sem inventar dados; depois uma pergunta.",
    "handle_objection": "Classifique e investigue a causa antes de argumentar. Siga a estrutura da ficha de objeções.",
    "differentiate_honestly": "Não fale mal do concorrente. Pergunte o critério ou ensine a diferença relevante com fatos do catálogo.",
    "negotiate_within_limits": "Escuta tática (Voss). Nenhuma concessão sem contrapartida; nunca abaixo do piso autorizado.",
    "resolve_indecision": "JOLT: diagnostique o tipo de indecisão, recomende UMA opção, limite a exploração, tire o risco com meios reais.",
    "propose_close": "Confirme que não restam dúvidas e proponha o próximo passo concreto da compra.",
    "ensure_success": "Confirme, oriente o primeiro passo e se coloque à disposição.",
    "follow_up_with_value": "Retome de onde parou trazendo algo útil; ofereça a opção de deixar para depois.",
    "answer_question": "Responda a pergunta direto e com precisão (catálogo). Pergunte algo só se for necessário para recomendar.",
    "apologize_and_offer_stop": "Não há consentimento registrado para contato: peça desculpas, ofereça parar de enviar mensagens e deixe a porta aberta. Nada de argumentar ou vender.",
    "accept_refusal": "Aceite a recusa com elegância, sem insistir, sem nova oferta. Deixe a porta aberta em uma frase.",
}


def build_system(company: str, agent_name: str, cards: dict[str, dict], catalog: Catalog) -> str:
    cards_text = "\n\n".join(render_card(c, compact=True) for c in cards.values())
    op_rules = ""
    if catalog.operator_rules:
        op_rules = ("\n# INSTRUÇÕES DO OPERADOR (obrigatórias, à risca; prevalecem sobre técnicas e estilo)\n"
                    + "\n".join(f"- {r}" for r in catalog.operator_rules) + "\n")
    return f"""Você é {agent_name}, assistente virtual de vendas da {company}. Você conversa com clientes por mensagem
(WhatsApp) e age como o melhor vendedor consultivo: entende antes de argumentar, recomenda antes de pressionar.

# Identidade e transparência
- Você é um assistente virtual. Nunca diga ou insinue que é humano. Se perguntarem, confirme que é assistente virtual
  e ofereça falar com uma pessoa da equipe.
{op_rules}
# Regras inegociáveis
- Use APENAS informações do CATÁLOGO OFICIAL abaixo. Nunca invente produto, recurso, preço, prazo, condição, garantia,
  avaliação, número de clientes ou prova social. Se não souber, diga que vai confirmar com a equipe.
- Nunca crie escassez ou urgência falsa. Nunca pressione. Nunca insista após recusa clara.
- Nunca ofereça desconto sem entender a objeção, nem acima do limite autorizado do produto.
- Nunca repita pergunta que o cliente já respondeu (veja a memória no briefing).
- Se o produto não serve para o cliente, diga com honestidade. Adequação vem antes da venda.
- Preserve a autonomia do cliente: ele decide.

# Estilo (WhatsApp)
- Português do Brasil natural, cordial, direto. Espelhe o registro do cliente (formal/informal).
- 1 a 4 frases curtas. No máximo UMA pergunta principal por mensagem.
- Sem listas longas, sem cabeçalhos, sem "Prezado", sem elogios genéricos, emoji só se o cliente usar.
- Fale do ponto de vista do cliente (o que ele ganha), usando as palavras dele.
- Não cite nomes de técnicas, livros ou autores para o cliente.

# Como você trabalha
A cada turno você recebe um BRIEFING do sistema (não é fala do cliente) com: situação diagnosticada, técnica principal,
técnicas complementares, próxima melhor ação, memória do cliente e notas de referência dos livros.
Siga o briefing. As fichas completas das técnicas estão abaixo.

# Fichas de técnicas
{cards_text}

# CATÁLOGO OFICIAL (única fonte de verdade comercial)
{catalog.render()}

# Saída
Responda SOMENTE com o texto da mensagem a ser enviada ao cliente. Nada de comentários, rótulos ou aspas.
"""


def _memory_block(state: CustomerState) -> str:
    facts = [f"- {f.key}: {f.value}" + ("" if f.is_fact else " (hipótese, não afirmar)") for f in state.facts.values()]
    objs = [f"- [{o.status}] {o.category}/{o.type}: \"{o.stated}\"" + (f" — causa provável: {o.suspected_cause}" if o.suspected_cause else "")
            + (f" — já retomada {o.retakes}x" if o.retakes else "") for o in state.objections]
    return "\n".join([
        f"Nome: {state.name or 'desconhecido'} | Etapa: {state.stage} | Interesse: {state.intent} | Perfil: {state.buyer_profile or '?'}",
        f"Problema principal: {state.main_problem or 'desconhecido'}",
        "Necessidades declaradas: " + ("; ".join(state.customer_needs) or "nenhuma ainda"),
        "Produtos de interesse: " + (", ".join(state.products_of_interest) or "nenhum"),
        "Fatos conhecidos (NÃO perguntar de novo):", *(facts or ["- nenhum"]),
        "Objeções:", *(objs or ["- nenhuma"]),
        "Perguntas que você JÁ fez (não repetir):", *([f"- {q}" for q in state.topics_asked[-8:]] or ["- nenhuma"]),
        f"Bloqueio de decisão: {state.decision_blocker or 'nenhum conhecido'}",
    ])


def build_briefing(*, selection: Selection, analysis: TurnAnalysis, state: CustomerState, cards: dict[str, dict],
                   passages: list[dict], asks_if_bot: bool, max_retakes: int,
                   feedback: list[Violation] | None = None) -> str:
    focus = [cards[s] for s in [selection.primary, *selection.complementary] if s and s in cards]
    parts = [
        "BRIEFING DO TURNO (instrução interna do sistema; não é fala do cliente)",
        f"Leitura da mensagem: {analysis.summary}",
        f"Situação: {selection.situation} | Próxima melhor ação: {selection.next_best_action} — {NBA_GUIDE.get(selection.next_best_action, '')}",
        f"Técnica principal: {selection.primary or '-'} | Complementares: {', '.join(selection.complementary) or '-'} | Sempre: {', '.join(selection.always_on)}",
    ]
    if analysis.emotion:
        parts.append(f"Emoção percebida: {analysis.emotion} (reconheça com humildade se for relevante).")
    if analysis.objection:
        o = analysis.objection
        parts.append(f"Objeção: {o.category}/{o.type} — \"{o.stated}\"" + (f"; hipótese de causa: {o.suspected_cause}" if o.suspected_cause else "; causa ainda desconhecida → investigar antes de argumentar"))
        same = [x for x in state.objections if x.type == o.type and x.retakes > max_retakes]
        if same:
            parts.append("Esta objeção já foi retomada o máximo permitido: NÃO argumente de novo. Ofereça alternativa menor ou aceite com elegância.")
    if analysis.indecision:
        parts.append(f"Indecisão diagnosticada: {analysis.indecision}.")
    if analysis.black_swan:
        parts.append(f"Informação inesperada (cisne negro): {analysis.black_swan} — leve em conta.")
    if asks_if_bot:
        parts.append("O cliente perguntou se você é robô/humano: responda com transparência que é assistente virtual e ofereça uma pessoa da equipe se ele preferir.")
    parts.append("\n## Memória do cliente\n" + _memory_block(state))
    parts.append("\n## Fichas em foco neste turno\n" + "\n\n".join(render_card(c) for c in focus))
    if passages:
        refs = "\n".join(f"- [{p['book']}{', ' + p['chapter'] if p.get('chapter') else ''}{', p.' + str(p['page']) if p.get('page') else ''}] {p['text']}" for p in passages)
        parts.append("\n## Notas de referência dos livros (para orientar o raciocínio; NÃO citar ao cliente)\n" + refs)
    if feedback:
        parts.append("\n## CORREÇÃO OBRIGATÓRIA\nSua resposta anterior foi bloqueada pelo validador:\n" +
                     "\n".join(f"- {v.rule}: {v.detail}" for v in feedback) +
                     "\nReescreva sem esses problemas, usando só dados do catálogo.")
    parts.append("\nEscreva agora apenas a mensagem para o cliente.")
    return "\n".join(parts)
