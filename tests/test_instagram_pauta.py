"""The weekly plan: what each day posts and where it comes from (no browser here: only HTML)."""

from datetime import date, datetime

from geral.instagram import pauta
from geral.instagram.cards import checar_texto

QUINTA = date(2026, 12, 10)
SEGUNDA, QUARTA, SEXTA = date(2026, 12, 14), date(2026, 12, 16), date(2026, 12, 18)


def test_planos_da_semana() -> None:
    assert pauta.planos(QUINTA) == [
        (date(2026, 12, 11), "historia"),
        (date(2026, 12, 12), "joguinho"),
        (date(2026, 12, 13), "nesta-semana"),
        (SEGUNDA, "joguinho"),
        (date(2026, 12, 15), "giro"),
        (QUARTA, "voce-sabia"),
        (date(2026, 12, 17), "giro"),
    ]
    assert pauta.publish_at(QUARTA) == datetime(2026, 12, 16, 12, 0, tzinfo=pauta.BRASILIA)


def test_sabado_joga_outro_jogo_que_a_segunda() -> None:
    for k in range(4):
        segunda = SEGUNDA + pauta.timedelta(weeks=k)
        assert pauta.jogo_do_dia(segunda) != pauta.jogo_do_dia(segunda + pauta.timedelta(days=5))


def test_joguinho_usa_numero_passado_e_gira_por_semana() -> None:
    dados = pauta.Dados()
    feitos = {pauta.jogo_do_dia(SEGUNDA + pauta.timedelta(weeks=k)) for k in range(4)}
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
    jogo = pauta.jogo_do_dia(dia)
    numero = dados.numero(jogo, dia - pauta.timedelta(days=7))
    nome = dados.resposta(jogo, numero)
    monkeypatch.setattr(pauta, "FORA", (nome,))

    post = pauta.joguinho(dia, dados)

    assert post.numero < numero


def noticia(titulo: str, quando: datetime, serie: str = "a") -> dict:
    return {
        "title": titulo,
        "summary": None,
        "published_at": quando.isoformat(),
        "serie_slug": serie,
    }


TERCA = date(2026, 12, 15)
ONTEM = datetime(2026, 12, 14, 10, 0, tzinfo=pauta.BRASILIA)


def test_giro_da_central_com_tres_clubes() -> None:
    noticias = [
        noticia("Vasco acerta renovação do volante", ONTEM),
        noticia("Flamengo define pré-temporada", ONTEM),
        noticia("Corinthians contrata atacante", ONTEM),  # not a club of the Geral
    ]
    assert pauta.giro(TERCA, noticias) is None  # two clubs only

    noticias += [
        noticia("ABC anuncia lateral para 2027", ONTEM, "d"),
        noticia("Vasco encaminha venda de zagueiro", ONTEM),
        noticia("Vasco busca meia no mercado", ONTEM),
        noticia("Palmeiras vence amistoso", ONTEM - pauta.timedelta(days=5)),  # too old
    ]
    post = pauta.giro(TERCA, noticias)

    assert post is not None and post.slug == "2026-12-15-giro"
    texto = "".join(post.cards)
    assert "Corinthians" not in texto and "Palmeiras vence" not in texto
    assert texto.count("Vasco") >= 2 and "Vasco busca meia" not in texto  # two per club
    assert len(post.cards) == 1 + 3 + 1
    checar_texto(post.legenda, *post.cards)


def historia(n: int, kind: str = "clube") -> dict:
    return {
        "id": n,
        "kind": kind,
        "title": f"A origem do mascote {n}",
        "body": "Em 1934, a torcida ganhou um apelido. " * 12,
        "summary": f"O mascote {n} nasceu num jornal.",
        "fact_date": "1934-08-19",
        "source_title": "Clube Náutico Capibaribe",
        "source_url": "https://pt.wikipedia.org/wiki/x",
    }


def test_voce_sabia_e_historia_nao_repetem_e_giram_o_clube() -> None:
    acervo = {"nautico": [historia(1), historia(2)], "abc": [historia(3)]}
    usadas: set[str] = set()

    curta = pauta.voce_sabia(QUARTA, acervo, usadas)
    usadas.add(curta.ref)
    longa = pauta.historia(SEXTA, acervo, usadas)

    assert curta.ref != longa.ref and {curta.ref, longa.ref} <= {"story:1", "story:2", "story:3"}
    assert "Fonte: Clube Náutico Capibaribe" in "".join(longa.cards)
    times = {pauta.historia(SEXTA + pauta.timedelta(weeks=k), acervo, set()).time for k in range(2)}
    assert times == {"nautico", "abc"}
    checar_texto(curta.legenda, longa.legenda, *curta.cards, *longa.cards)


def test_acervo_esgotado_nao_gera() -> None:
    acervo = {"abc": [historia(3)]}

    assert pauta.voce_sabia(QUARTA, acervo, {"story:3"}) is None
    assert pauta.historia(SEXTA, {}, set()) is None


def test_nesta_semana_com_aniversarios_e_datas() -> None:
    domingo = date(2026, 12, 13)
    fatos = {
        "nautico": [{"date": "1934-12-12", "title": "Timbu", "summary": "o Náutico virou Timbu."}],
        "abc": [
            {"date": "2026-12-10", "title": "x", "summary": "fato deste ano."}
        ],  # no anniversary
        "csa": [],
    }

    post = pauta.nesta_semana(domingo, fatos)

    assert post is not None and post.slug == "2026-12-13-nesta-semana"
    texto = "".join(post.cards)
    assert "Há 92 anos, em 12/12/1934: o Náutico virou Timbu." in texto
    assert "fato deste ano" not in texto
    assert pauta.nesta_semana(domingo, {"abc": fatos["abc"]}) is None
    checar_texto(post.legenda, *post.cards)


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


def test_quarta_e_sexta_sao_de_clubes_diferentes() -> None:
    acervo = {
        t: [historia(n * 10 + k) for k in range(3)] for n, t in enumerate(("abc", "csa", "nautico"))
    }
    for k in range(6):
        quarta = QUARTA + pauta.timedelta(weeks=k)
        usadas: set[str] = set()
        curta = pauta.voce_sabia(quarta, acervo, usadas)
        usadas.add(curta.ref)
        longa = pauta.historia(quarta + pauta.timedelta(days=2), acervo, usadas)
        assert curta.time != longa.time


def test_voce_sabia_tem_o_fato_em_destaque_e_como_foi() -> None:
    post = pauta.voce_sabia(QUARTA, {"nautico": [historia(1)]}, set())

    assert len(post.cards) == 4
    assert "O mascote 1 nasceu num jornal." in post.cards[1] and 'class="fato"' in post.cards[1]
    assert "Em 1934, a torcida ganhou um apelido." in post.cards[2]


def test_travessao_da_fonte_e_do_texto_nao_chega_ao_card() -> None:
    h = historia(1) | {
        "source_title": "Centro Sportivo Alagoano — 2008 – Título estadual",
        "summary": "Em 2008 — enfim — o título.",
    }

    for post in (
        pauta.voce_sabia(QUARTA, {"csa": [h]}, set()),
        pauta.historia(SEXTA, {"csa": [h]}, set()),
    ):
        checar_texto(post.legenda, *post.cards)
        assert "Centro Sportivo Alagoano, 2008, Título estadual" in "".join(post.cards)


def test_vespera_sem_material_vira_voce_sabia_ou_joguinho_na_mesma_vaga() -> None:
    dados = pauta.Dados()
    terca = date(2026, 12, 15)

    com_acervo = pauta.reserva(
        terca, "giro", terca - pauta.timedelta(days=1), {"abc": [historia(5)]}, set(), dados
    )
    sem_acervo = pauta.reserva(terca, "giro", terca - pauta.timedelta(days=1), {}, set(), dados)

    assert (com_acervo.slug, com_acervo.kind, com_acervo.ref) == (
        "2026-12-15-giro",
        "voce-sabia",
        "story:5",
    )
    assert (sem_acervo.slug, sem_acervo.kind) == ("2026-12-15-giro", "joguinho")
    assert sem_acervo.jogo != pauta.jogo_do_dia(date(2026, 12, 14))  # not Monday's game again
    # Further ahead, the pillar still has days to find its material: no stand-in yet.
    assert pauta.reserva(terca, "giro", terca - pauta.timedelta(days=3), {}, set(), dados) is None
