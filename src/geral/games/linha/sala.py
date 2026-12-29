"""Rules of a Linha de Passe room: pure, synchronous, with the clock injected.

A `SalaDeDois` without clubs or kits: its `selecao` is the choice of three idols, one of each
style, and three lives take the place of the `Disputa` (which only keeps the W.O.). A turn is
`vez`: who has it answers in 25 s. A name refused because the data has no link may go to the VAR
(`var`): the clock stops and the rival has 8 s to accept it; against the bot there is nobody to
judge, and the person only tells it is wrong (`avisar`). Out of time, `travou` shows three
names that served, and who froze starts the next line. Nobody sees the other's idols before they
come in, nor the other's refused names, nor the folclórico's hint (`foto`, `projecao`).
"""

import random
from collections import Counter
from collections.abc import Callable
from datetime import datetime, timedelta

from geral.games.estilos import POR_ID, da_semana
from geral.games.linha import bot, dados, elos
from geral.games.linha.elos import Linha, RespostaInvalida
from geral.games.mano.tipos import Nivel
from geral.games.sala_de_dois import PRAZO_SELECAO, SalaDeDois
from geral.games.salas import ErroSala, Evento

VIDAS = 3
TRIO = 3
TEMPO = timedelta(seconds=25)
TEMPO_MATADOR, VEZES_MATADOR = timedelta(seconds=8), 2  # the rival's clock, for how many turns
BONUS = timedelta(seconds=15)
MULTA = timedelta(seconds=5)
VAR = timedelta(seconds=8)
QUEDA = timedelta(seconds=8)  # the three names on screen; both ready skip the rest
TROCAS = 12  # the driblador brings one of the best known who were with the current one
VIZINHOS = 60  # the folclórico's wrong names are about as known as the right one
SEM_CLUBE = ("time", "time_nome", "uniforme", "idolos")  # what the other games' seats have


def _ficha(jogador: str) -> dict:
    j = dados.carregar().jogadores[jogador]
    return {"id": jogador, "nome": j.nome, "anos": list(j.anos)}


def _clube(clube: str | None) -> str | None:
    return dados.carregar().clubes[clube] if clube else None


class SalaLinha(SalaDeDois):
    EM_JOGO = ("vez", "var", "travou")

    def __init__(self, id: str, bot: Nivel | None, agora: datetime, rng: random.Random) -> None:
        self._escolhas: list[list[dict]] = [[], []]  # each one's idols: {"id", "estilo"}
        self._semana: list[str] = []
        self._n = 0  # the turn's number: an action for another one is late
        self._nova_partida()
        super().__init__(id, bot, agora, rng, selecao=True)

    def _acoes(self) -> dict[str, Callable[[int, dict, datetime], list[Evento]]]:
        return {
            "estilos": self._estilos,
            "resposta": self._resposta,
            "ajuda": self._ajuda,
            "var": self._pedir_var,
            "var_voto": self._votar,
            "avisar": self._avisar,
        }

    def _nova_partida(self) -> None:
        self._vidas = [VIDAS, VIDAS]
        self._linha: Linha | None = None
        self._linhas: list[list[dict]] = []  # what happened in each line; the last is the current
        self._comecou_por = "inicio"
        self._vez = 0
        self._total = TEMPO
        self._usadas: list[dict] = []  # the helps already called, for everyone to see
        self._gastas: list[set[str]] = [set(), set()]
        self._apertado = [0, 0]  # each one's next turns with only TEMPO_MATADOR
        self._queda: dict | None = None
        self._var: dict | None = None  # the request being judged
        self._restante = timedelta(0)  # the clock stopped by it
        self._limpar_vez()

    def _limpar_vez(self) -> None:
        self._segura = False  # the paredão: running out of time in this turn costs no life
        self._sem_elo: set[str] = set()  # the names refused for a missing link
        self._avisados: set[str] = set()  # the ones told to be wrong, against the bot
        self._recusa: dict | None = None
        self._dica: list[dict] | None = None
        self._pediu_var = False
        self._lance_bot: tuple[datetime, str | None] | None = None

    # --- the idols ---

    def _abrir_selecao(self, agora: datetime) -> list[Evento]:
        self._fase = "selecao"
        self._prazo = agora + PRAZO_SELECAO
        self._semana = da_semana(agora)
        self._escolhas = [[], []]
        for j in self._jogadores:
            j.pronto = j.bot  # the bot plays without idols
        return self._estados(agora)

    def _estilos(self, jogador: int, dados_: dict, agora: datetime) -> list[Evento]:
        """The three idols; whose they are, the hub knows (`AcaoEstilos`)."""
        self._na_selecao()
        j = self._jogadores[jogador]
        if j.pronto:
            raise ErroSala(409, "already ready")
        idolos = dados_["idolos"]
        if len(idolos) != TRIO or len({i["estilo"] for i in idolos}) != TRIO:
            raise ErroSala(422, "three idols, one of each style")
        self._escolhas[jogador] = idolos
        j.pronto = True
        if all(j.pronto for j in self._jogadores):
            return self._comecar_partida(agora)
        return self._estados(agora)

    def _selecao_venceu(self, agora: datetime) -> list[Evento]:
        """Out of time: the week's first three for who did not choose."""
        for j in self._jogadores:
            if not j.pronto:
                self._escolhas[j.id] = [
                    {"id": i, "estilo": POR_ID[i]["estilos"][0]} for i in self._semana[:TRIO]
                ]
        return self._comecar_partida(agora)

    def _foto_selecao(self, jogador: int) -> dict:
        return {
            "semana": self._semana,
            "escolha": self._escolhas[jogador] or None,
            "lados": [{"pronto": j.pronto, "bot": j.bot} for j in self._jogadores],
        }

    # --- lines and turns ---

    def _comecar_jogada(self, agora: datetime) -> list[Evento]:
        return self._nova_linha(self._primeiro, "inicio", agora)

    def _nova_linha(self, quem: int, por: str, agora: datetime) -> list[Evento]:
        self._linha = elos.nova_linha(self._rng)
        self._linhas.append([])
        self._comecou_por = por
        self._queda = None
        self._anotar("comeco", None)
        return self._comecar_vez(quem, agora)

    def _anotar(self, como: str, por: int | None) -> None:
        """One more step of the line, as the page tells it."""
        assert self._linha is not None
        elo = self._linha.elos[-1] if como in ("passe", "var") else None
        self._linhas[-1].append(
            {
                "jogador": _ficha(self._linha.atual),
                "por": por,
                "como": como,
                "clube": _clube(elo and elo.clube),
                "ano": elo and elo.ano,
            }
        )

    def _comecar_vez(self, quem: int, agora: datetime) -> list[Evento]:
        assert self._linha is not None
        servem = elos.respostas(self._linha)
        if not servem:
            return self._nova_linha(quem, "sem_resposta", agora)
        self._fase = "vez"
        self._vez = quem
        self._n += 1
        self._limpar_vez()
        self._total = TEMPO_MATADOR if self._apertado[quem] else TEMPO
        self._apertado[quem] = max(0, self._apertado[quem] - 1)
        self._prazo = agora + self._total
        if self.nivel is not None and quem == 1:
            segundos, resposta = bot.decidir(self.nivel, servem, self._rng)
            self._lance_bot = agora + timedelta(seconds=segundos), resposta
        return self._estados(agora)

    def _passar(self, linha: Linha, como: str, agora: datetime) -> list[Evento]:
        """The answer stands: the line goes on with the rival."""
        self._linha = linha
        self._anotar(como, self._vez)
        return self._comecar_vez(1 - self._vez, agora)

    def _multar(self, agora: datetime) -> float:
        """The seconds a wrong name took off the clock. It never leaves less than MULTA: a right
        answer the data lacks must still have time for the VAR."""
        assert self._prazo is not None
        custo = max(timedelta(0), min(MULTA, self._prazo - agora - MULTA))
        self._prazo -= custo
        return round(custo.total_seconds(), 1)

    def _travou(self, agora: datetime) -> list[Evento]:
        """Out of time: a life less, unless the paredão held it, and three names that served."""
        assert self._linha is not None
        if not self._segura:
            self._vidas[self._vez] -= 1
        serviam = elos.respostas(self._linha)[:3]
        self._queda = {
            "jogador": self._vez,
            "contra": _ficha(self._linha.atual),
            "serviam": [
                {**_ficha(j), "clube": _clube(elos.responder(self._linha, j).elos[-1].clube)}
                for j in serviam
            ],
            "passes": len(self._linha.elos),
            "segurou": self._segura,
        }
        self._limpar_vez()
        if not self._vidas[self._vez]:
            return self._fim(agora)
        self._fase = "travou"
        self._prazo = agora + QUEDA
        for j in self._jogadores:
            j.pronto = j.bot
        return self._estados(agora)

    def _pronto(self, jogador: int, dados_: dict, agora: datetime) -> list[Evento]:
        """Seen the three names: with both, the next line starts at once."""
        if self._fase != "travou":
            raise ErroSala(409, f"not the time for this ({self._fase})")
        self._jogadores[jogador].pronto = True
        if all(j.pronto for j in self._jogadores):
            return self._nova_linha(self._vez, "travou", agora)
        return self._estados(agora)

    def _prazo_venceu(self, agora: datetime) -> list[Evento]:
        if self._fase == "vez":
            return self._travou(agora)
        if self._fase == "var":
            return self._negar("sem_voto", agora)
        return self._nova_linha(self._vez, "travou", agora)

    def avancar(self, agora: datetime) -> list[Evento]:
        eventos = super().avancar(agora)
        if self._fase == "vez" and self._lance_bot is not None:
            quando, resposta = self._lance_bot
            if resposta is not None and agora >= quando:
                assert self._linha is not None
                eventos += self._passar(elos.responder(self._linha, resposta), "passe", agora)
        return eventos

    # --- actions ---

    def _na_vez(self, jogador: int, dados_: dict, agora: datetime, fase: str, papel: str) -> Linha:
        """The line, if this is who acts now, on this very turn and still in time."""
        self._exigir(jogador, fase, papel)
        if dados_["vez"] != self._n:
            raise ErroSala(409, "another turn")
        assert self._prazo is not None and self._linha is not None
        if agora >= self._prazo:  # the loop's next step ends it
            raise ErroSala(409, "time is up")
        return self._linha

    def _resposta(self, jogador: int, dados_: dict, agora: datetime) -> list[Evento]:
        linha = self._na_vez(jogador, dados_, agora, "vez", "responde")
        nome = dados_["jogador"]
        if nome in self._sem_elo:  # sent twice: it costs once
            raise ErroSala(409, "already refused")
        try:
            nova = elos.responder(linha, nome)
        except RespostaInvalida as erro:
            if erro.motivo == "desconhecido":
                raise ErroSala(422, "unknown player") from erro
            sem_elo = erro.motivo == "sem_elo"
            clube = None
            if erro.motivo == "esgotado":
                clube = elos.elos(linha.atual, nome)[0].clube
            if sem_elo:
                self._sem_elo.add(nome)
            custo = self._multar(agora) if sem_elo else 0
            self._recusar_nome(erro.motivo, nome, clube, custo)
            return self._estados(agora)
        return self._passar(nova, "passe", agora)

    def _recusar_nome(self, motivo: str, nome: str, clube: str | None, custo: float) -> None:
        self._recusa = {
            "motivo": motivo,
            "jogador": _ficha(nome),
            "clube": _clube(clube),
            "custo": custo,  # what the clock lost
        }

    def _ajuda(self, jogador: int, dados_: dict, agora: datetime) -> list[Evento]:
        linha = self._na_vez(jogador, dados_, agora, "vez", "responde")
        idolo = next((i for i in self._escolhas[jogador] if i["id"] == dados_["idolo"]), None)
        if idolo is None:
            raise ErroSala(422, "not one of your idols")
        if idolo["id"] in self._gastas[jogador]:
            raise ErroSala(409, "already used")
        estilo = idolo["estilo"]
        troca = self._por_quem_trocar(linha) if estilo == "driblador" else None  # may refuse
        self._gastas[jogador].add(idolo["id"])
        self._usadas.append({"jogador": jogador, **idolo})
        if estilo == "maestro":
            self._anotar("maestro", jogador)
            return self._comecar_vez(1 - jogador, agora)
        if estilo == "cobrador":
            assert self._prazo is not None
            self._prazo += BONUS
            self._total = max(self._total, self._prazo - agora)
        elif estilo == "matador":
            self._apertado[1 - jogador] = VEZES_MATADOR
        elif estilo == "paredao":
            self._segura = True
        elif estilo == "folclorico":
            self._dica = self._soprar(linha)
        elif troca is not None:
            self._linha = troca
            self._anotar("driblador", jogador)
            self._n += 1  # an answer on its way was for the one before
            self._sem_elo.clear()
            self._avisados.clear()
            self._recusa = self._dica = None
        return self._estados(agora)

    def _por_quem_trocar(self, linha: Linha) -> Linha:
        """The line with another player to answer: well known, and with who to answer him."""
        perto = elos.respostas(Linha(jogadores=linha.jogadores))[:TROCAS]
        for jogador in self._rng.sample(perto, len(perto)):
            nova = linha.model_copy(update={"jogadores": [*linha.jogadores, jogador]})
            if elos.respostas(nova):
                return nova
        raise ErroSala(409, "nobody to swap for")

    def _soprar(self, linha: Linha) -> list[dict]:
        """Three names in any order, and only one serves."""
        certo = elos.respostas(linha)[0]
        ordem = dados.carregar().ordem
        onde = ordem.index(certo)
        falsos = [
            j
            for j in ordem[max(0, onde - VIZINHOS) : onde + VIZINHOS]
            if j not in linha.jogadores and not elos.elos(linha.atual, j)
        ]
        nomes = [certo, *self._rng.sample(falsos, 2)]
        self._rng.shuffle(nomes)
        return [_ficha(j) for j in nomes]

    # --- the VAR ---

    def _pedir_var(self, jogador: int, dados_: dict, agora: datetime) -> list[Evento]:
        """The name just refused was with him at this club: the rival judges, the clock waits."""
        linha = self._na_vez(jogador, dados_, agora, "vez", "responde")
        if self.nivel is not None:
            raise ErroSala(409, "nobody to judge")
        nome, clube = dados_["jogador"], dados_["clube"]
        if clube not in dados.carregar().clubes:
            raise ErroSala(422, "unknown club")
        if nome not in self._sem_elo:
            raise ErroSala(409, "only for a name refused in this turn")
        if self._pediu_var:
            raise ErroSala(409, "one request a turn")
        try:
            nova = elos.pelo_var(linha, nome, clube)
        except RespostaInvalida as erro:
            raise ErroSala(409, f"club not allowed now ({erro.motivo})") from erro
        self._pediu_var = True
        self._var = {
            "vez": self._n,
            "por": jogador,
            "jogador": _ficha(nome),
            "contra": _ficha(linha.atual),
            "clube": _clube(clube),
            "clube_id": clube,
        }
        self._pelo_var = nova
        assert self._prazo is not None
        self._restante = self._prazo - agora
        self._fase = "var"
        self._prazo = agora + VAR
        return self._estados(agora)

    def _avisar(self, jogador: int, dados_: dict, agora: datetime) -> list[Evento]:
        """Against the bot: the refusal is wrong. Kept to correct the data, nothing else."""
        linha = self._na_vez(jogador, dados_, agora, "vez", "responde")
        nome = dados_["jogador"]
        if self.nivel is None or nome not in self._sem_elo or nome in self._avisados:
            raise ErroSala(409, "nothing to tell")
        self._avisados.add(nome)
        aviso = self._evento(
            "var",
            {
                "vez": self._n,
                "por": jogador,
                "jogador": _ficha(nome),
                "contra": _ficha(linha.atual),
                "clube": None,
                "clube_id": "",
                "partida": self._partida,
                "resultado": "aviso",
            },
        )
        aviso.para = jogador  # the stands do not see the refused names
        return [aviso, *self._estados(agora)]

    def _votar(self, jogador: int, dados_: dict, agora: datetime) -> list[Evento]:
        self._na_vez(jogador, dados_, agora, "var", "julga")
        if not dados_["aceita"]:
            return self._negar("negado", agora)
        return [self._decidir_var("aceito"), *self._passar(self._pelo_var, "var", agora)]

    def _negar(self, resultado: str, agora: datetime) -> list[Evento]:
        assert self._var is not None
        self._fase = "vez"
        self._prazo = agora + self._restante
        nome, clube = self._var["jogador"]["id"], self._var["clube_id"]
        self._recusar_nome("var_negado", nome, clube, self._multar(agora))
        return [self._decidir_var(resultado), *self._estados(agora)]

    def _decidir_var(self, resultado: str) -> Evento:
        """The request is over; the hub keeps it (`linha_var`)."""
        assert self._var is not None
        pedido, self._var = self._var, None
        return self._evento("var", {**pedido, "partida": self._partida, "resultado": resultado})

    # --- the end ---

    def _fim(self, agora: datetime) -> list[Evento]:
        antes = [self._decidir_var("interrompido")] if self._var else []
        return [*antes, *super()._fim(agora)]

    def _vencedor(self) -> int | None:
        if 0 in self._vidas:
            return 1 - self._vidas.index(0)
        return super()._vencedor()  # a W.O.

    def _placar(self) -> list[int]:
        return list(self._vidas)

    def _sumula_jogo(self) -> dict:
        passos = [p for linha in self._linhas for p in linha]
        return {
            "linhas": self._linhas,
            "passes": sum(p["como"] in ("passe", "var") for p in passos),
            "ajudas": self._usadas,
        }

    def _sumula(self) -> dict:
        sumula = super()._sumula()
        return {**sumula, "jogadores": [_sem_clube(j) for j in sumula["jogadores"]]}

    # --- the photo ---

    def _papel(self, jogador: int) -> str | None:
        if self._fase == "vez":
            return "responde" if jogador == self._vez else "espera"
        if self._fase == "var":
            return "pediu" if jogador == self._vez else "julga"
        return None

    def _foto_jogo(self, jogador: int, papel: str | None) -> dict:
        linha = self._linha
        usos = Counter(e.clube for e in linha.elos) if linha else {}
        na_vez = self._fase in ("vez", "var") and jogador == self._vez
        return {
            "vez": self._n,
            "da_vez": self._vez if self._fase in self.EM_JOGO else None,
            "vidas": list(self._vidas),
            "total": self._total.total_seconds(),
            "restante": self._restante.total_seconds() if self._fase == "var" else None,
            "atual": _ficha(linha.atual) if linha else None,
            "linha": self._linhas[-1] if self._linhas else [],
            "comecou_por": self._comecou_por,
            "clubes": [{"nome": _clube(c), "vezes": n} for c, n in usos.items()],
            "var": self._var,
            "queda": self._queda,
            "prontos": [j.pronto for j in self._jogadores] if self._fase == "travou" else None,
            "usadas": self._usadas,
            "segura": self._segura,  # the paredão called in this turn
            # only this player's
            "ajudas": [
                {**i, "gasta": i["id"] in self._gastas[jogador]} for i in self._escolhas[jogador]
            ]
            if self._fase != "selecao"
            else [],
            "recusa": self._recusa if na_vez else None,
            "pode_var": na_vez
            and self.nivel is None
            and bool(self._sem_elo)
            and not self._pediu_var,
            "pode_avisar": na_vez
            and self.nivel is not None
            and self._recusa is not None
            and self._recusa["jogador"]["id"] in self._sem_elo - self._avisados,
            "dica": self._dica if na_vez else None,
        }

    def foto(self, jogador: int, agora: datetime) -> dict:
        foto = super().foto(jogador, agora)
        if "serie" not in foto:  # a request waiting, or the stands (`projecao` came from here)
            return foto
        del foto["serie"]
        pedido = foto["pedido"]
        return {
            **foto,
            "pedido": pedido and {"apelido": pedido["apelido"]},
            "jogadores": [_sem_clube(j) for j in foto["jogadores"]],
        }

    def projecao(self, agora: datetime) -> dict:
        foto = super().projecao(agora)
        selecao = foto["selecao"]
        return {
            **foto,
            "selecao": selecao and {**selecao, "escolha": None},
            "ajudas": None,
            "recusa": None,
            "pode_var": False,
            "pode_avisar": False,
            "dica": None,
        }


def _sem_clube(jogador: dict) -> dict:
    return {k: v for k, v in jogador.items() if k not in SEM_CLUBE}
