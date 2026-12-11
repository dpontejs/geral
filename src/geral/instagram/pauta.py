"""The weekly grid of the Instagram (docs/features/instagram.md, "Pilares e grade").

Each pillar reads its source directly, at its own pace (not the e-mail's): the games' past puzzles
(answered by the games' code), the Central's ge news, the stories collection and its dated facts.
Every post still waits for the owner's approval on /revisao. Builders return the cards as HTML;
`render` turns them into JPEG.
"""

import random
import re
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta
from functools import cached_property
from html import escape
from zoneinfo import ZoneInfo

from geral.games import calendario, craque, onde_jogou, quem_e
from geral.games.velha import base as velha_base
from geral.games.velha import diario as velha_diario
from geral.instagram.cards import capa, checar_texto, fim, linhas, miolo, p, placar
from geral.specials.sections import on_this_day_line
from geral.teams import Team, load_teams

BRASILIA = ZoneInfo("America/Sao_Paulo")
HORA = time(12, 0)  # lunch time; the owner moves it on /revisao
# weekday -> pillar
DIAS = {
    0: "joguinho",
    1: "giro",
    2: "voce-sabia",
    3: "giro",
    4: "historia",
    5: "joguinho",
    6: "nesta-semana",
}
JOGOS = ("quem-e", "craque", "velha", "onde-jogou")  # one a week, in turn
# Left out of every post: players convicted or tried for serious crimes (the owner's rule).
FORA = ("Bruno", "Robinho", "Daniel Alves", "Dani Alves")
GIRO_JANELA = timedelta(days=3)  # the Giro tells this week's news, not last week's
MIN_TIMES_GIRO = 3
POR_CLUBE = 2


@dataclass(frozen=True)
class Post:
    slug: str
    kind: str
    titulo: str
    legenda: str
    cards: tuple[str, ...]
    dia: date
    jogo: str = ""
    numero: int = 0
    time: str = ""
    ref: str = ""  # what it is made of, so it never goes to Instagram twice ("story:12")

    def __post_init__(self) -> None:
        checar_texto(self.titulo, self.legenda)


def publish_at(dia: date) -> datetime:
    return datetime.combine(dia, HORA, tzinfo=BRASILIA)


def planos(hoje: date) -> list[tuple[date, str]]:
    """The posts of the next 7 days (tomorrow on): (day, kind)."""
    dias = [hoje + timedelta(days=k) for k in range(1, 8)]
    return [(d, DIAS[d.weekday()]) for d in dias if d.weekday() in DIAS]


def semana(dia: date) -> int:
    """Weeks since a fixed Monday: a turn that does not skip at New Year (ISO week 53)."""
    return (dia - date(2026, 1, 5)).days // 7


def jogo_do_dia(dia: date) -> str:
    """Monday's game turns each week; Saturday's is two turns ahead and any other day's (a stand-in)
    one, so a day never repeats Monday's."""
    return JOGOS[(semana(dia) + {0: 0, 5: 2}.get(dia.weekday(), 1)) % len(JOGOS)]


def reserva(
    dia: date,
    kind: str,
    hoje: date,
    acervo: dict[str, list[dict]],
    usadas: set[str],
    dados: "Dados",
) -> Post | None:
    """The stand-in for a pillar with no material on the eve of its day (the profile posts every
    day): a Você sabia? while the collection has stories, else a game, in the pillar's own slot so
    the pillar never doubles it if its material shows up later. None while there are days left."""
    if dia - hoje > timedelta(days=1):
        return None
    post = voce_sabia(dia, acervo, usadas) or joguinho(dia, dados)
    return replace(post, slug=f"{dia.isoformat()}-{kind}")


def _legenda(*partes: str, hashtags: str) -> str:
    return "\n\n".join([*partes, hashtags])


def _fora(nome: str) -> bool:
    return any(nome == f or nome.startswith(f + " ") for f in FORA)


# --- Monday: a game, with a puzzle already played (never today's) -----------------------------


class Dados:
    """The games' data, loaded once per run, and the puzzle picked the way the site picks it."""

    @cached_property
    def calendario(self) -> dict:
        return calendario.load()

    @cached_property
    def carreiras(self) -> onde_jogou.Data:
        return onde_jogou.load()

    @cached_property
    def nomes(self) -> dict[str, str]:
        return {slug: t.name for slug, t in load_teams().items() if t.listed}

    @cached_property
    def craques(self) -> list[craque.Craque]:
        return craque.pool(craque.load_lists(), "geral")

    @cached_property
    def velha(self) -> velha_base.Base:
        return velha_base.load()

    def numero(self, jogo: str, dia: date) -> int:
        if jogo == "velha":
            return max(1, velha_diario.puzzle_number(dia))
        if jogo == "craque":
            return max(1, craque.puzzle_number(dia))
        return max(1, quem_e.puzzle_number(dia))  # Onde jogou? and Quem é? launched together

    def jogador(self, jogo: str, numero: int) -> onde_jogou.Jogador:
        jogadores = (quem_e if jogo == "quem-e" else onde_jogou).pool(
            self.carreiras, "geral", self.nomes
        )
        frozen = calendario.answers(self.calendario, jogo, "geral")
        return calendario.pick(jogadores, numero, frozen, key=lambda j: j.wikidata)

    def craque(self, numero: int) -> craque.Craque:
        frozen = calendario.answers(self.calendario, "craque-do-dia", "geral")
        return calendario.pick(self.craques, numero, frozen, key=lambda c: c.answer)

    def tabuleiro(self, numero: int):
        frozen = calendario.answers(self.calendario, velha_diario.GAME, "geral")
        return velha_diario.daily_board(self.velha, numero, frozen)

    def resposta(self, jogo: str, numero: int) -> str:
        """The name the post would show (for the FORA rule); the velha has many."""
        if jogo == "craque":
            return self.craque(numero).nome
        if jogo == "velha":
            return ""
        return self.jogador(jogo, numero).nome


def joguinho(dia: date, dados: Dados) -> Post:
    jogo = jogo_do_dia(dia)
    numero = dados.numero(jogo, dia - timedelta(days=7))
    while numero > 1 and _fora(dados.resposta(jogo, numero)):
        numero -= 1
    montar = {"quem-e": _quem_e, "onde-jogou": _onde_jogou, "craque": _craque, "velha": _velha}
    titulo, cards, legenda = montar[jogo](dados, numero)
    return Post(
        f"{dia.isoformat()}-joguinho", "joguinho", titulo, legenda, cards, dia, jogo, numero
    )


# Generic words of Wikidata's club names ("Futbolniy Klub Dynamo Kyiv", "Lekhwiya Sports Club").
# shortcut: a fixed list, not every club's short name; add words when a post shows a long one.
GENERICOS = re.compile(r"^(Futbolniy Klub|Football Club|FC|FK) | (Sports Club|FC)$")


def nome_do_clube(dados: Dados, qid: str) -> str:
    clube = dados.carreiras.clubes.get(qid)
    return GENERICOS.sub("", clube.nome).strip() if clube else qid


def _partes[T](itens: list[T], maximo: int = 5) -> list[list[T]]:
    """Up to 3 cards of rows, as even as possible (11 clubs: 4, 4, 3; never 5, 5, 1)."""
    n = min(3, -(-len(itens) // maximo))
    tamanho = -(-len(itens) // n)
    return [itens[i : i + tamanho] for i in range(0, len(itens), tamanho)]


def _passagens(dados: Dados, jogador: onde_jogou.Jogador) -> list[tuple[str, str, str]]:
    """(year he arrived, club, country when not Brazil), last club first."""
    clubes = dados.carreiras.clubes
    saida = []
    for s in reversed(jogador.clubes):
        clube = clubes.get(s.clube)
        pais = clube.pais if clube and clube.pais not in ("Brasil", "Outros") else ""
        saida.append((str(s.inicio), nome_do_clube(dados, s.clube), pais))
    return saida


def _quem_e(dados: Dados, numero: int):
    j = dados.jogador("quem-e", numero)
    passagens = _passagens(dados, j)[:15]
    partes = _partes(passagens)
    paises = {c.pais for s in j.clubes if (c := dados.carreiras.clubes.get(s.clube))}
    titulos = ["Do fim para o começo", "Ficou mais fácil", "Última chance"]
    meio = [
        miolo(titulos[i], linhas(parte), "O ano é o da chegada ao clube")
        for i, parte in enumerate(partes)
    ]
    cards = (
        capa(
            "Quem é este jogador?",
            placar(
                "? ? ?",
                f"{len(j.clubes)} passagens",
                f"{len(paises)} país" + ("es" * (len(paises) > 1)),
            ),
            "Adivinhe pela carreira",
        ),
        *meio,
        miolo(
            "A resposta", placar(j.nome, nome=len(j.nome) <= 8) + p(j.posicao), f"Quem é? #{numero}"
        ),
        fim(
            "Tem um novo todo dia",
            "No Quem é?, seis chutes para descobrir o jogador pela carreira.",
        ),
    )
    legenda = _legenda(
        f"{len(j.clubes)} passagens pela carreira, do fim para o começo. Quem é?",
        "Comenta em qual card você acertou, sem entregar o nome.",
        "Todo dia tem um jogador novo no Quem é?, um dos joguinhos da Geral. Link na bio.",
        hashtags="#quemeojogador #futebol #quizdefutebol #geral",
    )
    return "Quem é este jogador?", cards, legenda


def _onde_jogou(dados: Dados, numero: int):
    j = dados.jogador("onde-jogou", numero)
    vistos, clubes = set(), []
    for s in j.clubes:  # first stint of each club, in order
        if s.clube not in vistos:
            vistos.add(s.clube)
            clubes.append((str(s.inicio), nome_do_clube(dados, s.clube), ""))
    fim_ano = max((s.fim or s.inicio) for s in j.clubes)
    cards = (
        capa("Por onde ele passou?", placar(j.nome, nome=len(j.nome) <= 8), "Onde jogou?"),
        miolo(
            "A dica",
            placar(f"{len(clubes)} clubes", f"{j.clubes[0].inicio} a {fim_ano}")
            + p("Comenta quantos você acerta antes de passar."),
        ),
        *(
            miolo(
                "Os clubes" if i == 0 else "E mais",
                linhas(clubes[i : i + 7]),
                f"Onde jogou? #{numero}",
            )
            for i in range(0, min(len(clubes), 14), 7)
        ),
        fim(
            "Um craque por dia",
            "No Onde jogou?, diga por quais clubes ele passou antes de errar três vezes.",
        ),
    )
    legenda = _legenda(
        f"{j.nome} passou por {len(clubes)} clubes. Quantos você lembra sem pesquisar?",
        "Comenta seu placar e marca quem sabe tudo de futebol.",
        "Todo dia tem um craque novo no Onde jogou?, um dos joguinhos da Geral. Link na bio.",
        hashtags="#ondejogou #futebol #quizdefutebol #geral",
    )
    return "Por onde ele passou?", cards, legenda


def _craque(dados: Dados, numero: int):
    k = dados.craque(numero)
    rng = random.Random(f"insta:craque:{numero}")
    mesmo = sorted({c.answer for c in dados.craques if len(c.answer) == len(k.answer)} - {k.answer})
    chutes = [c for c in rng.sample(mesmo, len(mesmo)) if not _fora(c.title())][:3]
    rows = craque.judge(k, chutes).rows

    def linha(palavra, marcas):
        letras = "".join(
            f'<i class="{m}">{escape(x)}</i>' for x, m in zip(palavra, marcas, strict=True)
        )
        return f'<div class="r">{letras}</div>'

    grade = "".join(linha(c, m) for c, m in zip(chutes, rows, strict=True))
    grade += "".join(
        linha(" " * len(k.answer), ["vazio"] * len(k.answer)) for _ in range(5 - len(chutes))
    )
    cards = (
        capa(
            "Que craque é este?",
            f'<div class="wordle">{grade}</div>',
            f"Craque do dia: {len(k.answer)} letras",
        ),
        miolo(
            "Duas dicas",
            linhas([("", k.posicao, ""), ("", k.epoca.capitalize(), "")])
            + p("Verde: letra no lugar. Amarelo: está na palavra, em outro lugar."),
        ),
        miolo(
            "A resposta",
            placar(k.nome, nome=len(k.nome) <= 8) + p(k.fato),
            f"Craque do dia #{numero} · edição Geral",
        ),
        fim(
            "Um craque novo por dia",
            "Seis chutes para descobrir o ídolo, letra por letra. Tem edição de cada torcida.",
        ),
    )
    legenda = _legenda(
        f"{len(chutes)} chutes e ainda não saiu. {len(k.answer)} letras. Você mata no próximo?",
        "Comenta seu chute antes de passar para a resposta.",
        "Todo dia tem um craque novo no Craque do dia da Geral, com edição de cada torcida."
        " Link na bio.",
        hashtags="#futebol #quizdefutebol #craquedodia #geral",
    )
    return "Que craque é este?", cards, legenda


def _velha(dados: Dados, numero: int):
    b = dados.tabuleiro(numero)
    usados: set[str] = set()
    respostas = []
    for casa in range(9):
        todas = velha_base.answers(dados.velha, *b.cell(casa))
        escolhido = next(j for j in todas if j.id not in usados and not _fora(j.nome))
        usados.add(escolhido.id)
        respostas.append((escolhido.nome, len(todas)))

    def grade(casa):
        topo = "<div></div>" + "".join(f'<div class="cab">{escape(c.label)}</div>' for c in b.cols)
        return topo + "".join(
            f'<div class="cab">{escape(linha.label)}</div>'
            + "".join(casa(3 * r + c) for c in range(3))
            for r, linha in enumerate(b.rows)
        )

    vazia = grade(lambda i: '<div class="casa">?</div>')
    cheia = grade(
        lambda i: (
            f'<div class="casa">{escape(respostas[i][0])}<small>de {respostas[i][1]}</small></div>'
        )
    )
    linhas_txt = ", ".join(c.label for c in b.rows)
    colunas_txt = ", ".join(c.label for c in b.cols)
    cards = (
        capa(
            "Quantas você completa?",
            f'<div class="grade">{vazia}</div>',
            f"Jogo da velha #{numero}",
        ),
        miolo(
            "Como funciona",
            linhas(
                [
                    ("1", "Cada casa pede um jogador que passou pelos dois", ""),
                    ("2", "Cada jogador vale uma vez só", ""),
                    ("3", "São 12 chutes para 9 casas", ""),
                ]
            ),
        ),
        '<div class="topo"><h2>Uma resposta por casa</h2></div>'
        f'<div class="papel"><div class="grade">{cheia}</div>'
        "<p>Embaixo, quantos jogadores valem em cada casa.</p></div>"
        '<div class="rodape">Jogadores: Wikipédia e Wikidata</div>',
        fim(
            "Um tabuleiro novo por dia",
            "No Jogo da velha da Geral, e dá para duelar com um amigo pelo link.",
        ),
    )
    legenda = _legenda(
        f"{linhas_txt} de um lado. {colunas_txt} do outro."
        " Quantas casas você completa sem pesquisar?",
        "Comenta suas respostas. Vale qualquer jogador que passou pelos dois.",
        "Todo dia tem um tabuleiro novo no Jogo da velha da Geral. Link na bio.",
        hashtags="#futebol #quizdefutebol #jogodavelha #futebolbrasileiro #geral",
    )
    return "Quantas você completa?", cards, legenda


# --- Tuesday and Thursday: the Giro da Geral, from the Central's ge news --------------------


def _clubes() -> list[Team]:
    return sorted((t for t in load_teams().values() if t.listed), key=lambda t: t.name)


def giro(dia: date, noticias: list[dict]) -> Post | None:
    """`noticias`: the Central's items (title, summary, published_at). Two per club of the Geral
    from the 3 days before `dia`, the newest first; at least 3 clubs."""
    inicio, fim_ = publish_at(dia) - GIRO_JANELA, publish_at(dia)
    recentes = sorted(
        (n for n in noticias if inicio <= datetime.fromisoformat(n["published_at"]) < fim_),
        key=lambda n: n["published_at"],
        reverse=True,
    )
    por_clube = {}
    for clube in _clubes():
        achadas = [
            n["title"]
            for n in recentes
            if clube.mentions(f"{n['title']} {n.get('summary') or ''}")
            and not clube.excludes(n["title"])
        ]
        if achadas:
            por_clube[clube] = list(dict.fromkeys(achadas))[:POR_CLUBE]
    if len(por_clube) < MIN_TIMES_GIRO:
        return None
    nomes = [c.name for c in por_clube]
    cards = (
        capa("Giro da Geral", placar(*nomes), "As notícias dos clubes da Geral"),
        *(
            miolo(
                c.name,
                f'<div class="giro">{linhas([("", t, "") for t in titulos])}</div>',
                "Fonte: ge",
            )
            for c, titulos in por_clube.items()
        ),
        fim(
            "Seu time toda semana",
            "A newsletter do seu clube no seu e-mail, de graça. Escolha a sua na Geral.",
        ),
    )
    destaques = "\n".join(f"{c.name}: {titulos[0]}" for c, titulos in por_clube.items())
    legenda = _legenda(
        f"O giro pelos clubes da Geral: {', '.join(nomes)}.",
        destaques,
        "Cada um tem a sua newsletter, com as notícias resumidas, a tabela e o próximo jogo."
        " Link na bio.",
        hashtags="#futebolbrasileiro #mercadodabola #noticiasdefutebol #geral",
    )
    return Post(f"{dia.isoformat()}-giro", "giro", "Giro da Geral", legenda, cards, dia)


# --- Wednesday and Friday: the stories collection (each story once on Instagram) ------------


def sem_travessao(texto: str) -> str:
    """The collection's texts (and Wikipedia titles) may have dashes; the Geral's cards never do."""
    return re.sub(r"\s*[—–]\s*", ", ", texto)


def _escolher(
    dia: date, acervo: dict[str, list[dict]], usadas: set[str], vez: int
) -> tuple[str, dict] | None:
    """The clubs with a story not yet on Instagram take turns (Wednesday `vez` 0, Friday 1), and
    the week's two story posts are of different clubs; the club's oldest story."""
    livres = {t: [h for h in hs if f"story:{h['id']}" not in usadas] for t, hs in acervo.items()}
    com = sorted(t for t, hs in livres.items() if hs)
    if not com:
        return None
    # Both days move one club a week; Friday stays half the list ahead of Wednesday, so each day
    # goes through every club (an even count no longer pins Friday to the same ones).
    time_ = com[(semana(dia) + vez * -(-len(com) // 2)) % len(com)]
    h = min(livres[time_], key=lambda h: h["id"])
    return time_, {k: sem_travessao(v) if isinstance(v, str) else v for k, v in h.items()}


def _pedacos(texto: str, limite: int = 480) -> list[str]:
    """The story in card-sized pieces, cut at sentence ends."""
    pedacos, atual = [], ""
    for frase in texto.replace("\n", " ").split(". "):
        frase = frase.strip()
        if not frase:
            continue
        frase = frase if frase.endswith((".", "!", "?")) else frase + "."
        if atual and len(atual) + len(frase) > limite:
            pedacos.append(atual)
            atual = ""
        atual = f"{atual} {frase}".strip()
    return [*pedacos, atual] if atual else pedacos


def _fonte(h: dict) -> str:
    return f"Fonte: {h['source_title']} (Wikipédia, CC BY-SA)"


def voce_sabia(dia: date, acervo: dict[str, list[dict]], usadas: set[str]) -> Post | None:
    escolha = _escolher(dia, acervo, usadas, 0)
    if escolha is None:
        return None
    team, h = escolha
    clube = load_teams()[team]
    cards = (
        capa("Você sabia?", placar(clube.name), f"Uma curiosidade do {clube.name}"),
        miolo(h["title"], f'<div class="fato">{escape(h["summary"])}</div>', _fonte(h)),
        miolo("Como foi", p(_pedacos(h["body"], limite=380)[0]), _fonte(h)),
        fim(
            "Seu clube tem história",
            f"Toda semana tem uma na {clube.newsletter}, a newsletter do {clube.name} na Geral.",
        ),
    )
    legenda = _legenda(
        f"Você sabia? {h['summary']}",
        f"Conhecia essa do {clube.name}? Comenta aqui e marca um {clube.fans.removesuffix('s')}.",
        "Link na bio.",
        hashtags=f"#{clube.slug} #vocesabia #historiadofutebol #geral",
    )
    return Post(
        f"{dia.isoformat()}-voce-sabia",
        "voce-sabia",
        "Você sabia?",
        legenda,
        cards,
        dia,
        time=team,
        ref=f"story:{h['id']}",
    )


def historia(dia: date, acervo: dict[str, list[dict]], usadas: set[str]) -> Post | None:
    escolha = _escolher(dia, acervo, usadas, 1)
    if escolha is None:
        return None
    team, h = escolha
    clube = load_teams()[team]
    pedacos = _pedacos(h["body"])[:3]
    cards = (
        capa(h["title"], placar(clube.name), f"Uma história do {clube.name}"),
        *(
            miolo(clube.name if i == 0 else "Continua", p(t), _fonte(h))
            for i, t in enumerate(pedacos)
        ),
        fim(
            "Uma história por semana",
            f"Na {clube.newsletter}, a newsletter do {clube.name} na Geral.",
        ),
    )
    legenda = _legenda(
        f"{h['title']}. {h['summary']}",
        f"Toda semana tem uma história do clube na {clube.newsletter}."
        " Conhecia essa? Comenta aqui.",
        "Link na bio.",
        hashtags=f"#{clube.slug} #historiadofutebol #futebol #geral",
    )
    return Post(
        f"{dia.isoformat()}-historia",
        "historia",
        h["title"][:120],
        legenda,
        cards,
        dia,
        time=team,
        ref=f"story:{h['id']}",
    )


# --- Sunday: this week in the clubs' history (dated stories and idols' birthdays) -----------


def nesta_semana(dia: date, fatos: dict[str, list[dict]]) -> Post | None:
    """`fatos`: the site's on-this-day facts per club ({date, summary}) for `dia`'s week."""
    por_clube = {}
    for team, lista in sorted(fatos.items()):
        frases = [f for fato in lista if (f := on_this_day_line(fato, dia))][:4]
        if frases:
            por_clube[load_teams()[team]] = frases
    if not por_clube:
        return None
    fatos_ = [(c.name, f) for c, frases in por_clube.items() for f in frases]
    paginas = [fatos_[k : k + 4] for k in range(0, len(fatos_), 4)][:3]  # 4 facts a card
    cards = (
        capa(
            "Nesta semana na história",
            placar(*(c.name for c in por_clube)),
            "Datas dos clubes da Geral",
        ),
        *(
            miolo(
                "Nesta semana" if k == 0 else "E mais",
                "".join(f"<p><b>{escape(nome)}.</b> {escape(frase)}</p>" for nome, frase in pagina),
                "Fonte: Wikipédia e Wikidata",
            )
            for k, pagina in enumerate(paginas)
        ),
        fim(
            "Toda semana, uma data",
            "As newsletters dos clubes da Geral trazem o Nesta semana. Escolha a sua.",
        ),
    )
    primeira = next(iter(por_clube.items()))
    legenda = _legenda(
        f"Nesta semana na história do {primeira[0].name}: {primeira[1][0]}",
        "Tem data marcante do seu clube nesta semana? Comenta aqui.",
        "Link na bio.",
        hashtags="#historiadofutebol #futebolbrasileiro #geral",
    )
    return Post(
        f"{dia.isoformat()}-nesta-semana",
        "nesta-semana",
        "Nesta semana na história",
        legenda,
        cards,
        dia,
    )
