import { act, api, bandName, confirmar, date, duration, fill, h, icon, num, pct, sheet, toast } from '../util.js';
import { on, store } from '../store.js';
import { bars, confusion, lineChart } from '../charts.js';
import { featureName, nameOf } from '../names.js';
import { emptyButton, pendingList, summary, toggleLearning } from '../daily.js';
import { go } from '../app.js';

let audio = null;
const beep = (freq, ms) => {
  if (!audio) return;
  const osc = audio.createOscillator(), gain = audio.createGain();
  osc.frequency.value = freq;
  gain.gain.setValueAtTime(0.25, audio.currentTime);
  gain.gain.exponentialRampToValueAtTime(0.001, audio.currentTime + ms / 1000);
  osc.connect(gain).connect(audio.destination);
  osc.start();
  osc.stop(audio.currentTime + ms / 1000);
};
// iOS solo permite sonido si se activa dentro de una pulsación.
const unlockAudio = () => { audio ||= new (window.AudioContext || window.webkitAudioContext)(); audio.resume(); };

const speak = (text) => {
  if (!window.speechSynthesis) return;
  window.speechSynthesis.cancel();
  const phrase = new SpeechSynthesisUtterance(text);
  phrase.lang = 'es-ES';
  window.speechSynthesis.speak(phrase);
};

export default function calibrate(root) {
  let data = null, learn = null, seen = null, tab = 'daily', overlay = null, lastTick = null, spoken = null, auto = false;
  const body = h('div');
  const tabs = h('div.pestanas', { role: 'tablist' }, [['daily', 'Diario'], ['pilot', 'Ejercicios'], ['train', 'Entrenar'], ['blind', 'Prueba'], ['data', 'Datos']].map(([id, name]) =>
    h('button', { role: 'tab', 'data-id': id, onclick: () => { tab = id; draw(); } }, name)));
  fill(root, h('header.titulo', {}, h('h1', {}, 'Calibración'), h('p', {}, 'Enseña al sistema cómo se comporta tu habitación.')), tabs, body);

  const label = (id) => nameOf(id, store.room);
  const task = (id) => data.tasks.find((t) => t.id === id);
  const count = (exercise) => data.recordings.filter((r) => r.exercise === exercise && r.status === 'valida' && r.purpose === 'entrenar').length;

  const record = (exercise) => act(async () => {
    unlockAudio();
    let consent = false;
    if (exercise.consent) {
      consent = await confirmar('Consentimiento', 'Confirma que todas las personas que participan saben qué se mide y están de acuerdo.', 'Todas están de acuerdo');
      if (!consent) return;
    }
    await api('calibration/record', { exercise: exercise.id, consent });
  });

  // Encadena lo que falta. La voz y los pitidos permiten hacerlo sin mirar la pantalla.
  const autoPanel = (purpose, text) => {
    const missing = data.missing[purpose], total = missing.reposo + missing.movimiento;
    const minutes = Math.ceil((missing.reposo * (purpose === 'prueba' ? 65 : 80) + missing.movimiento * (purpose === 'prueba' ? 57 : 42)) / 60);
    const ready = purpose === 'entrenar' || data.profile.baseline;
    return h('section.panel.principal-inicio', {}, h('h2', {}, 'Modo automático'), h('p.suave', {}, text),
      h('p', {}, total ? `Faltan ${total} grabaciones, unos ${minutes} minutos.` : 'No falta ninguna grabación.'),
      h('button.boton.principal', { disabled: !ready || store.state?.job?.running, onclick: act(async () => { unlockAudio(); speak('Empezamos'); auto = true; await api('calibration/auto', { purpose }); }) },
        icon('iniciar', 18), total ? 'Empezar' : purpose === 'entrenar' ? 'Entrenar ya' : 'Evaluar ya'),
      h('p.nota', {}, 'Sube el volumen y evita que el iPhone se bloquee: Ajustes, Pantalla y brillo, Bloqueo automático.'));
  };

  const exerciseRow = (e) => h('li.ejercicio', {}, h('div', {}, h('strong', {}, e.title), h('p', {}, e.how),
    h('small', {}, `${duration(e.seconds)} de grabación`, e.countdown > 5 ? `, ${e.countdown} s para prepararte` : '')),
  h('div.contador', { 'data-listo': count(e.id) >= 5 }, h('b', {}, count(e.id)), h('button.icono.grabar', { onclick: record(e), 'aria-label': `Grabar: ${e.title}` }, icon('iniciar', 20))));

  function drawExercises() {
    const base = data.profile.baseline;
    const pilots = data.exercises.filter((e) => e.pilot);
    fill(body, h('section.panel', {}, h('h2', {}, 'Referencia de habitación vacía'), base
      ? h('p', {}, h('span.etiqueta.bien', {}, icon('ok', 13), 'Calibrada'), ` ${base.recordings} ${base.recordings === 1 ? 'grabación' : 'grabaciones'} en ${bandName(base.band)}. Ventana de ${num(base.window_s)} s.`)
      : h('p.suave', {}, 'Todavía no hay referencia. Empieza por «Habitación vacía (inicial)».')),
    autoPanel('entrenar', 'Una voz te dice cuándo salir y cuándo caminar. Al terminar, entrena solo.'),
    h('section.panel', {}, h('h2', {}, 'Prueba piloto'), h('p.suave', {}, 'Haz entre 5 y 10 repeticiones de cada una antes de seguir. Si no se aprecian diferencias, no merece la pena grabar cientos.'),
      h('ul.ejercicios', {}, pilots.map(exerciseRow))),
    Object.entries(data.modules).map(([id, name]) => {
      const list = data.exercises.filter((e) => e.module === id);
      return h('details.panel', {}, h('summary', {}, h('b', {}, id), name, h('small', {}, `${list.reduce((s, e) => s + count(e.id), 0)} grabaciones`)), h('ul.ejercicios', {}, list.map(exerciseRow)));
    }));
  }

  function drawDaily() {
    const running = store.state?.learning, base = data.profile.baseline;
    fill(body, h('section.panel.principal-inicio', {}, h('h2', {}, 'Aprender del día a día'),
      h('p.suave', {}, 'Déjalo encendido y haced vida normal. Cuando la señal cambie, guardará ese momento: entradas, salidas, puertas, sentarse, levantarse… Después tú le dices qué pasó con un toque. Si os vais todos, toca «La dejo vacía».'),
      learn.on ? h('p', {}, h(`span.etiqueta.${running ? 'bien' : 'experimental'}`, {}, icon(running ? 'ok' : 'aviso', 13), running ? 'Aprendiendo' : 'Activado, pero la detección está apagada')) : null,
      base ? null : h('p.nota', {}, 'Graba antes la habitación vacía en Ejercicios.'),
      h('div.fila', {}, learn.on && !running ? h('button.boton.principal', { onclick: act(async () => { await api('control', { action: 'iniciar' }); go('monitor'); }) }, 'Encender detección') : null,
        h(`button.boton${learn.on ? '' : '.principal'}`, { disabled: !base, onclick: act(async () => { if (await toggleLearning(!learn.on)) await load(); }) }, learn.on ? 'Desactivar' : 'Activar'), running ? emptyButton(learn, load) : null),
      h('p.nota', {}, 'Deja el Xiaomi enchufado. Puedes cerrar el iPhone. Se apaga solo a las 12 horas, y lo que no respondas se borra a las 48.')),
    h('section.panel', {}, h('h2', {}, `¿Qué pasó? ${learn.pending.length ? `(${learn.pending.length})` : ''}`), learn.pending.length ? pendingList(learn.pending, load) : h('p.suave', {}, 'No hay nada que responder.')),
    h('section.panel', {}, h('h2', {}, 'Cómo le va'), summary(learn),
      h('p.nota', {}, learn.fresh >= learn.train_every ? 'Hay material nuevo de sobra: ve a Entrenar.' : `Con ${learn.train_every - learn.fresh} respuestas más volverá a entrenarse solo.`)));
  }

  function drawTrain() {
    const job = store.state?.job;
    fill(body, job?.running ? h('section.panel', {}, h('h2', {}, job.name), h('div.progreso', {}, h('i', { style: `width:${job.progress * 100}%` }), h('span', {}, job.message))) : null,
      data.tasks.map((t) => {
        const counts = {};
        for (const r of data.recordings) if (r.status === 'valida' && r.purpose === 'entrenar' && r.labels[t.id]) counts[r.labels[t.id]] = (counts[r.labels[t.id]] || 0) + 1;
        const model = data.models.find((m) => m.task === t.id && m.active);
        const ready = Object.keys(counts).length >= 2 && Math.min(...Object.values(counts)) >= 5;
        return h('section.panel', {}, h('h2', {}, t.title), h('p.suave', {}, t.about),
          Object.keys(counts).length ? h('div.cuentas', {}, Object.entries(counts).map(([k, v]) => h('span', { 'data-listo': v >= 5 }, label(k), h('b', {}, v)))) : h('p.nota', {}, 'Sin ejemplos todavía.'),
          model ? h('button.resultado', { onclick: () => showReport(model) }, h('span', {}, h('small', {}, 'Modelo activo'), h('strong', {}, model.report.label)),
            h('span', {}, h('small', {}, 'Acierto equilibrado'), h('strong', {}, pct(model.report.score))), icon('flecha', 18)) : null,
          data.unused.includes(t.id) ? h('p.aviso-panel', {}, icon('aviso', 17), 'Este modelo no se está usando porque la ventana o el ritmo de la señal han cambiado. Vuelve a entrenarlo.') : null,
          h('div.fila', {}, h('button.boton', { disabled: !ready || job?.running, onclick: act(() => api('train', { task: t.id })) }, model ? 'Volver a entrenar' : 'Entrenar'),
            data.models.some((m) => m.task === t.id) ? h('button.boton.plano', { onclick: () => versions(t.id) }, 'Versiones') : null),
          ready ? null : h('p.nota', {}, 'Hacen falta 5 grabaciones de al menos dos categorías.'));
      }));
  }

  function showReport(model) {
    const r = model.report;
    sheet(task(model.task).title, [
      h('p.aviso-panel', {}, icon('aviso', 17), r.warning),
      h('h3', {}, 'Comparación de modelos'), bars(r.comparison.map((c) => ({ label: c.label, value: c.score, strong: c.kind === r.kind })), { format: pct, reference: r.chance }),
      h('h3', {}, 'Aciertos y errores por grabación'), confusion(r.cv, label),
      h('p.nota', {}, `${r.cv.n} grabaciones, ${r.folds} bloques. Intervalo de confianza del acierto: ${r.cv.accuracy.ci95.map((v) => pct(v)).join(' a ')}.`),
      r.by_day ? h('p', {}, 'Probando en un día distinto al del entrenamiento: ', h('strong', {}, pct(r.by_day.balanced_accuracy))) : h('p.nota', {}, 'Todas las grabaciones son del mismo día: no se sabe si funcionará otro día.'),
      r.merged && r.merged.some((g) => g.length > 1) ? h('p.aviso-panel', {}, icon('info', 17), 'Conviene fusionar: ', r.merged.map((g) => g.map(label).join(' + ')).join(' | ')) : null,
      h('h3', {}, '¿Se diferencian?'), h('ul.separa', {}, r.separability.map((p) => h('li', { 'data-si': p.separable }, icon(p.separable ? 'ok' : 'cerrar', 15), h('span', {}, `${label(p.a)} y ${label(p.b)}`),
        h('small', {}, `${featureName(p.feature)}: AUC ${num(p.auc, 2)}, q = ${num(p.q, 3)}`)))),
      h('h3', {}, 'Curva de aprendizaje'), r.curve.length > 1 ? lineChart({ series: [{ name: 'Acierto', points: r.curve.map((c) => [c.n, c.score * 100]), dots: true }], unit: '%', min: 0, max: 100, xLabel: (x) => `${num(x)} ej.`, xName: 'Ejemplos', reference: { value: r.chance * 100, name: 'azar' } }) : h('p.nota', {}, 'Hacen falta más grabaciones para dibujarla.'),
      h('h3', {}, 'Recomendaciones'), h('ul.consejos', {}, r.tips.map((t) => h('li', {}, t)))]);
  }

  function versions(id) {
    const list = data.models.filter((m) => m.task === id);
    const dialog = sheet('Versiones del modelo', h('ul.lista', {}, list.map((m) => h('li', {}, h('div', {}, h('strong', {}, `${m.report.label}, ${pct(m.report.score)}`), h('small', {}, `${date(m.created)}, ${m.report.cv.n} grabaciones`)),
      h('div.fila', {}, m.active ? h('span.etiqueta.bien', {}, 'Activo') : h('button.boton.mini', { onclick: act(async () => { await api(`models/${m.id}`, { active: true }); dialog.close(); await load(); }) }, 'Restaurar'),
        h('button.icono', { 'aria-label': 'Borrar versión', onclick: act(async () => { await api(`models/${m.id}`, undefined, 'DELETE'); dialog.close(); await load(); }) }, icon('borrar', 18)))))));
  }

  function drawBlind() {
    fill(body, h('section.panel', {}, h('h2', {}, 'Prueba ciega'), h('p.suave', {}, 'El sistema sortea qué hacer en cada ensayo. Esas grabaciones no se usan nunca para entrenar. Después se comprueba cuántas acierta: es la única medida que activa las funciones.')),
      autoPanel('prueba', 'Encadena los 20 ensayos de movimiento y, al terminar, los evalúa. Una voz te dice qué hacer en cada uno.'),
      Object.entries(data.blind).map(([id, options]) => {
        const gate = data.gates[id], last = data.evaluations.find((e) => e.task === id);
        const done = Object.fromEntries(Object.keys(options).map((k) => [k, data.recordings.filter((r) => r.purpose === 'prueba' && r.status === 'valida' && r.labels[id] === k).length]));
        const total = Object.values(done).reduce((a, b) => a + b, 0);
        const ready = data.profile.baseline && (id === 'movimiento' || data.models.some((m) => m.task === id && m.active));
        return h('section.panel', {}, h('h2', {}, task(id).title),
          h('p', {}, gate.passed ? h('span.etiqueta.bien', {}, icon('ok', 13), 'Superada') : h('span.etiqueta.neutro', {}, icon('info', 13), 'No superada')),
          h('ul.consejos', {}, gate.reasons.map((r) => h('li', {}, r))),
          h('div.cuentas', {}, Object.entries(done).map(([k, v]) => h('span', { 'data-listo': v >= (id === 'movimiento' ? 10 : 8) }, label(k), h('b', {}, v)))),
          last && gate.evaluated ? results(id, last.result, gate) : null,
          ready ? h('div.fila', {}, h('button.boton.principal', { onclick: act(async () => { unlockAudio(); await api('calibration/blind', { task: id }); }) }, 'Siguiente ensayo'),
            h('button.boton', { disabled: !total, onclick: act(() => api('evaluate', { task: id })) }, 'Evaluar'),
          id === 'movimiento' ? h('button.boton.plano', { onclick: act(async () => { unlockAudio(); await api('calibration/blind', { task: id, long: true }); }) }, 'Vacía 30 min') : null) : h('p.nota', {}, data.profile.baseline ? 'Entrena antes un modelo para esta función.' : 'Graba antes la habitación vacía.'));
      }));
  }

  function results(id, r, gate) {
    const goal = (ok, text) => h('li', { 'data-si': ok }, icon(ok ? 'ok' : 'cerrar', 15), h('span', {}, text));
    const ci = (m) => (m.ci95 ? ` (${pct(m.ci95[0])} a ${pct(m.ci95[1])})` : '');
    const extra = id === 'movimiento' ? (() => {
      const m = r.per_class.movimiento, f = r.false_per_hour;
      return h('ul.separa', {}, goal(gate.goals.precision, `Precisión ${pct(m.precision.value)}${ci(m.precision)}. Meta: 85 %`), goal(gate.goals.recall, `Sensibilidad ${pct(m.recall.value)}${ci(m.recall)}. Meta: 80 %`),
        goal(gate.goals.false_per_hour, `${num(f.value, 1)} falsas alarmas por hora en ${num(f.hours * 60)} min. Podrían ser hasta ${num(f.upper95, 1)}. Meta: menos de 1`),
        goal(gate.goals.latency_s, r.latency_s ? `Tarda ${num(r.latency_s.mean, 1)} s de media (máximo ${num(r.latency_s.max, 1)} s), contando el llenado de la ventana. Meta: 3 s` : 'Sin detecciones para medir la latencia'));
    })() : null;
    return h('div', {}, confusion(r, label), h('p.nota', {}, `${r.n} ensayos. Acierto ${pct(r.accuracy.value)}${ci(r.accuracy)}.`), extra);
  }

  function drawData() {
    const rows = [...data.recordings].reverse();
    const name = (id) => data.exercises.find((e) => e.id === id)?.title || id;
    fill(body, h('section.panel', {}, h('div.resumen', {}, h('span', {}, h('b', {}, rows.filter((r) => r.status === 'valida').length), 'válidas'), h('span', {}, h('b', {}, rows.filter((r) => r.status !== 'valida').length), 'descartadas'),
      h('span', {}, h('b', {}, new Set(rows.map((r) => r.day)).size), 'días'))),
    rows.length ? h('ul.lista.panel', {}, rows.slice(0, 150).map((r) => h('li', { 'data-baja': r.status !== 'valida' }, h('button.info-grabacion', { onclick: act(() => showRecording(r.id, name(r.exercise))) },
      h('strong', {}, name(r.exercise)), h('small', {}, `${date(r.created)}, ${r.n} lecturas, ${bandName(r.band)}${r.purpose === 'prueba' ? ', prueba ciega' : ''}`), r.note ? h('small.mal', {}, r.note) : null),
    h('div.fila', {}, h('button.boton.mini', { onclick: act(async () => { await api(`recordings/${r.id}`, { status: r.status === 'valida' ? 'descartada' : 'valida' }); await load(); }) }, r.status === 'valida' ? 'Descartar' : 'Recuperar'),
      h('button.icono', { 'aria-label': 'Borrar grabación', onclick: act(async () => { if (await confirmar('Borrar grabación', 'Se eliminará del Xiaomi y no se podrá recuperar.', 'Borrar', true)) { await api(`recordings/${r.id}`, undefined, 'DELETE'); await load(); } }) }, icon('borrar', 18)))))) : h('p.vacio', {}, 'Todavía no hay grabaciones.'));
  }

  async function showRecording(id, title) {
    const r = await api(`recordings/${id}`);
    const main = r.samples.filter((s) => s.receiver === 'xiaomi');
    sheet(title, [h('div.cuentas', {}, Object.entries(r.labels).map(([k, v]) => h('span', {}, task(k).title, h('b', {}, label(v))))),
      lineChart({ series: [{ name: 'RSSI', points: main.map((s) => [s.t, s.flags.includes('desconectado') ? null : s.rssi]) }], unit: 'dBm' }),
      h('p.nota', {}, `${r.quality.usable} de ${r.quality.samples} lecturas válidas. Hueco más largo: ${num(r.quality.longest_gap_s, 1)} s.`)]);
  }

  function draw() {
    tabs.querySelectorAll('button').forEach((b) => b.setAttribute('aria-selected', b.dataset.id === tab));
    if (data) ({ daily: drawDaily, pilot: drawExercises, train: drawTrain, blind: drawBlind, data: drawData })[tab]();
  }

  async function load() {
    [data, learn] = await Promise.all([api('calibration'), api('learn')]);
    draw();
  }

  function drawOverlay(state) {
    const rec = state.recording;
    if (!rec) {
      overlay?.remove();
      overlay = null;
      lastTick = spoken = null;
      return;
    }
    if (!overlay) {
      overlay = h('div.grabando', { role: 'dialog', 'aria-modal': 'true' });
      document.body.append(overlay);
    }
    const waiting = rec.waiting > 0 || rec.elapsed === 0;
    const exercise = data?.exercises.find((e) => e.id === rec.exercise);
    const left = Math.ceil(waiting ? rec.waiting : rec.seconds - rec.elapsed);
    const key = `${waiting}${left}`;
    if (rec.sequence && waiting && spoken !== rec.sequence.done) {
      spoken = rec.sequence.done;
      speak(rec.label === 'reposo' ? 'Sal de la habitación' : 'Entra y camina sin parar');
    }
    if (key !== lastTick) {
      if (waiting && left <= 3) beep(660, 120);
      if (!waiting && lastTick?.startsWith('true')) beep(990, 500);
      lastTick = key;
    }
    const ring = `conic-gradient(${waiting ? '#FFAA00' : '#00E5FF'} ${(waiting ? 1 : rec.elapsed / rec.seconds) * 360}deg, rgba(143,163,192,.18) 0)`;
    fill(overlay, h('small', {}, (rec.purpose === 'prueba' ? 'Ensayo ciego' : waiting ? 'Prepárate' : 'Grabando') + (rec.sequence ? `, ${rec.sequence.done + 1} de ${rec.sequence.total}` : '')), h('h2', {}, rec.title), h('p', {}, rec.purpose === 'prueba' ? '' : exercise?.how),
      h('div.aro', { style: `background:${ring}` }, h('div', {}, h('strong', {}, left > 99 ? duration(left) : left), h('span', {}, waiting ? 'para empezar' : 'segundos'))),
      h('p.suave', {}, `${rec.samples} lecturas reales`), h('button.boton', { onclick: act(() => api('calibration/cancel', {})) }, 'Cancelar'));
  }

  const off = [
    on('estado', (state) => {
      drawOverlay(state);
      const key = `${state.pending}${state.learning}${state.empty}`;
      if (tab === 'daily' && learn?.on && key !== seen) { seen = key; load().catch(() => {}); }
      if (tab === 'train' && state.job?.running && data) drawTrain();
    }),
    on('grabacion', (r) => {
      beep(r.status === 'valida' ? 1320 : 330, 700);
      if (r.auto && r.status === 'valida') return;
      if (r.status === 'valida') toast('Grabación guardada.', 'ok');
      else toast(`Grabación descartada: ${r.quality.problems.join('; ')}.`, 'error');
      load().catch(() => {});
    }),
    on('trabajo', (job) => { if (auto) { speak(job.error ? 'Ha habido un problema' : 'Hemos terminado'); auto = false; } toast(job.error || `${job.name}: terminado.`, job.error ? 'error' : 'ok'); load().catch(() => {}); }),
  ];
  load().catch((e) => toast(e.message, 'error'));
  if (store.state) drawOverlay(store.state);
  return () => { off.forEach((fn) => fn()); overlay?.remove(); };
}
