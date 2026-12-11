"""The weekly plan: what each day posts and where it comes from (no browser here: only HTML)."""

from datetime import date, datetime

from test_renderer import full_newsletter

from geral.instagram import pauta
from geral.instagram.cards import checar_texto
from geral.models import Story, Topic
from geral.teams import get_team

QUINTA = date(2026, 12, 10)
SEGUNDA, QUARTA, SEXTA = date(2026, 12, 14), date(2026, 12, 16), date(2026, 12, 18)


def test_planos_da_semana() -> None:
    assert pauta.planos(QUINTA) == [
        (date(2026, 12, 11), "historia"),
        (SEGUNDA, "joguinho"),
        (QUARTA, "giro"),
    ]
    assert pauta.publish_at(QUARTA) == datetime(2026, 12, 16, 12, 0, tzinfo=pauta.BRASILIA)


def test_joguinho_usa_numero_passado_e_gira_por_semana() -> None:
    dados = pauta.Dados()
    feitos = {pauta.jogo_da_semana(SEGUNDA + pauta.timedelta(weeks=k)) for k in range(4)}
    assert feitos == set(pauta.JOGOS)

    for k in range(4):
        dia = SEGUNDA + pauta.timedelta(weeks=k)
        post = pauta.joguinho(dia, dados)
        assert post.slug == f"{dia.isoformat()}-joguinho"
        assert post.numero <= dados.numero(post.jogo, dia - pauta.timedelta(days=7))
        assert 4 <= len(post.cards) <= 6
        checar_texto(post.legenda, *post.cards)
        assert post.legenda.rstrip().split("\n")[-1].startswith("#")
        assert "Link na bio." in post.legenda


def test_joguinho_pula_jogador_fora(monkeypatch) -> None:
    dados = pauta.Dados()
    dia = SEGUNDA
    jogo = pauta.jogo_da_semana(dia)
    numero = dados.numero(jogo, dia - pauta.timedelta(days=7))
    nome = dados.resposta(jogo, numero)
    monkeypatch.setattr(pauta, "FORA", (nome,))

    post = pauta.joguinho(dia, dados)

    assert post.numero < numero


def enviada(team: str, dia: date, titulos=("Reforço anunciado", "Técnico renova"), story=None):
    n = full_newsletter()
    topics = [Topic(title=t, summary="Resumo.", importance=3) for t in titulos]
    n = n.model_copy(update={"team": get_team(team), "topics": topics, "story": story})
    return pauta.Enviada(team=team, dia=dia, newsletter=n, tirados=[])


def test_giro_so_com_tres_times() -> None:
    edicoes = [enviada("vasco", SEGUNDA), enviada("flamengo", SEGUNDA)]
    assert pauta.giro(QUARTA, edicoes) is None

    edicoes.append(enviada("abc", SEGUNDA))
    post = pauta.giro(QUARTA, edicoes)

    assert post is not None and post.slug == "2026-12-16-giro"
    assert len(post.cards) == 3 + 2  # cover, one card per team, the call
    assert "Reforço anunciado" in post.cards[1]
    checar_texto(post.legenda, *post.cards)


def test_giro_ignora_topicos_tirados_e_edicao_velha() -> None:
    sem_topico = enviada("vasco", SEGUNDA)
    sem_topico.tirados.extend([0, 1])
    velha = enviada("palmeiras", SEGUNDA - pauta.timedelta(days=7))
    edicoes = [sem_topico, velha, enviada("flamengo", SEGUNDA), enviada("abc", SEGUNDA)]

    assert pauta.giro(QUARTA, edicoes) is None  # only two teams left

    edicoes.append(enviada("nautico", SEGUNDA, titulos=("Timbu treina", "Lateral chega")))
    post = pauta.giro(QUARTA, edicoes)
    assert "Almirante News" not in "".join(post.cards)
    assert "Porco News" not in "".join(post.cards)


def historia(n: int) -> Story:
    return Story(
        id=n,
        kind="clube",
        title=f"A origem do mascote {n}",
        body="Em 1934, a torcida ganhou um apelido. " * 12,
        summary="O mascote nasceu num jornal.",
        source_title="Clube Náutico Capibaribe",
        source_url="https://pt.wikipedia.org/wiki/Clube_N%C3%A1utico_Capibaribe",
    )


def test_historia_gira_o_time() -> None:
    times = set()
    for semana in range(2):
        sexta = SEXTA + pauta.timedelta(weeks=semana)
        quinta = sexta - pauta.timedelta(days=1)
        edicoes = [
            enviada("nautico", quinta, story=historia(10 + semana)),
            enviada("abc", quinta, story=historia(20 + semana)),
            enviada("csa", quinta, story=None),
        ]
        post = pauta.historia(sexta, edicoes)
        assert post is not None and post.time in {"nautico", "abc"}
        times.add(post.time)

    assert times == {"nautico", "abc"}  # two weeks, two clubs
    assert "A origem do mascote" in post.cards[0]
    assert "Fonte: Clube Náutico Capibaribe" in "".join(post.cards)
    checar_texto(post.legenda, *post.cards)


def test_historia_sem_edicao_recente() -> None:
    antiga = enviada("abc", SEXTA - pauta.timedelta(days=10), story=historia(3))

    assert pauta.historia(SEXTA, [antiga]) is None


def test_partes_iguais() -> None:
    assert [len(x) for x in pauta._partes(list(range(11)))] == [4, 4, 3]
    assert [len(x) for x in pauta._partes(list(range(5)))] == [5]
    assert [len(x) for x in pauta._partes(list(range(15)))] == [5, 5, 5]


def test_nome_do_clube_sem_palavras_genericas() -> None:
    dados = pauta.Dados()
    nomes = {c.nome: q for q, c in dados.carreiras.clubes.items()}

    assert pauta.nome_do_clube(dados, nomes["Futbolniy Klub Dynamo Kyiv"]) == "Dynamo Kyiv"
    assert pauta.nome_do_clube(dados, nomes["FC Zenit São Petersburgo"]) == "Zenit São Petersburgo"
    assert pauta.nome_do_clube(dados, nomes["Vitória Sport Clube"]) == "Vitória Sport Clube"
