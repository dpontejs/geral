from datetime import timedelta

import pytest
from webkit import Clock, FakeMailer, make_client

from geral.config import Settings, get_settings
from geral.web.store import SubscriberStore


@pytest.fixture(autouse=True)
def isolated_settings(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    """Keep the developer's .env and exported settings out of the tests.

    Settings reads `.env` from the working directory, so every test runs from an
    empty temporary directory with no project variables in the environment.
    """
    monkeypatch.chdir(tmp_path)
    for name in Settings.model_fields:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("CENTRAL_REFRESH", "0")  # no thread calling ge from the web tests
    monkeypatch.setenv("PRANCHETA_LACO", "false")  # the tests step the Prancheta by hand
    monkeypatch.setenv("MANO_LACO", "false")  # and the Mano a Mano
    monkeypatch.setenv("GARRINCHA_LACO", "false")  # and the Garrincha
    monkeypatch.setenv("MANO_TORNEIO_LACO", "false")  # and the Mano's tournament
    monkeypatch.setenv("GARRINCHA_TORNEIO_LACO", "false")  # and the Garrincha's
    monkeypatch.setenv("FIGURINHA_LACO", "false")  # and the Figurinha
    monkeypatch.setenv("LEILAO_LACO", "false")  # and the Leilão
    monkeypatch.setenv("LINHA_LACO", "false")  # and the Linha de Passe
    monkeypatch.setenv("BOTAO_LACO", "false")  # and the Futebol de Botão
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture(autouse=True)
def no_espn_calendar(monkeypatch: pytest.MonkeyPatch) -> None:
    """The CLI plans editions from ESPN's calendar; tests start from an empty one, offline."""
    import geral.__main__ as cli

    monkeypatch.setattr(cli, "_fixtures", lambda team, settings, now: [])


@pytest.fixture(autouse=True)
def flamengo_in_catalog(monkeypatch: pytest.MonkeyPatch) -> None:
    """The CLI tests come from the Urubu News: `--team flamengo` is the test-only team."""
    from fakes import FLAMENGO

    import geral.__main__ as cli
    from geral.teams import get_team

    monkeypatch.setattr(
        cli, "get_team", lambda slug: FLAMENGO if slug == "flamengo" else get_team(slug)
    )


# --- web app ---------------------------------------------------------------------------------


@pytest.fixture
def store(tmp_path) -> SubscriberStore:
    return SubscriberStore(tmp_path / "subscribers.db")


@pytest.fixture
def mailer() -> FakeMailer:
    return FakeMailer()


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def client(store, mailer, clock):
    return make_client(store, mailer, clock)


@pytest.fixture(autouse=True)
def no_central_news(monkeypatch: pytest.MonkeyPatch) -> None:
    """The Central's refresher collects ge news by default: never from the tests (offline)."""
    import geral.central.refresh as refresh

    monkeypatch.setattr(refresh, "collect_news", lambda now, old, client=None: [])


@pytest.fixture(autouse=True)
def sem_apresentacao(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    """The match's presentation (games/sala_de_dois.py, 5 s before the first turn) is skipped:
    the tests play the turns. The ones about it are marked `apresentacao`."""
    if request.node.get_closest_marker("apresentacao") is None:
        monkeypatch.setattr("geral.games.sala_de_dois.APRESENTACAO", timedelta(0))
