import { act, api, bandName, fill, h, icon, num, toast, truthTag } from '../util.js';
import { on, setState, store } from '../store.js';
import { go } from '../app.js';

const MARK = { ok: ['ok', 'bien'], aviso: ['aviso', 'experimental'], fallo: ['cerrar', 'mal'], info: ['info', 'neutro'] };

export default function home(root) {
  const status = h('div.estado-grande');
  const tiles = h('div.fichas');
  const main = h('button.boton.principal.grande');
  const steps = h('section.panel', { hidden: true });
  const diag = h('section.panel');
  const caps = h('section.panel');
  const off = [];
  let calibration = null, report = null;

  const drawState = () => {
    const s = store.state;
    if (!s) return;
    const primary = s.acquisition.receivers.xiaomi, last = primary?.last;
    fill(status, h('span.punto', { 'data-estado': s.state }), h('div', {}, h('strong', {}, s.title), h('p', {}, s.meaning)));
    const tile = (label, value, tone) => h('div.ficha', { 'data-tono': tone }, h('small', {}, label), h('strong', {}, value));
    fill(tiles,
      tile('Xiaomi', s.battery ? `${s.battery.percent} %, ${num(s.battery.temp_c)} °C` : 'Conectado', 'bien'),
      tile('Router', last?.connected ? `${last.rssi} dBm` : s.mode === 'off' ? 'Sin leer' : 'Sin señal', last?.connected ? 'bien' : 'neutro'),
      tile('Banda', bandName(last?.band)),
      tile('Perfil', calibration?.profile.name || '–'));
    const active = s.mode === 'detect';
    main.dataset.accion = active ? 'monitor' : 'iniciar';
    main.classList.toggle('activo', active);
    fill(main, icon(active ? 'monitor' : 'iniciar'), active ? 'Ver monitor en directo' : 'Iniciar detección');
    main.disabled = s.mode === 'record' || Boolean(s.job?.running);
  };

  const drawSteps = () => {
    const recs = calibration.recordings.filter((r) => r.status === 'valida');
    const list = [
      ['Diagnóstico del Xiaomi', Boolean(report), 'Comprueba qué mide de verdad tu móvil.', null],
      ['Ajustar la habitación', !store.room.provisional, 'Medidas, puerta 2 y posición de los dispositivos.', 'editor'],
      ['Grabar la habitación vacía', Boolean(calibration.profile.baseline), 'Dos minutos fuera. Sin esto no hay detección.', 'calibrar'],
      ['Primeras repeticiones', recs.filter((r) => r.labels.movimiento === 'movimiento' && r.purpose === 'entrenar').length >= 5, 'Al menos 5 grabaciones caminando.', 'calibrar'],
      ['Prueba ciega superada', calibration.gates.movimiento.passed, 'Lo único que valida el movimiento.', 'calibrar'],
    ];
    const next = list.findIndex((s) => !s[1]);
    steps.hidden = next === -1;
    fill(steps, h('h2', {}, 'Puesta en marcha'), h('ol.pasos', {}, list.map(([title, done, about, view], i) => h('li', { 'data-hecho': done, 'data-siguiente': i === next },
      h('button', { onclick: () => (view ? go(view) : diag.scrollIntoView({ behavior: 'smooth' })) },
        h('span.marca', {}, done ? icon('ok', 15) : i + 1), h('span', {}, h('strong', {}, title), h('small', {}, about)))))));
  };

  const drawDiag = () => {
    const job = store.state?.job;
    const running = job?.running && job.name === 'Diagnóstico';
    const button = h('button.boton', { disabled: store.state?.mode !== 'off' || job?.running, onclick: act(async () => { await api('diagnostics', {}); toast('Camina cerca del Xiaomi durante la prueba.'); }) },
      icon('diagnostico', 18), report ? 'Repetir diagnóstico' : 'Hacer diagnóstico');
    fill(diag, h('h2', {}, 'Diagnóstico'), running ? h('div.progreso', {}, h('i', { style: `width:${job.progress * 100}%` }), h('span', {}, job.message)) : null,
      report ? h('ul.comprobaciones', {}, report.checks.map((c) => h('li', { 'data-tono': MARK[c.status][1] }, icon(MARK[c.status][0], 17),
        h('div', {}, h('strong', {}, c.title), h('p', {}, c.detail), c.fix ? h('p.arreglo', {}, c.fix) : null)))) : h('p.suave', {}, 'Dura 45 segundos. Mide la señal real y comprueba cada cuánto la actualiza Android.'), button);
  };

  const load = async () => {
    const [c, d, k] = await Promise.all([api('calibration'), api('diagnostics'), api('capabilities')]);
    calibration = c; report = d.report;
    drawState(); drawSteps(); drawDiag();
    fill(caps, h('h2', {}, 'Qué puede hacer hoy'), h('ul.capacidades', {}, k.capabilities.map((x) => h('li', {}, h('div', {}, h('strong', {}, x.name), h('p', {}, x.why)), truthTag(x.status)))));
  };

  main.addEventListener('click', act(async () => {
    if (main.dataset.accion === 'iniciar') setState(await api('control', { action: 'iniciar' }));
    go('monitor');
  }));
  fill(root, h('header.marca-inicio', {}, h('img', { src: 'icons/icon.svg', alt: '', width: 46, height: 46 }), h('div', {}, h('h1', {}, 'WaveVision ', h('span', {}, '3D')), h('p', {}, 'Detección experimental con tu propia WiFi'))),
    h('section.panel.principal-inicio', {}, status, tiles, main), steps, diag, caps);
  drawState();
  load().catch((e) => toast(e.message, 'error'));
  let running = false;
  off.push(on('estado', () => {
    drawState();
    const now = Boolean(store.state.job?.running);
    if (now || running) drawDiag();
    running = now;
  }));
  off.push(on('trabajo', (job) => { if (job.error) toast(job.error, 'error'); load().catch(() => {}); }));
  return () => off.forEach((fn) => fn());
}
