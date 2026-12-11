"""The weekly plan of the Instagram: Monday a game, Wednesday the Giro da Geral, Friday a story.

Each post comes from what the site already has and the owner already saw: the games' own past
puzzles (answered by the games' code), and the editions that went out (their topics and stories
passed the review). Builders return the cards as HTML; `render` turns them into JPEG.
"""

import random
import re
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from functools import cached_property
from html import escape
from zoneinfo import ZoneInfo

from geral.games import calendario, craque, onde_jogou, quem_e
from geral.games.velha import base as velha_base
from geral.games.velha import diario as velha_diario
from geral.instagram.cards import capa, checar_texto, fim, linhas, miolo, p, placar
from geral.models import Newsletter
from geral.teams import load_teams

BRASILIA = ZoneInfo("America/Sao_Paulo")
HORA = time(12, 0)  # lunch time; the owner moves it on /revisao
DIAS = {0: "joguinho", 2: "giro", 4: "historia"}  # weekday -> kind
JOGOS = ("quem-e", "craque", "velha", "onde-jogou")  # one a week, in turn
# Left out of every post: players convicted or tried for serious crimes (the owner's rule).
FORA = ("Bruno", "Robinho", "Daniel Alves", "Dani Alves")
GIRO_JANELA = timedelta(days=3)  # the Giro tells this week's news, not last week's
HISTORIA_JANELA = timedelta(days=7)
MIN_TIMES_GIRO = 3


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

    def __post_init__(self) -> None:
        checar_texto(self.titulo, self.legenda)


@dataclass
class Enviada:
    """A team's edition that went out: its newsletter and the topics the owner took off."""

    team: str
    dia: date
    newsletter: Newsletter
    tirados: list[int] = field(default_factory=list)

    @property
    def topicos(self) -> list[str]:
        return [t.title for i, t in enumerate(self.newsletter.topics) if i not in self.tirados]


def publish_at(dia: date) -> datetime:
    return datetime.combine(dia, HORA, tzinfo=BRASILIA)


def planos(hoje: date) -> list[tuple[date, str]]:
    """The posts of the next 7 days (tomorrow on): (day, kind)."""
    dias = [hoje + timedelta(days=k) for k in range(1, 8)]
    return [(d, DIAS[d.weekday()]) for d in dias if d.weekday() in DIAS]


def semana(dia: date) -> int:
    """Weeks since a fixed Monday: a turn that does not skip at New Year (ISO week 53)."""
    return (dia - date(2026, 1, 5)).days // 7


def jogo_da_semana(dia: date) -> str:
    return JOGOS[semana(dia) % len(JOGOS)]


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
    jogo = jogo_da_semana(dia)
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


# --- Wednesday: the Giro da Geral, from Monday's editions that went out ----------------------


def _recentes(dia: date, edicoes: list[Enviada], janela: timedelta) -> dict[str, Enviada]:
    """The latest edition of each team sent in the window before `dia`."""
    ultimas: dict[str, Enviada] = {}
    for e in sorted(edicoes, key=lambda e: e.dia):
        if dia - janela <= e.dia < dia:
            ultimas[e.team] = e
    return ultimas


def giro(dia: date, edicoes: list[Enviada]) -> Post | None:
    times = [e for e in _recentes(dia, edicoes, GIRO_JANELA).values() if e.topicos]
    if len(times) < MIN_TIMES_GIRO:
        return None
    times.sort(key=lambda e: e.newsletter.team.name)
    nomes = ", ".join(e.newsletter.team.name for e in times)
    cards = (
        capa(
            "Giro da Geral",
            placar(*(e.newsletter.team.name for e in times)),
            "As notícias dos clubes da Geral",
        ),
        *(
            miolo(
                e.newsletter.team.name,
                f'<div class="giro">{linhas([("", t, "") for t in e.topicos[:2]])}</div>',
                f"{e.newsletter.team.newsletter} · edição de {e.dia:%d/%m}",
            )
            for e in times
        ),
        fim(
            "Seu time toda semana",
            "A newsletter do seu clube no seu e-mail, de graça. Escolha a sua na Geral.",
        ),
    )
    destaques = "\n".join(f"{e.newsletter.team.name}: {e.topicos[0]}" for e in times)
    legenda = _legenda(
        f"O giro da semana pelos clubes da Geral: {nomes}.",
        destaques,
        "Cada um tem a sua newsletter, com as notícias resumidas, a tabela e o próximo jogo."
        " Link na bio.",
        hashtags="#futebolbrasileiro #mercadodabola #noticiasdefutebol #geral",
    )
    return Post(f"{dia.isoformat()}-giro", "giro", "Giro da Geral", legenda, cards, dia)


# --- Friday: a story of a club, from an edition that went out (the owner reviewed it) --------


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


def historia(dia: date, edicoes: list[Enviada]) -> Post | None:
    recentes = _recentes(dia, edicoes, HISTORIA_JANELA)
    com = sorted(t for t, e in recentes.items() if e.newsletter.story)
    if not com:
        return None
    e = recentes[com[semana(dia) % len(com)]]  # the clubs with a story, in turn
    s, time_ = e.newsletter.story, e.newsletter.team
    pedacos = _pedacos(s.body)[:3]
    fonte = f"Fonte: {s.source_title} (Wikipédia, CC BY-SA)"
    cards = (
        capa(s.title, placar(time_.name), f"Uma história do {time_.name}"),
        *(miolo(time_.name if i == 0 else "Continua", p(t), fonte) for i, t in enumerate(pedacos)),
        fim(
            "Uma história por semana",
            f"Na {time_.newsletter}, a newsletter do {time_.name} na Geral.",
        ),
    )
    legenda = _legenda(
        f"{s.title}. {s.summary}",
        f"Toda semana tem uma história do clube na {time_.newsletter}."
        " Conhecia essa? Comenta aqui.",
        "Link na bio.",
        hashtags=f"#{time_.slug} #historiadofutebol #futebol #geral",
    )
    return Post(
        f"{dia.isoformat()}-historia", "historia", s.title[:120], legenda, cards, dia, time=e.team
    )
