import assert from 'node:assert/strict';
import { test } from 'node:test';

const PANEL = '<html><head><title>x</title></head><body><script id="d" type="application/json">{"a":"$&"}</script></body>\n</html>\n';
const responde = (cuerpo, status = 200) => { globalThis.fetch = async () => new Response(cuerpo, { status }); };
console.error = () => {};
const { GET } = await import('./api/index.js');

test('sin panel previo avisa y no guarda el fallo en cache', async () => {
  responde('', 500);
  const r = await GET();
  assert.equal(r.status, 503);
  assert.equal(r.headers.get('cache-control'), 'no-store');
});

test('sirve el panel como pagina, con los datos intactos', async () => {
  responde(PANEL);
  const r = await GET();
  const html = await r.text();
  assert.equal(r.status, 200);
  assert.match(r.headers.get('content-type'), /text\/html/);
  assert.ok(html.includes('{"a":"$&"}') && html.includes('manifest.webmanifest') && html.includes('visibilitychange'));
});

test('si GitHub falla o llega cortado sigue con el ultimo bueno', async () => {
  for (const malo of [() => responde('', 404), () => responde(PANEL.slice(0, -12)), () => { globalThis.fetch = async () => { throw new Error('red'); }; }]) {
    malo();
    const r = await GET();
    assert.equal(r.status, 200);
    assert.ok((await r.text()).includes('{"a":"$&"}'));
  }
});
