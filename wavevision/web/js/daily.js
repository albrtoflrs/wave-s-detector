// Preguntas del aprendizaje diario. Las usan Calibrar y Monitor.
import { act, api, confirmar, date, fill, h, sheet, toast } from './util.js';
import { nameOf } from './names.js';
import { store } from './store.js';

const MOVED = [['entro', 'Entró alguien'], ['salio', 'Salió alguien'], ['caminaba', 'Caminaba dentro'], ['sento', 'Se sentó o se levantó']];
const EVENT = [...MOVED, ['puerta', 'Solo abrieron una puerta'], ['nadie', 'Nadie, falsa alarma'], ['nose', 'No lo sé']];
const CONTROL = [['vacia', 'No había nadie'], ['quieto', 'Había alguien, pero quieto'], ['caminaba', 'Alguien se movía'], ['nose', 'No lo sé']];

// Pide qué pasó y, si alguien cruzó una puerta, cuál. `send` recibe (respuesta, puerta).
function question(box, options, send) {
  const choose = (answer) => {
    if (answer !== 'entro' && answer !== 'salio') return send(answer, null);
    fill(box, h('p.suave', {}, '¿Por qué puerta?'), h('div.fila.respuestas', {}, [1, 2, 3].map((n) =>
      h('button.boton.mini', { onclick: act(() => send(answer, n)) }, nameOf(`puerta_${n}`, store.room))),
    h('button.boton.mini.plano', { onclick: act(() => send(answer, null)) }, 'No sé cuál')));
    return undefined;
  };
  fill(box, h('div.fila.respuestas', {}, options.map(([id, text]) => h(`button.boton.mini${id === 'nose' ? '.plano' : ''}`, { onclick: act(async () => choose(id)) }, text))));
}

export function pendingList(clips, done) {
  return h('ul.lista', {}, clips.map((clip) => {
    const box = h('div');
    const event = clip.kind === 'evento';
    question(box, event ? EVENT : CONTROL, async (answer, door) => {
      await api(`learn/${clip.id}`, { answer, door });
      await done();
    });
    return h('li.pregunta', {}, h('div', {}, h('strong', {}, date(clip.created)), h('small', {}, event ? 'Avisó de un cambio. ¿Qué pasó?' : 'Lo vio todo tranquilo. ¿Era así?')), box);
  }));
}

export function missedSheet() {
  const box = h('div');
  const dialog = sheet('Pasó algo y no avisó', [h('p.suave', {}, 'Se guardará lo que midió en el último medio minuto. Tócalo justo después de que pase.'), box]);
  question(box, MOVED, async (answer, door) => {
    await api('learn/missed', { answer, door });
    dialog.close();
    toast('Apuntado. Aprenderá de este fallo.', 'ok');
  });
}

export async function toggleLearning(enabled) {
  if (!enabled) return api('learn', { enabled: false });
  const ok = await confirmar('Antes de activarlo', 'Se guardarán fragmentos de señal, no imágenes ni sonido, mientras la gente usa la habitación. Avisa a quienes entren y pídeles permiso. El Xiaomi mostrará un aviso todo el tiempo.', 'Lo saben y están de acuerdo');
  return ok ? api('learn', { enabled: true, consent: true }) : null;
}

export const emptyButton = (state, done) => h(`button.boton.mini${state.empty ? '.principal' : ''}`, { onclick: act(async () => {
  await api('learn/empty', { empty: !state.empty });
  toast(state.empty ? 'Ya no se da por vacía.' : 'Tienes un minuto para salir. Se cancela sola cuando la señal cambie.', 'ok');
  await done?.();
}) }, state.empty ? 'Vacía: cancelar' : 'La dejo vacía');

export function summary(data) {
  const v = data.verdicts, tile = (label, value) => h('div.ficha', {}, h('small', {}, label), h('strong', {}, value || 0));
  return [h('div.fichas', {}, tile('Avisos correctos', v.acierto), tile('Falsas alarmas', v.falsa_alarma), tile('No avisó', v.fallo), tile('Calma correcta', v.calma_correcta)),
    h('p.nota', {}, 'Orientativo: depende de tu memoria. Lo que valida el sistema sigue siendo la prueba ciega.')];
}
