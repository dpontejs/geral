// "Onde jogou?": pick clubs from a searchable, country-filtered, paged list; the server judges
// every club picked so far. The day's picks and the streak live in localStorage (per edition).
// No dependencies.
(() => {
  const root = document.getElementById("oj");
  if (!root) return;
  const { edition, label, player } = root.dataset;
  const number = Number(root.dataset.number);
  const archive = root.dataset.archive === "1"; // a past puzzle: its own save, no streak
  const max = Number(root.dataset.max);
  const $ = (id) => document.getElementById(id);
  const form = $("oj-bar"); // the search bar; the picker itself opens in a dialog
  const dialog = $("oj-dialog");
  const search = $("oj-search");
  const KEY = archive ? `onde-jogou:${edition}:${number}` : `onde-jogou:${edition}`;
  const PAGE = matchMedia("(max-width: 600px)").matches ? 6 : 12; // a phone keeps the list on one screen
  const ALL = "Todos";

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

  // The club list: every name and alias searchable without accents.
  const clubs = JSON.parse($("oj-club-data").textContent).map((club) => ({
    ...club,
    keys: [club.nome, ...club.apelidos].map(plain),
  }));
  const byCountry = new Map();
  clubs.forEach((club) => byCountry.set(club.pais, (byCountry.get(club.pais) || 0) + 1));
  // Brazil first, then the countries with more clubs; "Outros" last.
  const countries = [...byCountry.keys()].sort(
    (a, b) =>
      (b === "Brasil") - (a === "Brasil") ||
      (a === "Outros") - (b === "Outros") ||
      byCountry.get(b) - byCountry.get(a) ||
      a.localeCompare(b, "pt"),
  );

  // The full list follows the same order: Brazil's clubs first.
  const rank = new Map(countries.map((name, i) => [name, i]));
  clubs.sort((a, b) => rank.get(a.pais) - rank.get(b.pais) || a.nome.localeCompare(b.nome, "pt"));
  const TOP = 8; // countries shown as chips; the rest go in a menu

  // Today's game is also kept under its number, for when it shows up among the past ones.
  const save = () => {
    write(KEY, day);
    if (!archive) write(`${KEY}:${number}`, day);
  };
  let day = geral.meu(read(KEY, null));
  if (!day && archive) {
    // Played on its own day as "today's game": show it as it was left.
    const daily = geral.meu(read(`onde-jogou:${edition}`, null));
    if (daily && daily.number === number) day = daily;
  }
  // A new day, or the list changed today's player: start over.
  if (!day || day.number !== number || day.player !== player) {
    day = { number, player, palpites: [], desistiu: false };
  }
  if (geral.meu(day).conta) save(); // signed in: from now on it is this account's
  let verdict = null;
  let busy = false;
  let country = ALL;
  let page = 0;

  // Shown where the player is looking: in the search dialog while it is open, else on the page.
  const error = (text) => {
    for (const id of ["oj-error", "oj-dialog-error"]) {
      const shown = (id === "oj-dialog-error") === dialog.open;
      $(id).textContent = shown ? text : "";
      $(id).hidden = !(shown && text);
    }
  };

  const matches = () => {
    const query = plain(search.value);
    let found = clubs.filter((c) => country === ALL || c.pais === country);
    if (query) {
      found = found
        .filter((c) => c.keys.some((k) => k.includes(query)))
        .sort(
          (a, b) =>
            b.keys.some((k) => k.startsWith(query)) - a.keys.some((k) => k.startsWith(query)) ||
            a.nome.localeCompare(b.nome, "pt"),
        );
    }
    return found;
  };

  const picked = () => {
    // Club name -> "found" | "wrong", from the last verdict.
    const marks = new Map();
    // The edition's own team comes lit from the page, before any guess.
    document.querySelectorAll(".slot-club.given").forEach((s) => marks.set(s.textContent, "found"));
    if (!verdict) return marks;
    verdict.slots.forEach((s) => (s.achado || s.dado) && marks.set(s.clube, "found"));
    verdict.erros.forEach((name) => marks.set(name, "wrong"));
    return marks;
  };

  const choose = (name) => {
    country = name;
    page = 0;
    drawCountries();
    drawResults();
  };

  const drawCountries = () => {
    const chips = [ALL, ...countries.slice(0, TOP)].map((name) => {
      const count = name === ALL ? clubs.length : byCountry.get(name);
      const chip = el("button", "chip", `${name} (${count})`);
      chip.type = "button";
      chip.setAttribute("aria-pressed", String(name === country));
      chip.addEventListener("click", () => choose(name));
      return chip;
    });
    const rest = countries.slice(TOP);
    if (rest.length) {
      const menu = el("select", `chip${rest.includes(country) ? " on" : ""}`);
      menu.setAttribute("aria-label", "Outro país");
      menu.append(el("option", "", "Outro país…"));
      menu.firstChild.value = "";
      rest.forEach((name) => {
        const option = el("option", "", `${name} (${byCountry.get(name)})`);
        option.value = name;
        option.selected = name === country;
        menu.append(option);
      });
      menu.addEventListener("change", () => choose(menu.value || ALL));
      chips.push(menu);
    }
    $("oj-countries").replaceChildren(...chips);
  };

  const drawResults = () => {
    const found = matches();
    const pages = Math.max(1, Math.ceil(found.length / PAGE));
    page = Math.min(page, pages - 1);
    const marks = picked();
    $("oj-results").replaceChildren(
      ...found.slice(page * PAGE, page * PAGE + PAGE).map((club) => {
        const li = el("li");
        const button = el("button", `club ${marks.get(club.nome) || ""}`.trim());
        button.type = "button";
        // the name the stands use ("Ponte Preta"); the registered one stays in the title and the guess
        button.append(el("span", "club-name", club.apelidos[0] || club.nome), el("span", "club-country", club.pais));
        button.title = club.nome; // the full name when two lines cut it
        button.disabled = marks.has(club.nome) || busy;
        button.addEventListener("click", () => guess(club.nome));
        li.append(button);
        return li;
      }),
    );
    if (!found.length) $("oj-results").append(el("li", "empty", "Nenhum clube com esse nome. Tente um apelido ou outro país."));
    $("oj-page").textContent = `Página ${page + 1} de ${pages} · ${found.length} clubes`;
    $("oj-prev").disabled = page === 0;
    $("oj-next").disabled = page >= pages - 1;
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
    $("oj-streak").textContent = stats.streak;
    $("oj-wins").textContent = stats.wins;
    $("oj-played").textContent = stats.played;
  };

  const render = () => {
    const slots = $("oj-slots").children;
    verdict.slots.forEach((slot, i) => {
      if (!slot.clube) return;
      const shown = slots[i].lastElementChild;
      const kind = slot.dado ? "given" : slot.achado ? "found" : "missed";
      shown.replaceWith(el("span", `slot-club ${kind}`, slot.clube));
    });
    $("oj-wrong").textContent = verdict.erros.length
      ? `Errou (${verdict.erros.length} de ${max}): ${verdict.erros.join(", ")}`
      : "";
    form.hidden = verdict.over;
    if (verdict.over && dialog.open) dialog.close();
    $("oj-result").hidden = !verdict.over;
    drawResults();
    if (!verdict.over) return;
    import("/static/geral/ganho.js").then((g) => g.mostrarGanho($("oj-result").firstElementChild, `onde-jogou/${edition}/${number}`));
    $("oj-title").textContent = verdict.solved ? "Carreira completa! Conhece a bola" : "Faltou clube nessa carreira";
    $("oj-final").textContent = `${verdict.achados} de ${verdict.total} clubes`;
    finish();
    geral.mostrarResultado($("oj-result"));
  };

  const judge = async () => {
    const response = await fetch(`/api/jogos/onde-jogou/${edition}/${number}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ palpites: day.palpites, desistiu: day.desistiu }),
    });
    if (!response.ok) {
      const problem = new Error(`HTTP ${response.status}`);
      problem.status = response.status;
      throw problem;
    }
    verdict = await response.json();
    render();
  };

  // Saved picks the server no longer knows (a club renamed during the day): start today over.
  const restart = () => {
    day = { number, player, palpites: [], desistiu: false };
    verdict = null;
    save();
    form.hidden = false;
    error("A lista de clubes mudou e o jogo de hoje recomeçou.");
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

  const guess = (name) =>
    play(
      () => day.palpites.push(name),
      () => day.palpites.pop(),
    );

  search.addEventListener("input", () => {
    page = 0;
    drawResults();
  });
  $("oj-form").addEventListener("submit", (event) => {
    event.preventDefault(); // Enter picks the club when the search leaves only one
    const found = matches();
    if (found.length === 1 && !picked().has(found[0].nome)) guess(found[0].nome);
  });
  $("oj-prev").addEventListener("click", () => {
    page -= 1;
    drawResults();
  });
  $("oj-next").addEventListener("click", () => {
    page += 1;
    drawResults();
  });
  // One tap ends the day (and the streak): the second one confirms.
  $("oj-give-up").addEventListener("click", (e) =>
    geral.confirmado(e.currentTarget, "Ver a resposta? Toque de novo") &&
    play(
      () => (day.desistiu = true),
      () => (day.desistiu = false),
    ),
  );

  $("oj-share").addEventListener("click", () => {
    const found = verdict.achados;
    const squares = "🟩".repeat(found) + "⬛".repeat(verdict.total - found);
    const text = `Onde jogou? #${number} · ${label} ${found}/${verdict.total}\n${squares}\n${location.origin}${location.pathname}?de=convite`;
    geral.compartilhar($("oj-copied"), text);
  });

  drawCountries();
  drawResults();
  if (day.palpites.length || day.desistiu) {
    form.hidden = true; // until we know whether today's game is over
    judge().catch((problem) => {
      if (problem.status === 422) restart();
      form.hidden = false;
      drawResults();
    });
  }
  $("oj-open").addEventListener("click", () => {
    dialog.showModal();
    search.focus();
  });
  $("oj-close").addEventListener("click", () => dialog.close());
  dialog.addEventListener("click", (event) => {
    if (event.target === dialog) dialog.close(); // a tap on the dimmed page around it
  });
})();
