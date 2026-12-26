// "Quem é?": the career is on the board; pick players from a searchable, paged list. The server
// judges every pick so far; the day's picks and the streak live in localStorage (per edition).
// No dependencies.
(() => {
  const root = document.getElementById("qe");
  if (!root) return;
  const { edition, label, player } = root.dataset;
  const number = Number(root.dataset.number);
  const archive = root.dataset.archive === "1"; // a past puzzle: its own save, no streak
  const max = Number(root.dataset.max);
  const $ = (id) => document.getElementById(id);
  const form = $("qe-bar"); // the search bar; the picker itself opens in a dialog
  const dialog = $("qe-dialog");
  const search = $("qe-search");
  const KEY = archive ? `quem-e:${edition}:${number}` : `quem-e:${edition}`;
  const PAGE = matchMedia("(max-width: 600px)").matches ? 6 : 12; // a phone keeps the list on one screen

  const read = (key, fallback) => {
    try {
      return JSON.parse(localStorage.getItem(key)) ?? fallback;
    } catch {
      return fallback;
    }
  };
  const write = (key, value) => {
    try {
      localStorage.setItem(key, JSON.stringify(value));
    } catch {
      /* private mode: the game still works, it just forgets */
    }
  };
  const plain = (text) =>
    text.normalize("NFKD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/\s+/g, " ").trim();
  const el = (tag, cls, text) => {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined) node.textContent = text;
    return node;
  };

  const players = JSON.parse($("qe-player-data").textContent).map((p) => ({ ...p, key: plain(p.nome) }));

  // Today's game is also kept under its number, for when it shows up among the past ones.
  const save = () => {
    write(KEY, day);
    if (!archive) write(`${KEY}:${number}`, day);
  };
  let day = geral.meu(read(KEY, null));
  if (!day && archive) {
    // Played on its own day as "today's game": show it as it was left.
    const daily = geral.meu(read(`quem-e:${edition}`, null));
    if (daily && daily.number === number) day = daily;
  }
  // A new day, or the list changed today's player: start over.
  if (!day || day.number !== number || day.player !== player) {
    day = { number, player, palpites: [], desistiu: false };
  }
  if (geral.meu(day).conta) save(); // signed in: from now on it is this account's
  let verdict = null;
  let busy = false;
  let page = 0;

  // Shown where the player is looking: in the search dialog while it is open, else on the page.
  const error = (text) => {
    for (const id of ["qe-error", "qe-dialog-error"]) {
      const shown = (id === "qe-dialog-error") === dialog.open;
      $(id).textContent = shown ? text : "";
      $(id).hidden = !(shown && text);
    }
  };

  const matches = () => {
    const query = plain(search.value);
    if (!query) return players;
    return players
      .filter((p) => p.key.includes(query))
      .sort((a, b) => b.key.startsWith(query) - a.key.startsWith(query) || a.nome.localeCompare(b.nome, "pt"));
  };

  const drawResults = () => {
    const found = matches();
    const pages = Math.max(1, Math.ceil(found.length / PAGE));
    page = Math.min(page, pages - 1);
    const tried = new Set(day.palpites);
    $("qe-results").replaceChildren(
      ...found.slice(page * PAGE, page * PAGE + PAGE).map((p) => {
        const li = el("li");
        const button = el("button", `club${tried.has(p.id) ? " wrong" : ""}`);
        button.type = "button";
        button.title = p.nome;
        button.append(el("span", "club-name", p.nome));
        button.disabled = tried.has(p.id) || busy;
        button.addEventListener("click", () => guess(p.id));
        li.append(button);
        return li;
      }),
    );
    if (!found.length) $("qe-results").append(el("li", "empty", "Nenhum jogador com esse nome."));
    $("qe-page").textContent = `Página ${page + 1} de ${pages} · ${found.length} jogadores`;
    $("qe-prev").disabled = page === 0;
    $("qe-next").disabled = page >= pages - 1;
  };

  const finish = () => {
    if (archive) return; // past puzzles don't count in the streak
    const stats = read(`${KEY}:stats`, { streak: 0, wins: 0, played: 0, last: 0, counted: 0 });
    if (stats.counted !== number) {
      stats.played += 1;
      if (verdict.solved) {
        stats.wins += 1;
        stats.streak = stats.last === number - 1 ? stats.streak + 1 : 1;
        stats.last = number;
      } else {
        stats.streak = 0;
      }
      stats.counted = number;
      write(`${KEY}:stats`, stats);
    }
    $("qe-streak").textContent = stats.streak;
    $("qe-wins").textContent = stats.wins;
    $("qe-played").textContent = stats.played;
  };

  const render = () => {
    $("qe-tries").replaceChildren(
      ...verdict.rows.map((row, i) => {
        const li = el("li");
        li.append(el("span", "n", `${i + 1}º`), el("span", `cell ${row.certo ? "certo" : "longe"}`, row.nome));
        return li;
      }),
    );
    $("qe-hints").replaceChildren(...verdict.hints.map((hint) => el("li", "", hint)));
    form.hidden = verdict.over;
    if (verdict.over && dialog.open) dialog.close();
    $("qe-result").hidden = !verdict.over;
    drawResults();
    if (!verdict.over) return;
    import("/static/geral/ganho.js").then((g) => g.mostrarGanho($("qe-result").firstElementChild, `quem-e/${edition}/${number}`));
    $("qe-name").textContent = verdict.reveal.nome;
    $("qe-name").classList.remove("blink");
    $("qe-title").textContent = geral.titulo(verdict.solved, verdict.rows.length, max);
    $("qe-final").textContent = `${verdict.reveal.nome}${verdict.reveal.posicao ? " · " + verdict.reveal.posicao : ""}`;
    finish();
    geral.mostrarResultado($("qe-result"));
  };

  const judge = async () => {
    const response = await fetch(`/api/jogos/quem-e/${edition}/${number}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ palpites: day.palpites, desistiu: Boolean(day.desistiu) }),
    });
    if (!response.ok) {
      const problem = new Error(`HTTP ${response.status}`);
      problem.status = response.status;
      throw problem;
    }
    verdict = await response.json();
    render();
  };

  // Saved picks the server no longer knows (the player list changed): start today over.
  const restart = () => {
    day = { number, player, palpites: [], desistiu: false };
    verdict = null;
    save();
    form.hidden = false;
    $("qe-tries").replaceChildren();
    $("qe-hints").replaceChildren();
    error("A lista de jogadores mudou e o jogo de hoje recomeçou.");
  };

  const play = async (change, undo) => {
    if (busy) return;
    busy = true; // one pick in flight at a time
    change();
    drawResults();
    try {
      await judge();
      save();
      error("");
      if (dialog.open) dialog.close(); // show the board light up
      search.value = "";
      page = 0;
    } catch (problem) {
      if (problem.status === 422) restart();
      else {
        undo();
        error("Não deu para conferir agora. Tente de novo.");
      }
    } finally {
      busy = false;
      drawResults();
    }
  };

  const guess = (id) => {
    if (day.palpites.length >= max) return;
    play(
      () => day.palpites.push(id),
      () => day.palpites.pop(),
    );
  };

  search.addEventListener("input", () => {
    page = 0;
    drawResults();
  });
  $("qe-form").addEventListener("submit", (event) => {
    event.preventDefault(); // Enter picks the player when the search leaves only one
    const found = matches();
    if (found.length === 1 && !day.palpites.includes(found[0].id)) guess(found[0].id);
  });
  // One tap ends the day (and the streak): the second one confirms.
  $("qe-give-up").addEventListener("click", (e) =>
    geral.confirmado(e.currentTarget, "Ver a resposta? Toque de novo") &&
    play(
      () => (day.desistiu = true),
      () => (day.desistiu = false),
    ),
  );
  $("qe-prev").addEventListener("click", () => {
    page -= 1;
    drawResults();
  });
  $("qe-next").addEventListener("click", () => {
    page += 1;
    drawResults();
  });

  $("qe-share").addEventListener("click", () => {
    const score = verdict.solved ? verdict.rows.length : "X";
    // Giving up before any guess still shares a line, not an empty one.
    const squares = verdict.rows.map((row) => (row.certo ? "🟩" : "🟥")).join("") || "🏳️";
    const text = `Quem é? #${number} · ${label} ${score}/${max}\n${squares}\n${location.origin}${location.pathname}?de=convite`;
    geral.compartilhar($("qe-copied"), text);
  });

  drawResults();
  if (day.palpites.length || day.desistiu) {
    form.hidden = true; // until we know whether today's game is over
    judge().catch((problem) => {
      if (problem.status === 422) restart();
      form.hidden = false;
      drawResults();
    });
  }
  $("qe-open").addEventListener("click", () => {
    dialog.showModal();
    search.focus();
  });
  $("qe-close").addEventListener("click", () => dialog.close());
  dialog.addEventListener("click", (event) => {
    if (event.target === dialog) dialog.close(); // a tap on the dimmed page around it
  });
})();
