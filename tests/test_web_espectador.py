"""Watching a 1x1 match from the stands (docs/features/espectador.md): a private room by its link,
a public one asking a player; the spectator sees the plays, never a secret choice, and talks."""

import json

from sse_kit import assincrono
from test_web_mano import GOL, mesa

from geral.games.mano.sala import CORRIDA, FOLGA, JANELA
from geral.games.salas import ESPECTADORES_MAX


async def _assistir(m, sala: str, apelido: str = "Caio"):
    return await m.post(f"/salas/{sala}/assistir", apelido=apelido)


@assincrono
async def test_privada_assiste_pelo_link(tmp_path):
    async with mesa(tmp_path) as m:
        criada = await m.criar(bot="facil", publica=False)
        resposta = await _assistir(m, criada["id"])
        assert resposta.status_code == 200, resposta.text
        assert resposta.json()["pendente"] is False
        foto = await m.foto(criada["id"], resposta.json()["token"])
        assert foto["voce"] is None and foto["espectador"] is True
        assert [j["apelido"] for j in foto["jogadores"]] == ["Ana", "Bot fácil"]


@assincrono
async def test_publica_pede_e_um_jogador_aceita(tmp_path):
    async with mesa(tmp_path) as m:
        sala, tokens = await m.dupla()
        pedido = await _assistir(m, sala)
        assert pedido.json()["pendente"] is True
        caio = pedido.json()["token"]
        espera = await m.foto(sala, caio)
        assert espera["fase"] == "espectador_pedido" and "jogadores" not in espera
        da_bia = await m.foto(sala, tokens[1])
        assert da_bia["espectadores"] == [
            {"id": pedido.json()["espectador"], "apelido": "Caio", "pendente": True}
        ]
        aceitou = await m.agir(
            sala, tokens[1], "aceitar_espectador", espectador=pedido.json()["espectador"]
        )
        assert aceitou.status_code == 204
        assert (await m.foto(sala, caio))["espectador"] is True


@assincrono
async def test_recusado_nao_recebe_a_partida(tmp_path):
    async with mesa(tmp_path) as m:
        sala, tokens = await m.dupla()
        pedido = (await _assistir(m, sala)).json()
        ouvinte = await m.ouvir(sala, pedido["token"])
        await m.agir(sala, tokens[0], "recusar_espectador", espectador=pedido["espectador"])
        lidos = []
        while (evento := await ouvinte.proximo()) is not None:
            lidos.append(evento)
        assert lidos[-1][0] == "recusado"  # then its stream ends
        assert (await m.agir(sala, pedido["token"], "chat", texto="oi")).status_code == 403


@assincrono
async def test_espectador_nao_ve_escolha_antes_do_resultado(tmp_path):
    async with mesa(tmp_path) as m:
        criada = await m.criar(bot="facil", publica=False)
        sala = criada["id"]
        caio = (await _assistir(m, sala)).json()["token"]
        ouvinte = await m.ouvir(sala, caio)
        await m.ouvir(sala, criada["token"])
        m.andar(10)  # the presentation: Ana kicks or keeps
        foto = await m.foto(sala, criada["token"])
        acao = (
            {"tipo": "chute", "alvo": [123, 456], "barra": 789}
            if foto["papel"] == "batedor"
            else {"tipo": "defesa", "lado": "direita"}
        )
        await m.agir(sala, criada["token"], **acao)
        visto = await m.foto(sala, caio)
        assert visto["escolha"] is None and "789" not in json.dumps(visto)
        assert sorted(visto["papeis"]) == ["batedor", "goleiro"]
        m.andar(CORRIDA.total_seconds())
        m.andar((JANELA + FOLGA).total_seconds())
        lidos = await ouvinte.ate(lambda tipo, _: tipo == "cobranca")
        antes = json.dumps([dados for _, dados in lidos[:-1]])
        assert "789" not in antes and "direita" not in antes
        assert lidos[-1][1]["lance"]  # the result reaches the stands


@assincrono
async def test_espectador_nao_age(tmp_path):
    async with mesa(tmp_path) as m:
        criada = await m.criar(bot="facil", publica=False)
        caio = (await _assistir(m, criada["id"])).json()["token"]
        assert (await m.agir(criada["id"], caio, "chute", **GOL)).status_code == 403
        assert (await m.agir(criada["id"], caio, "revanche")).status_code == 403


@assincrono
async def test_espectador_fala_no_chat(tmp_path):
    async with mesa(tmp_path) as m:
        sala, tokens = await m.dupla()
        pedido = (await _assistir(m, sala)).json()
        assert (await m.agir(sala, pedido["token"], "chat", texto="oi")).status_code == 409
        await m.agir(sala, tokens[0], "aceitar_espectador", espectador=pedido["espectador"])
        ana = await m.ouvir(sala, tokens[0])
        assert (await m.agir(sala, pedido["token"], "chat", texto="vai, Ana")).status_code == 204
        lidos = await ana.ate(lambda tipo, _: tipo == "chat")
        assert lidos[-1][1]["apelido"] == "Caio" and lidos[-1][1]["espectador"] is True
        assert (await m.agir(sala, pedido["token"], "chat", texto="de novo")).status_code == 429
        m.relogio.andar(1)
        longo = await m.agir(sala, pedido["token"], "chat", texto="x" * 201)
        assert longo.status_code == 422


@assincrono
async def test_espectador_nao_segura_sala_vazia(tmp_path):
    async with mesa(tmp_path) as m:
        criada = await m.criar(bot="facil", publica=False)
        caio = (await _assistir(m, criada["id"])).json()["token"]
        await m.ouvir(criada["id"], caio)  # only the stands listening
        m.andar(45)
        assert not m.mano.viva(criada["id"])


@assincrono
async def test_teto_de_espectadores(tmp_path):
    async with mesa(tmp_path) as m:
        criada = await m.criar(bot="facil", publica=False)
        for n in range(ESPECTADORES_MAX):
            assert (await _assistir(m, criada["id"], f"Fã {n}")).status_code == 200
        assert (await _assistir(m, criada["id"], "Mais um")).status_code == 409


@assincrono
async def test_partida_publica_aparece_para_assistir(tmp_path):
    async with mesa(tmp_path) as m:
        sala, _ = await m.dupla()
        privada = await m.criar(bot="facil", publica=False)
        abertas = m.mano.abertas(m.relogio())
        assert [(s["id"], s["assistir"]) for s in abertas] == [(sala, True)]
        assert abertas[0]["link"].endswith(f"/s/{sala}?assistir")
        assert privada["id"] not in [s["id"] for s in abertas]
