import { act, api, bandName, fill, h, num, pct, prefs, setPref, toast } from '../util.js';
import { on, store } from '../store.js';
import { bars, lineChart } from '../charts.js';
import { scene } from '../shared.js';

export default function lab(root) {
  let tab = 'signal', receiver = 'xiaomi', filter = 'mediana', seconds = 120, timer = null, by = 'band', at = null;
  const body = h('div');
  const tabs = h('div.pestanas', { role: 'tablist' }, [['signal', 'Señal'], ['compare', 'Comparar'], ['survey', 'Cobertura']].map(([id, name]) =>
    h('button', { role: 'tab', 'data-id': id, onclick: () => { tab = id; draw(); } }, name)));
  fill(root, h('header.titulo', {}, h('h1', {}, 'Laboratorio'), h('p', {}, 'Mediciones reales y qué se puede concluir de ellas.')), tabs, body);
  const view = scene();
  const report = (e) => toast(e.message, 'error');

  async function signal() {
    const d = await api(`lab?rx=${encodeURIComponent(receiver)}&s=${seconds}`);
    if (tab !== 'signal' || body.querySelector('details[open], .globo:not([hidden])')) return;
    if (!d.ready) return fill(body, h('p.vacio', {}, store.state?.mode === 'off' ? 'Inicia la detección en el monitor para ver la señal en directo.' : 'Reuniendo las primeras mediciones…'));
    const receivers = Object.keys(store.state?.acquisition.receivers || { xiaomi: 1 });
    const chosen = d.filters.find((f) => f.id === filter), raw = d.filters[0], zip = (v) => v.map((y, i) => [d.t[i], y]);
    const select = (value, options, set, name) => h('select', { 'aria-label': name, onchange: (e) => { set(e.target.value); signal().catch(report); } }, options.map(([v, t]) => h('option', { value: v, selected: String(v) === String(value) }, t)));
    const tile = (label, value, about) => h('div.ficha', { title: about }, h('small', {}, label), h('strong', {}, value));
    const s = d.stats, r = d.summary.refresh;
    fill(body, h('div.fila.filtros', {}, select(seconds, [[60, '1 minuto'], [120, '2 minutos'], [600, '10 minutos']], (v) => { seconds = Number(v); }, 'Periodo'),
      select(filter, d.filters.slice(1).map((f) => [f.id, f.label]), (v) => { filter = v; }, 'Filtro'),
      receivers.length > 1 ? select(receiver, receivers.map((x) => [x, x]), (v) => { receiver = v; }, 'Receptor') : null),
    h('section.panel', {}, h('h2', {}, 'Intensidad (dBm)'), lineChart({ series: [{ name: 'Medida', points: zip(raw.values) }, { name: chosen.label, points: zip(chosen.values) }], unit: 'dBm', digits: 1 })),
    h('section.panel', {}, h('h2', {}, 'Ritmo de la señal'), h('div.fichas', {}, tile('Consultas', r.poll_s ? `${num(1 / r.poll_s, 1)} por s` : '–'), tile('Cambio real', r.period_s ? `cada ${num(r.period_s, 1)} s` : 'Sin medir'), tile('Repetidas', pct(r.repeat_ratio)), tile('Válidas', pct(d.summary.usable_ratio))),
      h('p.nota', {}, 'Consultar más a menudo no da más información: Android repite el último valor hasta que lo actualiza.')),
    h('section.panel', {}, h('h2', {}, 'Variación (desviación móvil, dB)'), lineChart({ series: [{ name: 'Desviación', points: zip(d.rolling) }], unit: 'dB', digits: 1, min: 0, height: 130 }),
      h('div.fichas', {}, tile('Media', `${num(s.mean, 1)} dBm`), tile('Desviación', `${num(s.std, 2)} dB`), tile('MAD', num(s.mad, 1)), tile('Rango', `${num(s.range)} dB`), tile('Entropía', `${num(s.entropy, 2)} bits`), tile('CUSUM', num(s.cusum, 1)))),
    h('section.panel', {}, h('h2', {}, 'Salto residual según el filtro (dB)'), bars(d.filters.map((f) => ({ label: f.label, value: f.jitter })), { max: Math.max(0.1, ...d.filters.map((f) => f.jitter)) }),
      h('p.nota', {}, 'Menos salto no siempre es mejor: un filtro fuerte también borra el movimiento.')),
    h('section.panel', {}, h('h2', {}, 'Velocidad del enlace (Mbps)'), lineChart({ series: [{ name: 'Enlace', points: zip(d.link) }], unit: 'Mbps', height: 120 })),
    d.rtt.some((v) => v !== null) ? h('section.panel', {}, h('h2', {}, 'Latencia con el router (ms)'), lineChart({ series: [{ name: 'Latencia', points: zip(d.rtt) }], unit: 'ms', digits: 1, min: 0, height: 120 })) : null,
    h('section.panel', {}, h('h2', {}, 'Análisis espectral'), h('p.suave', {}, d.spectral.reason), d.spectral.bins ? lineChart({ series: [{ name: 'Amplitud', points: d.spectral.bins }], unit: 'dB', digits: 2, min: 0, xLabel: (x) => `${num(x, 1)} Hz`, xName: 'Frecuencia' }) : null));
  }

  async function compare() {
    const d = await api(`compare?by=${by}`);
    if (tab !== 'compare') return;
    const names = { band: 'Bandas', position: 'Posiciones', profile: 'Perfiles' };
    fill(body, h('div.pestanas.secundarias', {}, Object.entries(names).map(([id, name]) => h('button', { 'aria-selected': by === id, onclick: () => { by = id; compare().catch(report); } }, name))),
      h('section.panel', {}, h('h2', {}, 'Conclusión'), h('p', {}, d.verdict), h('p.nota', {}, by === 'band' ? 'Para comparar, repite las mismas grabaciones con el Xiaomi conectado a cada banda.' : 'Crea un perfil por cada sitio del Xiaomi en Configuración y repite las mismas grabaciones.')),
      d.rows.map((r) => h('section.panel', {}, h('h2', {}, r.name), bars([{ label: 'Separación', value: r.auc }], { reference: 0.5 }),
        h('div.fichas', {}, [['Ruido en reposo', `${num(r.noise, 2)} dB`], ['Al moverse', `${num(r.response, 2)} dB`], ['Nivel medio', `${num(r.level, 1)} dBm`], ['Refresco', r.refresh_s ? `${num(r.refresh_s, 1)} s` : '–']].map(([a, b]) => h('div.ficha', {}, h('small', {}, a), h('strong', {}, b)))),
        h('p.nota', {}, `${r.n_still} grabaciones en reposo y ${r.n_moving} con movimiento${r.enough ? '' : '. Muestra insuficiente'}.`))));
  }

  async function survey() {
    const stage = h('div.escenario.medio');
    const info = h('p.suave');
    const button = h('button.boton.principal', { disabled: true, onclick: act(async () => {
      const p = await api('survey', { x: at.x, y: at.y, z: at.z, cell: prefs.calorCelda });
      toast(`Punto guardado: ${num(p.rssi, 1)} dBm.`, 'ok');
      await refresh();
    }) }, 'Medir aquí');
    const height = h('select', { 'aria-label': 'Altura del teléfono' }, [[0.4, 'Altura 0,4 m'], [1, 'Altura 1 m'], [1.6, 'Altura 1,6 m']].map(([v, t]) => h('option', { value: v, selected: v === 1 }, t)));
    const pick = (key, options, name) => h('select', { 'aria-label': name, onchange: (e) => { setPref(key, key === 'calorCelda' ? Number(e.target.value) : e.target.value); refresh().catch(report); } }, options.map(([v, t]) => h('option', { value: v, selected: prefs[key] === v }, t)));
    fill(body, h('p.suave', {}, 'Con la detección iniciada, lleva el Xiaomi a un punto, tócalo en el plano, espera 12 segundos quieto y pulsa «Medir aquí». Sirve para elegir dónde dejarlo, no para localizar personas.'),
      h('div.fila.filtros', {}, pick('calorCampo', [['rssi', 'Intensidad'], ['noise', 'Ruido']], 'Mapa'), pick('calorCelda', [[0.5, 'Cuadros 0,50 m'], [0.75, 'Cuadros 0,75 m'], [1, 'Cuadros 1 m']], 'Cuadrícula'), height), stage, info, h('div.fila', {}, button,
        h('button.boton.plano', { onclick: act(async () => { await api('survey', undefined, 'DELETE'); await refresh(); }) }, 'Vaciar mapa')));
    const refresh = async () => {
      const map = await api(`survey?cell=${prefs.calorCelda}`);
      view.setCoverage(map);
      info.textContent = `${map.measured} de ${map.total} cuadros medidos. Con borde blanco: medido. Pequeño y tenue: interpolado. ${prefs.calorCampo === 'rssi' ? 'Más claro, más señal.' : 'Más claro, más ruido.'}`;
    };
    previousHeat = prefs.calor;
    prefs.calor = true;
    view.setEdit({ point: (x, y) => {
      if (x < 0 || y < 0 || x > store.room.width || y > store.room.length) return;
      at = { x: Number(x.toFixed(2)), y: Number(y.toFixed(2)), z: Number(height.value) };
      view.setMarker(x, y);
      button.disabled = false;
    } });
    height.onchange = () => { if (at) at.z = Number(height.value); };
    view.mount(stage);
    view.setRoom(store.room, true);
    view.setView('plano', true);
    await refresh();
  }

  let previousHeat = null;
  function leaveSurvey() {
    if (previousHeat === null) return;
    prefs.calor = previousHeat;
    previousHeat = null;
    at = null;
    view.setMarker();
    view.setEdit(null);
    view.unmount();
    view.setView('iso', true);
  }

  function draw() {
    clearInterval(timer);
    leaveSurvey();
    tabs.querySelectorAll('button').forEach((b) => b.setAttribute('aria-selected', b.dataset.id === tab));
    body.replaceChildren();
    ({ signal, compare, survey })[tab]().catch(report);
    if (tab === 'signal') timer = setInterval(() => signal().catch(() => {}), 3000);
  }

  const off = on('conexion', (ok) => { if (ok && tab === 'signal') signal().catch(() => {}); });
  draw();
  return () => { clearInterval(timer); leaveSurvey(); off(); };
}
