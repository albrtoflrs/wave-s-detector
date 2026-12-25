import { act, api, bandName, duration, fill, h, icon, num, pct, prefs, setPref, sheet } from '../util.js';
import { on, setState, store } from '../store.js';
import { sparkline } from '../charts.js';
import { nameOf } from '../names.js';
import { scene } from '../shared.js';
import { emptyButton, missedSheet } from '../daily.js';
import { go } from '../app.js';

const VIEWS = { iso: 'Isométrica', superior: 'Superior', lateral: 'Lateral', plano: 'Plano 2D' };
const LEVELS = ['Sin datos', 'Señal real', 'Perturbaciones', 'Movimiento validado', 'Zona validada', 'Localización aproximada'];

export default function monitor(root) {
  const view = scene();
  const stage = h('div.escenario');
  const pill = h('div.pastilla', { 'aria-live': 'polite' });
  const badge = h('button.nivel', { onclick: explain });
  const note = h('p.nota-escena', { hidden: true });
  const tiles = h('div.fichas.compactas');
  const trace = h('div.traza');
  const buttons = h('div.fila.controles');
  const events = h('div.eventos');
  const learning = h('div.fila.aprende', { hidden: true });
  const tool = (name, label, fn) => h('button.icono', { onclick: fn, 'aria-label': label, title: label }, icon(name, 20));

  const panel = h('section.bandeja', {}, tiles, trace, buttons, learning, events);
  fill(stage, h('div.superior', {}, pill, badge), h('div.herramientas', {}, tool('camara', 'Vistas', cameraSheet), tool('capas', 'Capas y efectos', layerSheet),
    tool('centrar', 'Centrar cámara', () => view.center()), tool('pantalla', 'Pantalla completa', immersive)), note);
  fill(root, stage, panel);
  view.setEdit(null);
  view.setMarker();
  view.mount(stage);
  view.setRoom(store.room, true);
  if (prefs.calor) loadHeat();

  function immersive() {
    const full = document.body.classList.toggle('inmersivo');
    // El iPhone no permite pantalla completa real en Safari: ahí se oculta la interfaz.
    if (full) document.documentElement.requestFullscreen?.().catch(() => {});
    else if (document.fullscreenElement) document.exitFullscreen();
  }

  function cameraSheet() {
    const dialog = sheet('Vistas', h('div.rejilla', {}, Object.entries(VIEWS).map(([id, name]) => h('button.boton', {
      'aria-pressed': view.view === id, onclick: () => { view.setView(id); dialog.close(); } }, name)),
    h('button.boton', { onclick: () => { view.setView('iso'); dialog.close(); } }, 'Restaurar cámara')));
    dialog.panel.append(h('p.nota', {}, 'Vista libre: un dedo gira, dos dedos acercan y desplazan.'));
  }

  async function loadHeat() {
    view.setCoverage(await api(`survey?cell=${prefs.calorCelda}`).catch(() => null));
  }

  function layerSheet() {
    const toggle = (key, label) => h('label.interruptor', {}, label, h('input', { type: 'checkbox', checked: prefs[key], onchange: (e) => {
      setPref(key, e.target.checked);
      if (key === 'calor' && e.target.checked) loadHeat();
      view.applyPrefs();
    } }));
    const slider = (key, label, max = 1) => h('label.deslizador', {}, h('span', {}, label), h('input', { type: 'range', min: 0, max, step: 0.05, value: String(prefs[key]), oninput: (e) => { setPref(key, Number(e.target.value)); view.applyPrefs(); } }));
    sheet('Capas y efectos', [
      h('div.dos', {}, toggle('ondas', 'Ondas ilustrativas'), toggle('fresnel', 'Zona sensible del enlace'), toggle('zonas', 'Zonas'), toggle('etiquetas', 'Etiquetas'),
        toggle('cuadricula', 'Cuadrícula de 50 cm'), toggle('paredes', 'Paredes'), toggle('techo', 'Techo'), toggle('calor', 'Mapa de cobertura')),
      slider('opacidad', 'Opacidad'), slider('brillo', 'Brillo'), slider('velocidad', 'Velocidad visual', 2), slider('particulas', 'Partículas'),
      h('label.campo', {}, 'Calidad gráfica', h('select', { onchange: (e) => { setPref('calidad', e.target.value); view.applyPrefs(); } },
        [['auto', 'Automática'], ['0', 'Baja'], ['1', 'Media'], ['2', 'Alta']].map(([v, t]) => h('option', { value: v, selected: prefs.calidad === v }, t)))),
      h('p.nota', {}, `Las ondas son una representación de cómo se propaga la señal. El Xiaomi solo mide un valor: la intensidad en su posición. ${num(view.frames.fps)} fotogramas por segundo.`)]);
  }

  function explain() {
    const s = store.state;
    sheet('Qué se está mostrando', [
      h('p', {}, h('strong', {}, s.title), '. ', s.meaning), s.note ? h('p.suave', {}, s.note) : null,
      h('ol.niveles', {}, LEVELS.map((name, i) => h('li', { 'data-activo': i === s.level, 'data-permitido': i <= s.allowed_level }, h('b', {}, i), name, i <= s.allowed_level ? null : h('small', {}, 'bloqueado')))),
      h('p.nota', {}, 'Los niveles 6 a 8 (trayectorias, varias personas y cuerpo) no se pueden activar: un solo valor de intensidad no contiene esa información.')]);
  }

  const command = (action, label, name, kind = '') => h(`button.boton${kind}`, { onclick: act(async () => {
    setState(await api('control', { action }));
    drawTrace();
  }) }, icon(name, 18), label);

  let mode = null, asked = null;
  function draw() {
    const s = store.state;
    if (!s) return;
    view.update(s);
    pill.dataset.estado = s.state;
    fill(pill, h('i'), h('div', {}, h('strong', {}, s.state === 'zona_estimada' ? `Actividad en: ${nameOf(s.zone, store.room)}` : s.title),
      h('small', {}, s.zone_p ? `Confianza del modelo: ${pct(s.zone_p)}` : s.meaning)));
    fill(badge, `Nivel ${s.level}`, icon('info', 14));
    note.hidden = !s.note && s.level < 5;
    note.textContent = s.level >= 5 ? 'Figura ilustrativa: la persona puede estar en cualquier punto de la zona iluminada.' : s.note || '';
    const rx = s.acquisition.receivers.xiaomi, last = rx?.last, refresh = rx?.refresh.period_s;
    const tile = (label, value) => h('div.ficha', {}, h('small', {}, label), h('strong', {}, value));
    fill(tiles, tile('Intensidad', last?.connected ? `${last.rssi} dBm` : '–'), tile('Variación', s.score !== null ? `${num(s.score, 2)}×` : s.calibrated === false ? 'Sin calibrar' : '–'),
      tile('Refresco real', refresh ? `${num(refresh, 1)} s` : '–'), tile('Sesión', duration(s.session_s)));
    if (s.acquisition.problem || rx?.error) { note.hidden = false; note.textContent = rx?.error || s.acquisition.problem; }
    const now = `${s.mode}${s.acquisition.paused}`;
    if (now !== mode) {
      mode = now;
      fill(buttons, s.mode === 'detect' ? [s.acquisition.paused ? command('reanudar', 'Reanudar', 'iniciar') : command('pausar', 'Pausar', 'pausar'), command('detener', 'Detener', 'detener', '.peligro')]
        : s.mode === 'off' ? command('iniciar', 'Iniciar detección', 'iniciar', '.principal') : h('p.suave', {}, 'Hay una grabación en curso en Calibrar.'));
    }
    learning.hidden = !s.learning;
    if (s.learning && asked !== `${s.pending}${s.empty}`) {
      asked = `${s.pending}${s.empty}`;
      fill(learning, h('button.boton.mini', { onclick: missedSheet }, 'No avisó'), emptyButton(s), s.pending ? h('button.boton.mini.principal', { onclick: () => go('calibrar') }, `Responder (${s.pending})`) : null);
    }
    fill(events, s.events.slice(0, s.learning ? 1 : 3).map((e) => h('div.evento', { 'data-estado': e.state }, h('i'), h('span', {}, e.zone ? `${e.title}: ${nameOf(e.zone, store.room)}` : e.title), h('time', {}, duration(e.t)))));
  }

  const drawTrace = () => fill(trace, sparkline(store.samples, trace.clientWidth || 320, 46), h('small', {}, 'Intensidad medida, último minuto', store.state?.acquisition.receivers.xiaomi?.last?.band ? `, ${bandName(store.state.acquisition.receivers.xiaomi.last.band)}` : ''));
  const off = [on('estado', draw), on('muestra', drawTrace), on('habitacion', (room) => view.setRoom(room, true))];
  draw();
  drawTrace();
  return () => { off.forEach((fn) => fn()); view.unmount(); document.body.classList.remove('inmersivo'); };
}
