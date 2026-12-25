// Estado compartido y conexión en tiempo real con el Xiaomi.
import { api } from './util.js';

const listeners = {};
export const store = { state: null, room: null, kinds: [], samples: [], online: false, lastEvent: 0 };

export function on(event, fn) {
  (listeners[event] ||= new Set()).add(fn);
  return () => listeners[event].delete(fn);
}
export const emit = (event, data) => { for (const fn of listeners[event] || []) fn(data); };

export function setState(data) {
  if (data.mode === 'off') store.samples = [];
  store.state = data;
  emit('estado', data);
}

let source = null;
let watchdog = null;
let retry = null;

function setOnline(value) {
  if (store.online === value) return;
  store.online = value;
  emit('conexion', value);
}

export function connect(onUnpaired) {
  disconnect();
  source = new EventSource('/api/events');
  const listen = (name, fn) => source.addEventListener(name, (e) => {
    store.lastEvent = Date.now();
    setOnline(true);
    fn(JSON.parse(e.data));
  });
  listen('estado', setState);
  listen('muestra', (data) => {
    store.samples.push(data);
    if (store.samples.length > 1800) store.samples.splice(0, 300);
    emit('muestra', data);
  });
  for (const name of ['grabacion', 'trabajo', 'aviso']) listen(name, (data) => emit(name, data));
  listen('latido', () => {});
  source.onerror = () => { if (source?.readyState === EventSource.CLOSED) reconnect(onUnpaired); };
  // Safari puede dejar la conexión «abierta» tras bloquear la pantalla: se vigila por tiempo.
  watchdog = setInterval(() => { if (Date.now() - store.lastEvent > 12000) reconnect(onUnpaired); }, 3000);
  store.lastEvent = Date.now();
}

async function reconnect(onUnpaired) {
  setOnline(false);
  disconnect();
  clearTimeout(retry);
  try {
    const info = await api('public');
    if (!info.paired) return onUnpaired();
    await loadRoom();
    connect(onUnpaired);
  } catch {
    retry = setTimeout(() => reconnect(onUnpaired), 2500);
  }
}

export function disconnect() {
  source?.close();
  source = null;
  clearInterval(watchdog);
}

export async function loadRoom() {
  const data = await api('room');
  store.room = data.room;
  store.kinds = data.kinds;
  store.defaultRoom = data.default;
  emit('habitacion', data.room);
}
