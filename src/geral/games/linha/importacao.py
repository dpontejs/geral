"""Pure steps of the Linha de Passe import; `scripts/import_linha.py` downloads and calls these."""

import re
from collections import Counter

from geral.games import ptwiki
from geral.games.linha.dados import Dados, Jogador
from geral.games.onde_jogou import FIRST_YEAR, NOT_A_CLUB, normalize
from geral.games.setea0.importacao import ARQUIVO, _fechadas, colunas, nome_limpo, passagens
from geral.games.wikipedia import Stint

TOTAL = re.compile(r"\btotal\b", re.IGNORECASE)
# Besides the national and reserve teams of NOT_A_CLUB: other sports and sections of a club.
OUTRO_TIME = re.compile(
    r"\bwomen|\bfemini|\bféminin|\byouth\b|futsal|futebol de areia|beach soccer|olympic|"
    r"\bjunior team\b|\bcastilla\b|\bC$|^Jong ",
    re.IGNORECASE,
)
RECENTE = 2  # years an open stay is believed without a confirmation
ANTIGA = 8  # years after which both articles must still show the stay as open
MAIS_LONGA = 25  # years at one club; more is a typo ("1937–2019") or a page left behind


def quadro(texto: str) -> dict[str, str]:
    """The first infobox of an article with a club career (a former player may be a politician)."""
    for inicio in re.finditer(r"\{\{\s*Info/", texto):
        params = ptwiki.infobox(texto[inicio.start() :])
        if colunas(params):
            return params
    return {}


def _sem_sobras(coluna: str) -> str:
    """The column without blank lines and the "Total" of the games."""
    linhas = ptwiki.LINE.split(coluna)
    return "<br />".join(x for x in linhas if x.strip() and not TOTAL.search(x))


def carreira_pt(params: dict[str, str], clubes: str) -> list[Stint]:
    """The stays of a Portuguese infobox; `clubes` is its expanded clubs column.

    Empty when years and clubs do not pair up.
    """
    anos = (colunas(params) or ("", ""))[0]
    clubes = ARQUIVO.sub("", clubes)
    stints = ptwiki.parse_career(anos, clubes)
    if stints is None:
        stints = ptwiki.parse_career(_sem_sobras(anos), _sem_sobras(clubes))
    if not stints:
        return []
    # An article links a club once: the second "Grêmio" is plain text.
    links = {nome: pagina for pagina, nome in ptwiki.shown_names(clubes).items()}
    stints = [Stint(s.start, s.end, links.get(s.target, s.target)) for s in stints]
    # The loans come after the stay they interrupt: the one at the current club is still open.
    linhas = zip(ptwiki.LINE.split(colunas(params)[1]), ptwiki.LINE.split(clubes), strict=False)
    no_atual = [expandida for linha, expandida in linhas if (a := _atual(params)) and a in linha]
    atuais = {pagina for texto in no_atual for pagina in ptwiki.shown_names(texto)}
    return [
        antes if antes.end is None and antes.target in atuais else depois
        for antes, depois in zip(stints, _fechadas(stints), strict=True)
    ]


def _atual(params: dict[str, str]) -> str:
    chaves = ("actualclube", "atualclube", "clubeatual", "clube atual")
    return next((params[c] for c in chaves if params.get(c)), "")


def em_atividade(params: dict[str, str]) -> bool:
    """The infobox names a current club, and it is one of the career."""
    atual = _atual(params)
    return bool(atual) and atual in (colunas(params) or ("", ""))[1]


def ids_de_clubes(
    paginas: dict[str, str | None], info: dict[str, dict], fixes: dict[str, dict]
) -> dict[str, str]:
    """Club page -> its single id, without national, youth and reserve teams."""
    ids = {}
    for pagina, qid in paginas.items():
        qid = fixes.get(qid, {}).get("mesmo_que", qid)
        rotulo = (info.get(qid) or {}).get("label", "")
        textos = () if fixes.get(qid, {}).get("nome") else (rotulo, pagina)  # named: reviewed
        if not qid or fixes.get(qid, {}).get("ignorar"):
            continue
        if not any(r.search(t) for r in (NOT_A_CLUB, OUTRO_TIME) for t in textos):
            ids[pagina] = qid
    return ids


def _fechar(stint: Stint, outra: list[Stint], ativo: bool, ano: int) -> Stint | None:
    """The stay with a first and a last year that can be trusted; None without any year.

    A page nobody edits keeps a stay open ("2013–") for good. `outra`: the career in the other
    language, which may say until when; `ativo`: the Portuguese article confirms the current club.
    Without a confirmation only the first year is known.
    """
    inicio, fim = stint.start, stint.end
    if inicio is None:
        return None
    if inicio < FIRST_YEAR:  # "????–1991"
        return Stint(fim, fim, stint.target) if fim else None
    if fim is None:
        fins = [
            s.end
            for s in outra
            if s.target == stint.target and s.start and (s.end or ano) >= inicio
        ]
        if fins and None not in fins:
            fim = max(f for f in fins if f)
        elif inicio >= ano - RECENTE:
            fim = ano
        elif inicio >= ano - ANTIGA:
            fim = ano if ativo or fins else inicio
        else:
            fim = ano if ativo and fins else inicio
    return Stint(inicio, fim if fim - inicio <= MAIS_LONGA else inicio, stint.target)


def juntar(
    pt: list[Stint], en: list[Stint], ano: int, ativo: bool = True
) -> list[tuple[str, int, int]]:
    """The dated stays by club id, in order; the English career only adds the ones `pt` lacks.

    Years that differ by one are the same stay ("2002–2004" and "2003–2004").
    """
    do_pt = [f for s in pt if (f := _fechar(s, en, ativo, ano))]
    do_en = [f for s in en if (f := _fechar(s, pt, ativo, ano))]

    def no_pt(s: Stint) -> bool:
        return any(
            p.target == s.target and p.start <= s.end + 1 and s.start <= p.end + 1 for p in do_pt
        )

    todos = do_pt + [s for s in do_en if not no_pt(s)]
    clubes = {s.target for s in todos}
    return sorted(
        ((clube, *anos) for clube in clubes for anos in passagens(todos, clube, ano)),
        key=lambda p: (p[1], p[2], p[0]),
    )


def fama(pagina: dict, visitas: dict[str, int | None]) -> int:
    """Known abroad and looked up at home: Wikipedias with an article times the Portuguese views."""
    return (pagina["wikis"] + 1) * ((visitas.get(pagina.get("pt", "")) or 0) + 1)


def carreiras(
    bruto: dict[str, dict], fixes: dict[str, dict], ano: int, ingles: bool = True
) -> dict[str, list[tuple[str, int, int]]]:
    """Player -> dated stays by club id (none: nothing found). `ingles` off: Portuguese only."""
    ids_pt = ids_de_clubes(bruto["clubes_pt"], bruto["info"], fixes)
    ids_en = ids_de_clubes(bruto["clubes_en"], bruto["info"], fixes)

    def por_id(stints: list[Stint], ids: dict[str, str]) -> list[Stint]:
        return [Stint(s.start, s.end, ids[s.target]) for s in stints if s.target in ids]

    achadas = {}
    for qid, pagina in bruto["paginas"].items():
        params = bruto["quadros"].get(pagina.get("pt", "")) or {}
        clubes = (colunas(params) or ("", ""))[1]
        pt = carreira_pt(params, bruto["expandidos"].get(clubes) or "") if clubes else []
        en = [Stint(*s) for s in bruto["ingles"].get(pagina.get("en", "")) or []] if ingles else []
        achadas[qid] = juntar(por_id(pt, ids_pt), por_id(en, ids_en), ano, em_atividade(params))
    return achadas


def _nomes_dos_clubes(
    bruto: dict[str, dict], fixes: dict[str, dict], usos: Counter[str]
) -> dict[str, str]:
    """Club id -> short name: the one of clubes.toml, else the one the articles show.

    Of two clubs with one name, the one with more players keeps it; the others add what tells
    them apart in the title of the article ("Botafogo (PB)"), or take the full name.
    """
    ids = ids_de_clubes(bruto["clubes_pt"], bruto["info"], fixes)
    mostrados: dict[str, Counter[str]] = {}
    for texto in bruto["expandidos"].values():
        for pagina, nome in ptwiki.shown_names(texto or "").items():
            if pagina in ids:
                mostrados.setdefault(ids[pagina], Counter())[nome] += 1
    paginas: dict[str, set[str]] = {}
    for pagina, qid in [
        *ids_de_clubes(bruto["clubes_en"], bruto["info"], fixes).items(),
        *ids.items(),
    ]:
        paginas.setdefault(qid, set()).add(pagina)
    nomes: dict[str, str] = {}
    dados: set[str] = set()
    for qid in sorted(usos, key=lambda q: (-usos[q], q)):
        rotulo = (bruto["info"].get(qid) or {}).get("label") or min(paginas[qid])
        mais_visto = mostrados[qid].most_common(1)[0][0] if qid in mostrados else rotulo
        nome = fixes.get(qid, {}).get("nome") or mais_visto
        onde = [m.group() for p in sorted(paginas[qid]) if (m := re.search(r"\([^)]+\)$", p))]
        opcoes = [nome, *(f"{nome} {x}" for x in sorted(onde, key=len)), rotulo, f"{rotulo} {qid}"]
        nomes[qid] = next(x for x in opcoes if normalize(x) not in dados)
        dados.add(normalize(nomes[qid]))
    return nomes


def _quadro_de(bruto: dict[str, dict], qid: str) -> dict[str, str]:
    return bruto["quadros"].get(bruto["paginas"][qid].get("pt", "")) or {}


def _como_a_torcida_chama(nome: str, do_quadro: str) -> str:
    """ "Marcos Aoás Corrêa" -> "Marquinhos (Marcos Aoás Corrêa)": the search finds both names."""
    palavras = normalize(nome.replace("'", "")).split()
    curto = normalize(do_quadro).split()
    if not curto or len(curto) > len(palavras) or set(curto) <= set(palavras):
        return nome
    return f"{do_quadro} ({nome})"


def _completo(bruto: dict[str, dict], qid: str) -> str:
    pagina = bruto["paginas"][qid]
    params = _quadro_de(bruto, qid)
    inteiro = params.get("nomecompleto") or params.get("nome completo") or ""
    return nome_limpo(inteiro) or pagina.get("en") or pagina.get("pt") or qid


def montar(
    nomes: dict[str, str],
    bruto: dict[str, dict],
    fixes: dict[str, dict],
    ano: int,
) -> Dados:
    """The game data, the best known players first; who has no dated stay is left out."""
    achadas = {qid: c for qid, c in carreiras(bruto, fixes, ano).items() if c and qid in nomes}
    usos = Counter(clube for c in achadas.values() for clube in {p[0] for p in c})
    ordem = sorted(achadas, key=lambda q: (-fama(bruto["paginas"][q], bruto["visitas"]), q))
    jogadores = {
        q: Jogador(
            nome=_como_a_torcida_chama(nomes[q], nome_limpo(_quadro_de(bruto, q).get("nome", ""))),
            passagens=achadas[q],
        )
        for q in ordem
    }
    # The search shows name and years: two players equal in both take the full name too.
    iguais = Counter((normalize(j.nome), j.anos) for j in jogadores.values())
    for qid, jogador in jogadores.items():
        if iguais[normalize(jogador.nome), jogador.anos] > 1:
            jogador.nome = f"{jogador.nome} ({_completo(bruto, qid)})"
    clubes = _nomes_dos_clubes(bruto, fixes, usos)
    return Dados(clubes=dict(sorted(clubes.items())), jogadores=jogadores)
