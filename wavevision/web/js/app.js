// Arranque, vinculación, navegación y ciclo de vida de las pantallas.
import { act, api, fill, h, icon, setUnauthorized, toast } from './util.js';
import { connect, disconnect, loadRoom, on, store } from './store.js';
import home from './views/home.js';
import monitor from './views/monitor.js';
import calibrate from './views/calibrate.js';
import lab from './views/lab.js';
import editor from './views/editor.js';
import history from './views/history.js';
import settings from './views/settings.js';

const VIEWS = {
  inicio: ['Inicio', home], monitor: ['Monitor', monitor], calibrar: ['Calibrar', calibrate], laboratorio: ['Laboratorio', lab],
  editor: ['Editor 3D', editor], historial: ['Historial', history], ajustes: ['Configuración', settings],
};
const TABS = ['inicio', 'monitor', 'calibrar', 'laboratorio', 'mas'];
const app = document.getElementById('app');
let cleanup = null, main = null, current = null;

export function go(name) {
  if (location.hash === `#/${name}`) render();
  else location.hash = `/${name}`;
}

function shell() {
  main = h('main', { id: 'pantalla' });
  const banner = h('div.sin-conexion', { hidden: true }, icon('aviso', 16), 'Sin conexión con el Xiaomi. Reintentando…');
  const nav = h('nav', { 'aria-label': 'Pantallas' }, TABS.map((id) => h('button', {
    'data-tab': id, onclick: () => (id === 'mas' ? more() : go(id)) }, icon(id, 23), h('span', {}, id === 'mas' ? 'Más' : VIEWS[id][0]))));
  fill(app, banner, main, nav);
  on('conexion', (online) => { banner.hidden = online; });
}

function more() {
  const back = h('div.velo', { onclick: () => back.remove() }, h('div.hoja.menu', { role: 'menu' },
    ['editor', 'historial', 'ajustes'].map((id) => h('button', { role: 'menuitem', onclick: () => go(id) }, icon(id), VIEWS[id][0], icon('flecha', 18)))));
  document.body.append(back);
}

function render() {
  if (!main) return;
  const name = location.hash.replace(/^#\/?/, '');
  const id = VIEWS[name] ? name : 'inicio';
  cleanup?.();
  document.querySelectorAll('.velo').forEach((el) => el.remove());
  current = id;
  main.className = `vista-${id}`;
  main.replaceChildren();
  main.scrollTop = 0;
  document.querySelectorAll('nav button').forEach((b) => b.setAttribute('aria-current',
    b.dataset.tab === id || (b.dataset.tab === 'mas' && !TABS.includes(id)) ? 'page' : 'false'));
  cleanup = VIEWS[id][1](main) || null;
}

function pairing(code = '') {
  disconnect();
  cleanup?.();
  cleanup = main = null;
  const input = h('input', { inputmode: 'numeric', autocomplete: 'one-time-code', maxlength: '7', placeholder: '000 000', 'aria-label': 'Código de vinculación', value: code });
  const submit = act(async () => {
    await api('pair', { code: input.value.replace(/\D/g, ''), label: /iPhone/.test(navigator.userAgent) ? 'iPhone' : 'Navegador' });
    history_clean();
    await start();
  });
  fill(app, h('div.vinculo', {}, h('img', { src: 'icons/icon.svg', width: 84, height: 84, alt: '' }), h('h1', {}, 'WaveVision 3D'),
    h('p.suave', {}, 'Escribe el código de 6 cifras que aparece en la pantalla del Xiaomi, dentro de Termux.'),
    h('form', { onsubmit: (e) => { e.preventDefault(); submit(); } }, input, h('button.boton.principal', { type: 'submit' }, 'Vincular este dispositivo')),
    h('p.nota', {}, 'El código solo sirve una vez. Si no lo ves, ejecuta ./status.sh en Termux.')));
  if (code.length === 6) submit();
}

const history_clean = () => window.history.replaceState(null, '', location.pathname);

async function start() {
  await loadRoom();
  shell();
  connect(() => pairing());
  render();
}

setUnauthorized(() => { if (main) pairing(); });
window.addEventListener('hashchange', render);
on('aviso', (message) => toast(message, 'error'));
on('estado', (state) => {
  document.body.dataset.modo = state.mode;
  if (state.notice && state.notice !== app.dataset.notice) toast(state.notice);
  app.dataset.notice = state.notice || '';
});
document.addEventListener('visibilitychange', () => { if (!document.hidden && main) store.lastEvent = Math.min(store.lastEvent, Date.now() - 8000); });

(async function boot() {
  const code = location.hash.match(/^#c=(\d{6})$/)?.[1] || '';
  try {
    const info = await api('public');
    if (info.paired) { if (code) history_clean(); await start(); } else pairing(code);
  } catch (error) {
    fill(app, h('div.vinculo', {}, h('h1', {}, 'WaveVision 3D'), h('p.suave', {}, error.message),
      h('button.boton.principal', { onclick: () => location.reload() }, 'Reintentar')));
  }
}());
