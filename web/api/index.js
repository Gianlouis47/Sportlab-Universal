const PANEL = 'https://raw.githubusercontent.com/Gianlouis47/Sportlab-Universal/panel/panel.html';
const ESPERA_MS = 8000;

const SEGURIDAD = {
  'Content-Type': 'text/html; charset=utf-8',
  'Content-Security-Policy':
    "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src 'self' data:; manifest-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
  'X-Content-Type-Options': 'nosniff',
  'X-Robots-Tag': 'noindex',
  'Referrer-Policy': 'no-referrer',
};

const CABECERA = `<link rel="icon" href="/icono.png"><link rel="apple-touch-icon" href="/icono.png"><link rel="manifest" crossorigin="use-credentials" href="/manifest.webmanifest">
</head>`;

// Al volver a la pestaña despues de un rato se traen los datos nuevos; mientras se lee, la pagina no se mueve.
const REFRESCO = `<script>
{let salida=0;document.addEventListener('visibilitychange',()=>{if(document.hidden)salida=Date.now();else if(salida&&Date.now()-salida>9e5&&navigator.onLine)location.reload()})}
</script>
</body>`;

const AVISO = `<!DOCTYPE html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="refresh" content="60"><title>SportLab</title>
<style>:root{color-scheme:light dark}body{font:16px/1.5 system-ui,sans-serif;max-width:32rem;margin:20vh auto;padding:0 16px}</style></head>
<body><h1>No se pudo traer el análisis</h1><p>La página vuelve a intentarlo sola en un minuto.</p></body></html>`;

let ultimo = null;

async function traer() {
  const r = await fetch(PANEL, { signal: AbortSignal.timeout(ESPERA_MS) });
  if (!r.ok) throw new Error(`GitHub respondio ${r.status}`);
  const html = await r.text();
  if (!html.includes('<script id="d" type="application/json">{') || !html.trimEnd().endsWith('</html>')) throw new Error('El panel llego incompleto');
  return html.replace('</head>', () => CABECERA).replace(/<\/body>(?=\s*<\/html>\s*$)/, () => REFRESCO);
}

export async function GET() {
  try {
    ultimo = await traer();
  } catch (error) {
    console.error(error);
    if (!ultimo) return new Response(AVISO, { status: 503, headers: { ...SEGURIDAD, 'Cache-Control': 'no-store' } });
  }
  return new Response(ultimo, {
    headers: { ...SEGURIDAD, 'Cache-Control': 'public, max-age=0, s-maxage=300, stale-while-revalidate=86400' },
  });
}
