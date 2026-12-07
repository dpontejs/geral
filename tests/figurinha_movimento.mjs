// The motion of a Figurinha lance's script, measured for test_figurinha_roteiro_js.py.
const [modulo, args] = process.argv.slice(2);
const { roteiro, posicaoEm, bolaEm } = await import(modulo);
const [lance, ataque, defesa, cartas, sementes] = JSON.parse(args);
const DT = 1 / 30;
const out = [];
for (const s of sementes) {
  const r = roteiro(lance, ataque, defesa, cartas, s);
  const jog = Object.fromEntries(r.jogadores.map((j) => [j.chave, j]));
  const corpo = (k, t) => posicaoEm(jog[k].quadros, t);
  const d = (a, b) => Math.hypot(a[0] - b[0], a[a.length - 1] - b[b.length - 1]);
  let vmax = 0, conduz = 0, salto = 0, perto = Infinity;
  const passes = [];
  for (let t = 0; t < r.chute.t; t += DT) {
    for (const j of r.jogadores) {
      if (!j.goleiro) vmax = Math.max(vmax, d(corpo(j.chave, t), corpo(j.chave, t + DT)) / DT);
    }
    const ev = r.bola.filter((e) => e.t <= t).at(-1);
    const b = bolaEm(r, t);
    const chegou = ev.tipo === "passe" && t >= ev.t + ev.dur;
    const dono = ev.tipo === "com" ? ev.quem : chegou ? ev.para : null;
    if (dono) conduz = Math.max(conduz, d(b, corpo(dono, t)));
    salto = Math.max(salto, d(b, bolaEm(r, t + DT)) / DT);
    for (const z of r.jogadores) {
      if (z.lado !== "defesa" || z.goleiro) continue;
      for (const o of r.jogadores) {
        if (o !== z && !o.goleiro) perto = Math.min(perto, d(corpo(z.chave, t), corpo(o.chave, t)));
      }
    }
  }
  for (const e of r.bola.filter((e) => e.tipo === "passe"))
    passes.push({
      sai: d(bolaEm(r, e.t), corpo(e.de, e.t)),
      chega: d(bolaEm(r, e.t + e.dur), corpo(e.para, e.t + e.dur)),
    });
  const ultimo = r.bola.filter((e) => e.tipo === "com").at(-1).t;
  const autor = corpo(r.chute.de, r.chute.t);
  const zag = r.jogadores.filter((j) => j.lado === "defesa" && !j.goleiro);
  const zagueiros = zag.map((z) => corpo(z.chave, r.chute.t));
  // the ground each one covered (out and back counts)
  const andou = zag.map((z) => {
    let s = 0;
    for (let t = 0; t < r.chute.t; t += DT) s += d(corpo(z.chave, t), corpo(z.chave, t + DT));
    return s;
  });
  out.push({ s, vmax, conduz, salto, perto, passes, folga: r.chute.t - ultimo, autor, zagueiros, andou });
}
console.log(JSON.stringify(out));
