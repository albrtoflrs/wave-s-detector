import { act, api, confirmar, date, duration, fill, h, icon, num, sheet, toast } from '../util.js';
import { lineChart } from '../charts.js';
import { nameOf } from '../names.js';
import { store } from '../store.js';

export default function history(root) {
  const body = h('div');
  fill(root, h('header.titulo', {}, h('h1', {}, 'Historial'), h('p', {}, 'Solo existe si tú lo activas.')), body);

  async function load() {
    const { sessions, saving } = await api('sessions');
    const toggle = h('label.interruptor', {}, 'Guardar las próximas sesiones', h('input', { type: 'checkbox', checked: saving, onchange: act(async (e) => { await api('config', { save_history: e.target.checked }); }) }));
    fill(body, h('section.panel', {}, toggle, h('p.nota', {}, 'Se guardan en el Xiaomi las mediciones de señal y los eventos, hasta 4 horas por sesión.')),
      sessions.length ? h('ul.lista.panel', {}, sessions.map((s) => h('li', {}, h('button.info-grabacion', { onclick: act(() => open(s.id)) }, h('strong', {}, date(s.started)), h('small', {}, `${duration(s.ended - s.started)}, ${s.summary.events.length} eventos, ${s.summary.samples} lecturas`)),
        h('button.icono', { 'aria-label': 'Borrar sesión', onclick: act(async () => { if (await confirmar('Borrar sesión', 'Se eliminará del Xiaomi.', 'Borrar', true)) { await api(`sessions/${s.id}`, undefined, 'DELETE'); await load(); } }) }, icon('borrar', 18))))) : h('p.vacio', {}, 'No hay sesiones guardadas.'));
  }

  async function open(id) {
    const s = await api(`sessions/${id}`);
    const rows = s.samples.filter((x) => x.rx === 'xiaomi'), total = rows.length ? rows[rows.length - 1].t : 0;
    const chart = h('div'), clock = h('strong', {}, duration(0)), events = h('div.eventos');
    let at = total, timer = null;
    const slider = h('input', { type: 'range', min: 0, max: Math.max(1, Math.round(total)), step: 1, value: String(Math.round(total)), 'aria-label': 'Momento', oninput: () => { at = Number(slider.value); draw(); } });
    const draw = () => {
      const from = Math.max(0, at - 180);
      fill(chart, lineChart({ series: [{ name: 'RSSI', points: rows.filter((r) => r.t >= from && r.t <= at).map((r) => [r.t, r.ok ? r.rssi : null]) }], unit: 'dBm', xLabel: duration }));
      clock.textContent = duration(at);
      fill(events, s.summary.events.filter((e) => e.t <= at).slice(-6).reverse().map((e) => h('div.evento', { 'data-estado': e.state }, h('i'), h('span', {}, e.zone ? `${e.title}: ${nameOf(e.zone, store.room)}` : e.title), h('time', {}, duration(e.t)))));
    };
    const play = h('button.boton.mini', { onclick: () => {
      if (timer) { clearInterval(timer); timer = null; fill(play, icon('iniciar', 16), 'Reproducir'); return; }
      if (at >= total) at = 0;
      fill(play, icon('pausar', 16), 'Parar');
      timer = setInterval(() => { at = Math.min(total, at + 2.5); slider.value = String(at); draw(); if (at >= total) play.click(); }, 250);
    } }, icon('iniciar', 16), 'Reproducir');
    sheet('Mediciones registradas', [h('p.nota', {}, `Grabada el ${date(s.started)}. Reproducción a 10×. No es una detección en directo.`), chart, slider, h('div.fila', {}, play, clock),
      h('div.fichas', {}, h('div.ficha', {}, h('small', {}, 'Media'), h('strong', {}, `${num(s.summary.rssi_mean, 1)} dBm`)), h('div.ficha', {}, h('small', {}, 'Desviación'), h('strong', {}, `${num(s.summary.rssi_std, 2)} dB`))), events], { onClose: () => clearInterval(timer) });
    draw();
  }

  load().catch((e) => toast(e.message, 'error'));
}
