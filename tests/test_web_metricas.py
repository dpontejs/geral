"""The owner's metrics page: visits, matches and subscribers, by day (docs/features/metricas.md)."""

import json
import re
import sqlite3
from contextlib import closing
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from webkit import ANA, SECRET, confirm_last, make_client, sign_up

from geral.web.metricas import MetricasStore, secao, teto
from geral.web.tokens import make_token

CHROME = {"User-Agent": "Mozilla/5.0 Chrome/140", "Sec-Fetch-Dest": "document"}


@pytest.fixture
def owner(store, mailer, clock):
    return make_client(store, mailer, clock, NOTIFY_EMAIL="dono@example.com")


@pytest.fixture
def metricas(store):
    return MetricasStore(store.path, SECRET)


def person(client, ip="10.0.0.1"):
    return TestClient(client.app, base_url="https://geral.test", client=(ip, 5000), headers=CHROME)


def total(serie) -> int:
    return sum(serie)


def run(store, sql, *params):
    with closing(sqlite3.connect(store.path)) as db, db:
        return db.execute(sql, params).fetchall()


@pytest.mark.parametrize(
    ("path", "name"),
    [
        ("/", "inicio"),
        ("/jogos", "jogos"),
        ("/jogos/mano/s/abc123", "jogos/mano"),
        ("/t/vasco/edicao", "t/vasco"),
        ("/central/noticias/9", "central"),
        ("/metricas", None),
        ("/revisao", None),
        ("/api/jogos/salas-abertas", None),
        ("/static/geral/icon-512.png", None),
    ],
)
def test_section_of_a_path(path, name) -> None:
    assert secao(path) == name


def test_axis_top_is_round_and_even() -> None:
    assert [teto(n) for n in (0, 1, 3, 9, 10, 11, 61, 401)] == [2, 2, 4, 10, 10, 20, 80, 600]


def test_visits_count_pages_and_unique_visitors(owner, metricas, clock) -> None:
    ana, bia = person(owner), person(owner, "10.0.0.2")
    ana.get("/")
    ana.get("/jogos")
    bia.get("/")

    painel = metricas.painel(7, clock.now)

    assert painel.visitas[-1] == 3
    assert painel.visitantes[-1] == 2
    assert dict(painel.por_secao) == {"inicio": 2, "jogos": 1}


def test_bots_errors_prefetches_and_assets_are_not_visits(owner, metricas, clock) -> None:
    ana = person(owner)
    ana.get("/", headers={"User-Agent": "Mozilla/5.0 (compatible; Googlebot/2.1)"})
    ana.get("/", headers={"Sec-Purpose": "prefetch"})
    ana.get("/t/nao-existe")
    ana.get("/static/geral/icon-512.png")
    ana.head("/")
    owner.get("/")  # no Sec-Fetch-Dest: a script, not a browser opening a page

    assert total(metricas.painel(7, clock.now).visitas) == 0


def test_no_address_is_stored_and_yesterdays_visitors_are_forgotten(
    owner, store, metricas, clock
) -> None:
    person(owner, "10.9.8.7").get("/")
    clock.now += timedelta(days=1)
    person(owner, "10.9.8.7").get("/")

    seen = run(store, "SELECT dia, chave FROM metricas_vistos")

    assert len(seen) == 1 and "10.9.8.7" not in str(seen)
    assert metricas.painel(7, clock.now).visitantes[-2:] == [1, 1]


def test_days_turn_at_midnight_in_brasilia(owner, metricas, clock) -> None:
    clock.now = datetime(2026, 11, 14, 1, 0, tzinfo=UTC)  # 22:00 of the 13th
    person(owner).get("/")

    painel = metricas.painel(7, clock.now)

    assert painel.dias[-1].isoformat() == "2026-11-13" and painel.visitas[-1] == 1


def test_a_broken_counter_keeps_the_page(owner, store) -> None:
    run(store, "DROP TABLE metricas_dia")

    assert person(owner).get("/").status_code == 200


def test_a_daily_game_counts_once_when_it_ends(owner, metricas, clock) -> None:
    ana = person(owner)
    url = "/api/jogos/quem-e/geral/1"
    ana.post(url, json={"palpites": []})
    assert total(metricas.painel(7, clock.now).partidas) == 0
    for _ in range(2):  # reopening the page sends the same picks again
        assert ana.post(url, json={"palpites": [], "desistiu": True}).json()["over"]
    person(owner, "10.0.0.2").post(url, json={"palpites": [], "desistiu": True})

    assert dict(metricas.painel(7, clock.now).por_jogo) == {"quem-e": 2}


def test_the_other_daily_games_count_too(owner, metricas, clock) -> None:
    ana = person(owner)
    assert ana.post(
        "/api/jogos/onde-jogou/geral/1", json={"palpites": [], "desistiu": True}
    ).json()["over"]
    size = next(
        n
        for n in range(3, 11)
        if ana.post(
            "/api/jogos/craque-do-dia/geral/1", json={"guesses": ["abcdefghij"[:n]]}
        ).status_code
        == 200
    )
    over = ana.post(
        "/api/jogos/craque-do-dia/geral/1", json={"guesses": ["abcdefghij"[:size]] * 6}
    ).json()["over"]
    assert over

    assert dict(metricas.painel(7, clock.now).por_jogo) == {"onde-jogou": 1, "craque-do-dia": 1}


def test_a_duel_by_link_counts_when_the_second_player_joins(owner, metricas, clock) -> None:
    duel = owner.post("/api/jogos/velha/partidas").json()["id"]
    assert total(metricas.painel(7, clock.now).partidas) == 0
    owner.post(f"/api/jogos/velha/partidas/{duel}/entrar")
    owner.post(f"/api/jogos/velha/partidas/{duel}/entrar")  # full: 409

    assert dict(metricas.painel(7, clock.now).por_jogo) == {"velha": 1}


def test_a_rematch_counts_once_when_both_are_in(owner, metricas, clock) -> None:
    url = "/api/jogos/velha/partidas"
    one = owner.post(url).json()
    two = owner.post(f"{url}/{one['id']}/entrar").json()
    duel = f"{url}/{one['id']}"
    owner.post(f"{duel}/propor", json={"token": one["token"], "tipo": "encerrar"})
    ended = owner.post(f"{duel}/responder", json={"token": two["token"], "aceita": True})
    assert ended.json()["over"]

    counts = []
    for player in (one, two, two):
        answer = owner.post(f"{duel}/revanche", json={"token": player["token"]})
        assert answer.status_code == 200
        counts.append(dict(metricas.painel(7, clock.now).por_jogo)["velha"])

    assert counts == [1, 2, 2]


def test_matches_come_from_the_sumulas_without_the_tournaments_own(
    owner, store, metricas, clock
) -> None:
    when = (clock.now - timedelta(days=2)).isoformat()
    for id_, data in (("a", {}), ("b", {}), ("c-t", {"tipo": "torneio"})):
        run(
            store,
            "INSERT INTO mano_sumulas (id, sala, criada_em, encerrada_em, dados)"
            " VALUES (?, 's', ?, ?, ?)",
            id_,
            when,
            when,
            json.dumps(data),
        )

    painel = metricas.painel(7, clock.now)

    assert painel.partidas[-3] == 2 and dict(painel.por_jogo) == {"mano": 2}


def test_subscribers_by_day(owner, store, mailer, metricas, clock) -> None:
    sign_up(owner)
    confirm_last(owner, mailer)
    clock.now += timedelta(days=1)
    sign_up(owner, "bia@example.com")  # never confirmed: not a subscriber
    clock.now += timedelta(days=1)
    store.leave_all(ANA, clock.now)

    painel = metricas.painel(7, clock.now)

    assert painel.ativos[-4:] == [0, 1, 1, 0]
    assert painel.novos[-3:] == [1, 0, 0] and painel.saidas[-3:] == [0, 0, 1]


def test_purging_an_address_keeps_the_history(owner, store, mailer, metricas, clock) -> None:
    sign_up(owner)
    confirm_last(owner, mailer)
    clock.now += timedelta(days=3)
    store.leave_all(ANA, clock.now)
    clock.now += timedelta(days=31)
    before = metricas.painel(90, clock.now)

    assert store.purge(clock.now) == 1

    after = metricas.painel(90, clock.now)
    assert store.get(ANA) is None
    assert total(before.novos) == 1
    assert (after.ativos, after.novos, after.saidas) == (before.ativos, before.novos, before.saidas)


def test_coming_back_counts_as_active(owner, store, mailer, metricas, clock) -> None:
    sign_up(owner)
    confirm_last(owner, mailer)
    store.leave_all(ANA, clock.now)
    clock.now += timedelta(days=1)
    sign_up(owner)
    confirm_last(owner, mailer)

    assert metricas.painel(7, clock.now).ativos[-1] == len(store.active("vasco")) == 1


def test_compares_only_with_a_period_counted_in_full(owner, metricas, clock) -> None:
    person(owner).get("/")
    clock.now += timedelta(days=7)
    person(owner).get("/")
    person(owner).get("/")
    assert metricas.painel(7, clock.now).visitas_antes is None  # six days of it had no counter

    clock.now += timedelta(days=6)
    painel = metricas.painel(7, clock.now)
    assert (total(painel.visitas), painel.visitas_antes) == (2, 1)


def panel_link(mailer) -> str:
    return re.search(r"https://geral\.test(/metricas\?t=[\w.\-]+)", mailer.notifications[-1][2])[1]


def test_the_owner_asks_for_the_link_on_the_page(owner, mailer, metricas, clock) -> None:
    sign_up(owner)
    confirm_last(owner, mailer)
    person(owner).get("/")
    gate = owner.get("/metricas")
    assert gate.status_code == 200 and "Páginas vistas" not in gate.text
    assert "dono@example.com" not in gate.text

    sent = owner.post("/metricas/link")
    assert "dono@example.com" not in sent.text and "/metricas?t=" not in sent.text
    assert mailer.notifications[-1][0] == "dono@example.com"
    page = owner.get(panel_link(mailer))

    assert "Páginas vistas" in page.text and "Inscritos" in page.text
    assert ANA not in page.text
    assert page.headers["cache-control"] == "no-store"
    assert page.headers["referrer-policy"] == "no-referrer"
    assert '<meta name="robots" content="noindex">' in page.text


def test_the_link_is_the_owners_and_expires(owner, mailer, clock) -> None:
    owner.post("/metricas/link")
    good = panel_link(mailer)
    others = [
        make_token(SECRET, "team-requests", "dono@example.com", clock.now),
        make_token(SECRET, "metrics", "outro@example.com", clock.now),
    ]
    for token in others:
        assert "Páginas vistas" not in owner.get(f"/metricas?t={token}").text
    clock.now += timedelta(days=31)
    assert "Páginas vistas" not in owner.get(good).text


def test_strangers_cannot_flood_the_owner(owner, mailer) -> None:
    before = len(mailer.notifications)
    answers = [person(owner, f"10.0.0.{n}").post("/metricas/link").status_code for n in range(5)]

    assert answers == [200, 200, 200, 429, 429]
    assert len(mailer.notifications) == before + 3


def test_without_an_owner_there_is_no_page(client) -> None:
    assert client.get("/metricas").status_code == 404
    assert client.post("/metricas/link").status_code == 404


@pytest.mark.parametrize("dias", ["7", "30", "90"])
def test_periods(owner, mailer, dias) -> None:
    owner.post("/metricas/link")
    link = panel_link(mailer)

    assert f'aria-current="page">{dias} dias' in owner.get(f"{link}&dias={dias}").text
    assert owner.get(f"{link}&dias=5000").status_code == 422


# --- where they came from, and whether they return ---


def origens(metricas, clock) -> dict:
    return {
        o.nome: (o.chegou, o.jogou, o.sala, o.volta1, o.volta7)
        for o in metricas.painel(30, clock.now).por_origem
    }


def terminar(pessoa) -> None:
    """What every game's end screen asks."""
    assert pessoa.get("/api/conta/ganho", params={"ref": "quem-e/abc/1"}).status_code == 200


@pytest.fixture
def aberta(store, mailer, clock):
    return make_client(
        store, mailer, clock, NOTIFY_EMAIL="dono@example.com", CONTAS=True, FIGURINHA=True
    )


def test_the_first_link_is_the_origin_and_each_step_counts_once(aberta, metricas, clock) -> None:
    ana, bia = person(aberta), person(aberta, "10.0.0.2")
    ana.get("/jogos/quem-e?de=grupo-abc")
    ana.get("/jogos?de=instagram")
    bia.get("/")
    for _ in range(2):
        terminar(ana)
        assert ana.post("/api/jogos/velha/partidas").status_code in (200, 201)

    assert origens(metricas, clock) == {"grupo-abc": (1, 1, 1, 0, 0), "direto": (1, 0, 0, 0, 0)}


def test_returns_count_on_the_arrival_day(aberta, metricas, clock) -> None:
    ana, bia, cida = (person(aberta, f"10.0.0.{n}") for n in (1, 2, 3))
    for p in (ana, bia, cida):
        p.get("/?de=x")
    chegada = clock.now
    ana.get("/jogos")  # the same day is no return
    clock.now = chegada + timedelta(days=1)
    ana.get("/")
    ana.get("/")
    clock.now = chegada + timedelta(days=7)
    ana.get("/")
    bia.get("/")
    clock.now = chegada + timedelta(days=8)
    cida.get("/")

    assert origens(metricas, clock) == {"x": (3, 0, 0, 1, 2)}
    assert metricas.painel(7, clock.now).por_origem == []  # they arrived before the period


@pytest.mark.parametrize("de", ["<script>", "a" * 25, "a.b", "", "a b"])
def test_a_strange_origin_is_direct(aberta, metricas, clock, de) -> None:
    person(aberta).get("/", params={"de": de})

    assert list(origens(metricas, clock)) == ["direto"]


def test_a_forged_cookie_is_a_new_arrival(aberta, metricas, clock) -> None:
    ana = person(aberta)
    ana.get("/", headers={"Cookie": "geral_de=grupo.2020-01-01..0123456789abcdef"})
    ana.get("/", headers={"Cookie": "geral_de=lixo"})

    assert origens(metricas, clock) == {"direto": (2, 0, 0, 0, 0)}


def test_many_origins_in_a_day_become_others(aberta, metricas, clock, monkeypatch) -> None:
    monkeypatch.setattr("geral.web.metricas.ORIGENS_POR_DIA", 2)
    for n in range(4):
        person(aberta).get(f"/?de=o{n}")
    person(aberta).get("/?de=o0")

    assert {k: v[0] for k, v in origens(metricas, clock).items()} == {"o0": 2, "outros": 2, "o1": 1}


def test_bots_and_errors_never_arrive_and_the_cookie_names_nobody(aberta, metricas, clock) -> None:
    ana = person(aberta)
    ana.get("/?de=x", headers={"User-Agent": "Googlebot/2.1"})
    ana.get("/t/nao-existe?de=x")
    terminar(ana)  # with no page opened before
    assert origens(metricas, clock) == {} and "geral_de" not in ana.cookies

    cookie = ana.get("/?de=x").headers["set-cookie"]
    assert re.match(r"geral_de=x\.\d{4}-\d\d-\d\d\.\.[0-9a-f]{16}; Path=/; HttpOnly", cookie)
    assert "Secure" in cookie


def test_the_panel_shows_the_origins(aberta, clock) -> None:
    ana = person(aberta)
    ana.get("/?de=grupo-abc")
    terminar(ana)
    token = make_token(SECRET, "metrics", "dono@example.com", clock.now)
    pagina = aberta.get("/metricas", params={"t": token}).text

    assert "grupo-abc</td><td>1</td><td>1 (100%)</td><td>0 (0%)</td>" in pagina
