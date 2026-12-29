// Calibracion por frecuencia, sin mirar el futuro. Se ejecuta en la consola del
// navegador en basketball-reference.com (deporte 'nba') o hockey-reference.com
// ('nhl'), porque el entorno del motor no alcanza esas paginas.
// Cada partido se predice SOLO con los anteriores. Los parametros se eligen en
// el primer 60% y todo lo que se informa sale del 40% final.
async function cargar(dep, anio) {
  const urls = dep === 'nba'
    ? ['october', 'november', 'december', 'january', 'february', 'march', 'april'].map(m => `/leagues/NBA_${anio}_games-${m}.html`)
    : [`/leagues/NHL_${anio}_games.html`];
  const [pv, pl, tabla] = dep === 'nba' ? ['visitor_pts', 'home_pts', '#schedule'] : ['visitor_goals', 'home_goals', '#games'];
  const J = [];
  for (const u of urls) {
    const r = await fetch(u); if (!r.ok) continue;
    const d = new DOMParser().parseFromString(await r.text(), 'text/html');
    d.querySelectorAll(`${tabla} tbody tr`).forEach(f => {
      const c = s => f.querySelector(`td[data-stat=${s}]`);
      if (!c(pl) || !c(pl).textContent.trim()) return;
      const k = f.querySelector('th').getAttribute('csk');
      J.push({ t: Date.UTC(+k.slice(0, 4), +k.slice(4, 6) - 1, +k.slice(6, 8)) / 864e5,
        v: c('visitor_team_name').getAttribute('csk').slice(0, 3), l: c('home_team_name').getAttribute('csk').slice(0, 3),
        pv: +c(pv).textContent, pl: +c(pl).textContent, ot: !!c('overtimes').textContent.trim() });
    });
  }
  return J.sort((a, b) => a.t - b.t);
}
function caminar(J, { k, hca, b2b }) { // prediccion con k partidos de encogimiento hacia la liga
  const E = {}, out = []; let sp = 0, n = 0;
  const eq = x => E[x] ??= { n: 0, f: 0, c: 0, u: -9 };
  J.forEach((g, i) => {
    const h = eq(g.l), a = eq(g.v);
    if (h.n >= 10 && a.n >= 10) {
      const L = sp / n, q = (s, m) => (s + k * L) / (m + k);
      const ch = g.t - h.u === 1, ca = g.t - a.u === 1, aj = hca + b2b * (ca - ch);
      out.push({ i, g, ch, ca, h: q(h.f, h.n) * q(a.c, a.n) / L + aj / 2, a: q(a.f, a.n) * q(h.c, h.n) / L - aj / 2 });
    }
    h.n++; h.f += g.pl; h.c += g.pv; h.u = g.t; a.n++; a.f += g.pv; a.c += g.pl; a.u = g.t; sp += g.pl + g.pv; n += 2;
  });
  return out;
}
const media = x => x.reduce((s, y) => s + y, 0) / x.length;
// NBA: error (RMSE) de margen y total por k, separado en ajuste (60%) y prueba (40%).
function evaluar(J, ks = [0, 6, 10, 15, 20, 30, 50], { hca = 1.92, b2b = 2 } = {}) {
  const corte = Math.floor(J.length * 0.6), rmse = (P, f) => Math.sqrt(media(P.map(o => f(o) ** 2)));
  const m = o => o.g.pl - o.g.pv - (o.h - o.a), t = o => o.g.pl + o.g.pv - (o.h + o.a);
  return ks.map(k => { const P = caminar(J, { k, hca, b2b }), a = P.filter(o => o.i < corte), b = P.filter(o => o.i >= corte);
    return { k, margenAjuste: rmse(a, m), margenPrueba: rmse(b, m), totalAjuste: rmse(a, t), totalPrueba: rmse(b, t) }; });
}
// Uso: evaluar(await cargar('nba', 2027))
