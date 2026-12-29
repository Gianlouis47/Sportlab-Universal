/* Lee en appuesta.do las lineas de jugadores de la NBA. Solo mira: nunca toca una cuota.
 *
 * Se pega en la consola del navegador con la NBA abierta y despues:
 *   leerJugadores.empezar('29/12')          // corre solo, 3 a 5 minutos por partido
 *   leerJugadores.estado                    // avance; termina con listo = true
 *   leerJugadores.volcar()                  // JSON entre @@INI@@ y @@FIN@@
 *
 * fijas:     { mercado: { equipo: "Jugador|linea|mas|menos|..." } }
 * escaleras: { mercado: { jugador: "equipo#linea|Mas de|numero|cuota|..." } }   la pagina solo ofrece "mas"
 */
(() => {
  const FIJAS = {
    Puntos: { points: 'Puntos Más de/Menos de (incl. prórroga)' },
    Rebotes: { rebounds: 'Rebotes Más de/Menos de (incl. prórroga)' },
    Asistencias: { assists: 'Asistencias Más de/Menos de (incl. prórroga)' },
    Combos: {
      pts_ast: 'Puntos-Asistencias Más de/Menos de (incl. prórroga)',
      pts_reb: 'Puntos-Rebotes Más de/Menos de (incl. prórroga)',
      reb_ast: 'Rebotes - Asistencias Más de/Menos de (incl. prórroga)',
      pts_reb_ast: 'Puntos - Rebotes - Asistencias de jugador (incl. prórroga)',
    },
  };
  const ESCALERAS = {
    points: 'Puntos (incl. prórroga)', rebounds: 'Rebotes (incl. prórroga)', assists: 'Asistencias (incl. prórroga)',
    pts_ast: 'Pts-Asist. (incl. prórroga)', pts_reb: 'Pts-Reb (incl. prórroga)', reb_ast: 'Reb-Ast. (incl. prórroga)',
  };

  const espera = (ms) => new Promise((r) => setTimeout(r, ms));
  const raiz = () => [...document.querySelectorAll('div')].find((e) => e.shadowRoot).shadowRoot;
  const hoja = (texto, en = raiz()) => [...en.querySelectorAll('*')].find((e) => !e.children.length && e.textContent.trim() === texto);
  const boton = (texto, en = raiz()) => [...en.querySelectorAll('button')].find((b) => b.textContent.trim() === texto);
  const plano = (e) => e.innerText.replace(/\n+/g, '|');
  const evento = () => new URL(location.href).searchParams.get('eventId');
  const equipos = (fila) => [...fila.querySelectorAll('[class*="CompetitorWrapper-sc"]')];

  async function hasta(condicion, ms = 20000) {
    for (const inicio = Date.now(); Date.now() - inicio < ms; await espera(150)) {
      try { const v = condicion(); if (v) return v; } catch { /* la pagina todavia se esta dibujando */ }
    }
    return null;
  }

  /* La caja propia del mercado. Subir mas alla mezcla mercados: el 29-dic una caja plegada
     devolvio los numeros de otra y daba "99 % a +2200". */
  const caja = (titulo) => hoja(titulo)?.closest('[class*="EventDetailsMarketBoxRoot"]') ?? null;

  async function abrir(titulo) {
    if (!(await hasta(() => caja(titulo), 7000))) return false;
    const conCuotas = () => caja(titulo).querySelector('[class*="OddBoxButton"], [class*="MoreOddsButton"]');
    if (!conCuotas()) caja(titulo).querySelector('[class*="EventDetailsMarketHeader"]').click();
    return Boolean(await hasta(conCuotas, 3000));
  }

  async function mostrarEquipo(buscar, equipo) {
    boton(equipo, buscar())?.click();
    await espera(450);
    hoja('Más jugadores', buscar())?.click();
    await espera(450);
  }

  async function leerFijas(nombres) {
    const tab = await hasta(() => hoja('Especiales por jugador'));
    if (!tab) return {};
    await espera(600);
    tab.click();
    const salida = {};
    for (const [grupo, mercados] of Object.entries(FIJAS)) {
      const pestana = await hasta(() => boton(grupo), 8000);
      if (!pestana) continue;
      pestana.click();
      await espera(600);
      for (const [clave, titulo] of Object.entries(mercados)) {
        const buscar = () => caja(titulo);
        if (!(await abrir(titulo))) continue;
        salida[clave] = {};
        for (const equipo of nombres) {
          await mostrarEquipo(buscar, equipo);
          salida[clave][equipo] = plano(buscar()).split('Menos de|').pop();
        }
      }
    }
    return salida;
  }

  async function leerEscalera(columna) {
    const flecha = () => columna()?.querySelector('[class*="MoreOddsButton"]');
    if (!flecha()) return plano(columna());
    const abierta = () => [...raiz().querySelectorAll('[class*="MoreOddsPortalContainer"]')].pop();
    flecha().click();
    const cuadro = await hasta(() => (/\d/.test(abierta()?.innerText ?? '') ? abierta() : null), 1500);
    const texto = plano(cuadro ?? columna());
    flecha()?.click();
    await hasta(() => !abierta(), 1200);
    return texto;
  }

  async function leerEscaleras(nombres) {
    const tab = await hasta(() => hoja('Jugador - Logros'));
    if (!tab) return {};
    await espera(700);
    tab.click();
    await hasta(() => raiz().querySelector('[class*="MoreOddsButton"]'), 12000);
    await espera(1200);
    const salida = {};
    for (const [clave, titulo] of Object.entries(ESCALERAS)) {
      const buscar = () => caja(titulo);
      if (!(await abrir(titulo))) continue;
      salida[clave] = {};
      for (const equipo of nombres) {
        await mostrarEquipo(buscar, equipo);
        const columnas = () => buscar().querySelectorAll('[class*="ChildMarketColumns"]');
        for (let i = 0; i < columnas().length; i += 1) {
          let fila = columnas()[i];
          for (let k = 0; k < 4 && !/[A-Za-z]{3}/.test(fila.innerText); k += 1) fila = fila.parentElement;
          const jugador = fila.innerText.split('\n')[0].trim();
          if (jugador !== 'línea') salida[clave][jugador] = `${equipo}#${await leerEscalera(() => columnas()[i])}`;
        }
      }
    }
    return salida;
  }

  const estado = { log: [], partidos: {}, listo: false };

  async function empezar(dia) {
    const filas = () => [...raiz().querySelectorAll('[class*="EventBoxRoot-sc"]')].filter((r) => r.innerText.includes(dia));
    const total = (await hasta(() => (filas().length ? filas() : null)))?.length ?? 0;
    for (let i = 0; i < total; i += 1) {
      for (let intento = 0; intento < 4 && (evento() || filas().length < total); intento += 1) {
        hoja('NBA')?.click();
        await hasta(() => !evento() && filas().length >= total, 8000);
      }
      const fila = filas()[i];
      if (!fila) { estado.log.push(`${i}: no se pudo volver a la lista`); continue; }
      await espera(700);
      const nombres = equipos(fila).map((e) => e.innerText.trim());
      equipos(fila)[0].click();
      const id = await hasta(evento);
      estado.partidos[id] = { teams: nombres, fijas: await leerFijas(nombres), escaleras: await leerEscaleras(nombres) };
      estado.log.push(`${i}: ${nombres.join(' @ ')}`);
    }
    estado.listo = true;
  }

  window.leerJugadores = { empezar, estado, volcar: () => `@@INI@@${JSON.stringify(estado.partidos)}@@FIN@@` };
})();
