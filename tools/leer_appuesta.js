// Lee las lineas y todas las alternativas de appuesta.do desde el navegador del PC.
// Solo lectura: abre cada partido y mueve los deslizadores de linea; nunca toca una cuota.
//
// 1. Abrir ?page=championship&championshipIds=3232 (NHL) y pegar este archivo entero.
// 2. leer('nhl', 'DD/MM')           -> esperar a que OUTL.done sea true (unos 10 s por partido)
// 3. abrir('NBA'); leer('nba', 'DD/MM')     (sin recargar la pagina: se perderia lo leido)
// 4. volcar()                        -> texto para `python -m sportlab.lineas`
var OUTL = window.OUTL = {log: [], g: {}, done: true};
var raiz = () => [...document.querySelectorAll('div')].find(e => e.shadowRoot).shadowRoot;
var pausa = ms => new Promise(r => setTimeout(r, ms));
var hasta = async (f, ms = 20000) => {
  for (const t = Date.now(); Date.now() - t < ms; await pausa(150)) { try { const v = f(); if (v) return v; } catch (e) { /* aun cargando */ } }
  return null;
};
var evento = () => new URL(location.href).searchParams.get('eventId');
var texto = e => (e.innerText || '').replace(/\n+/g, '|');
var filas = dia => [...raiz().querySelectorAll('[class*="EventBoxRoot-sc"]')].filter(r => r.innerText.includes(dia));
var barras = () => [...raiz().querySelectorAll('input[type=range]')];
var mercado = barra => {
  let p = barra;
  for (let k = 0; k < 14 && (p = p.parentElement); k++) if (/Hándicap|Total/.test(p.innerText) && /[+-]\d{3}/.test(p.innerText)) return texto(p);
  return '';
};
var escalera = async i => {
  const pasos = [], {min, max} = barras()[i];
  for (let v = +min; v <= +max; v++) {
    const b = barras()[i];
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(b, String(v));
    b.dispatchEvent(new Event('input', {bubbles: true})); b.dispatchEvent(new Event('change', {bubbles: true}));
    await pausa(90);
    pasos.push(mercado(barras()[i]));
  }
  return pasos;
};
window.leer = async (liga, dia) => {
  OUTL.done = false;
  try {
    await hasta(() => filas(dia).length);
    const n = filas(dia).length;
    for (let i = 0; i < n; i++) {
      if (i) history.back();
      if (!await hasta(() => !evento() && filas(dia).length >= n)) { OUTL.log.push(`${liga} ${i}: no volvio la lista`); break; }
      await pausa(500);
      const fila = filas(dia)[i], cabecera = texto(fila);
      fila.querySelector('[class*="CompetitorWrapper-sc"]').click();
      const id = await hasta(evento);
      await hasta(() => barras().length); await pausa(1500);
      const escaleras = [];
      for (let j = 0; j < barras().length; j++) escaleras.push(await escalera(j));
      const pagina = [...raiz().children].map(texto).join('|'), fijo = pagina.indexOf('|Total|Más');
      OUTL.g[id] = {liga, head: cabecera, lad: escaleras, reg: fijo > 0 ? pagina.slice(fijo, fijo + 520) : null,
        gan: (pagina.match(/\|Ganador \(incl[^|]*\)\|(?:BB\|)?(?:PA\|)?([^|]+\|[+-]\d+\|[^|]+\|[+-]\d+)/) || [])[1]};
      OUTL.log.push(`${liga} ${i} ${id} ${escaleras.map(x => x.length)}`);
    }
  } catch (e) { OUTL.log.push('ERROR ' + e); }
  OUTL.done = true;
};
window.abrir = liga => [...raiz().querySelectorAll('*')].find(e => !e.children.length && e.textContent.trim() === liga).click();
// El relleno hace que la herramienta guarde el resultado en un archivo en vez de mostrarlo.
window.volcar = () => '@@INI@@' + JSON.stringify(OUTL.g) + '@@FIN@@' + ' relleno'.repeat(8000);
