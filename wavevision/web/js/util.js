// Utilidades comunes: DOM seguro (solo nodos de texto), API, avisos y formato.

export function h(spec, props = {}, ...children) {
  const [tag, ...classes] = spec.split('.');
  const el = document.createElement(tag || 'div');
  if (classes.length) el.className = classes.join(' ');
  for (const [key, value] of Object.entries(props || {})) {
    if (value === undefined || value === null) continue;
    if (/^(aria|data)-/.test(key)) { el.setAttribute(key, String(value)); continue; } // «false» también es un valor
    if (value === false) continue;
    if (key.startsWith('on')) el.addEventListener(key.slice(2), value);
    else if (key === 'style') el.style.cssText = value;
    else if (key in el && key !== 'list' && typeof value !== 'string') el[key] = value;
    else el.setAttribute(key, value === true ? '' : value);
  }
  add(el, children);
  return el;
}

export function add(el, children) {
  for (const child of [children].flat(3)) {
    if (child === null || child === undefined || child === false) continue;
    el.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return el;
}

export const fill = (el, ...children) => { el.replaceChildren(); return add(el, children); };

const NS = 'http://www.w3.org/2000/svg';
export function svg(tag, attrs = {}, ...children) {
  const el = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) if (v !== null && v !== undefined) el.setAttribute(k, v);
  for (const child of children.flat()) if (child) el.append(child);
  return el;
}

const PATHS = {
  inicio: 'M3 11.5 12 4l9 7.5M5.5 10v9.5h13V10M10 19.5v-5h4v5',
  monitor: 'M12 3 20.5 7.5v9L12 21l-8.5-4.5v-9zM3.5 7.5 12 12l8.5-4.5M12 12v9',
  calibrar: 'M12 3v4M12 17v4M3 12h4M17 12h4M12 8.5a3.5 3.5 0 1 0 0 7 3.5 3.5 0 0 0 0-7z',
  laboratorio: 'M3 17l4-5 3 3 4-8 3 6 4-3M3 21h18',
  mas: 'M5 7h14M5 12h14M5 17h14',
  editor: 'M4 20l1-4L16 5l3 3L8 19zM14 7l3 3',
  historial: 'M4 12a8 8 0 1 0 2.5-5.8L4 8.5M4 4v4.5h4.5M12 8v4.5l3 2',
  ajustes: 'M4 7h9M17 7h3M4 17h3M11 17h9M15 4.5v5M9 14.5v5',
  diagnostico: 'M3 12h4l2.5-6 4 12 2.5-6h5',
  iniciar: 'M8 5v14l11-7z', pausar: 'M8 5v14M16 5v14', detener: 'M6.5 6.5h11v11h-11z',
  camara: 'M12 4a8 8 0 0 1 8 8M12 4 9 7M12 4l-3-3M20 12a8 8 0 1 1-13-6',
  capas: 'M12 4l9 5-9 5-9-5zM3.5 13.5 12 18l8.5-4.5',
  pantalla: 'M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5',
  centrar: 'M12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6zM12 2v4M12 18v4M2 12h4M18 12h4',
  cerrar: 'M6 6l12 12M18 6 6 18', borrar: 'M5 7h14M9 7V4.5h6V7M7 7l1 13h8l1-13',
  copiar: 'M9 9h11v11H9zM5 15H4V4h11v1', girar: 'M20 11a8 8 0 1 0-2 6M20 5v6h-6',
  deshacer: 'M9 7 4 12l5 5M4 12h10a5 5 0 0 1 0 10', rehacer: 'M15 7l5 5-5 5M20 12H10a5 5 0 0 0 0 10',
  guardar: 'M5 4h11l3 3v13H5zM8 4v5h7V4M8 20v-6h8v6', sumar: 'M12 5v14M5 12h14', apagar: 'M12 3v9M6.5 7a8 8 0 1 0 11 0',
  aviso: 'M12 4 2.5 20h19zM12 10v4.5M12 17.2v.3', ok: 'M4.5 12.5 10 18 20 7', info: 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM12 11v5M12 7.8v.3',
  flecha: 'M9 5l7 7-7 7',
};
export function icon(name, size = 22) {
  return svg('svg', { viewBox: '0 0 24 24', width: size, height: size, fill: 'none', stroke: 'currentColor', 'stroke-width': 1.7,
    'stroke-linecap': 'round', 'stroke-linejoin': 'round', 'aria-hidden': 'true' }, svg('path', { d: PATHS[name] || PATHS.info }));
}

export class ApiError extends Error {
  constructor(status, message) { super(message); this.status = status; }
}

let onUnauthorized = () => {};
export const setUnauthorized = (fn) => { onUnauthorized = fn; };

export async function api(path, body, method) {
  const options = { method: method || (body === undefined ? 'GET' : 'POST'), credentials: 'same-origin', headers: {} };
  if (body !== undefined) {
    options.headers['Content-Type'] = 'application/json';
    options.body = JSON.stringify(body);
  }
  let response;
  try {
    response = await fetch(`/api/${path}`, options);
  } catch {
    throw new ApiError(0, 'No hay conexión con el Xiaomi.');
  }
  const data = await response.json().catch(() => ({}));
  if (response.status === 401 && path !== 'pair') onUnauthorized();
  if (!response.ok) throw new ApiError(response.status, data.error || 'El Xiaomi ha rechazado la petición.');
  return data;
}

export function toast(message, kind = 'info') {
  const box = document.getElementById('avisos');
  const el = h(`div.toast.${kind}`, { role: 'status' }, icon(kind === 'error' ? 'aviso' : kind === 'ok' ? 'ok' : 'info', 18), h('span', {}, message));
  box.append(el);
  while (box.children.length > 3) box.firstChild.remove();
  setTimeout(() => el.remove(), kind === 'error' ? 7000 : 4000);
}

// Ejecuta una acción mostrando el error en pantalla y evitando dobles pulsaciones.
export const act = (fn) => async (event) => {
  const button = event?.currentTarget;
  if (button?.dataset.ocupado) return;
  if (button) { button.dataset.ocupado = '1'; button.classList.add('ocupado'); }
  try {
    await fn(event);
  } catch (error) {
    toast(error.message || 'Algo ha fallado.', 'error');
  } finally {
    if (button) { delete button.dataset.ocupado; button.classList.remove('ocupado'); }
  }
};

export function sheet(title, content, { onClose } = {}) {
  const close = () => { back.remove(); onClose?.(); };
  const panel = h('div.hoja', { role: 'dialog', 'aria-modal': 'true', 'aria-label': title },
    h('header', {}, h('h2', {}, title), h('button.icono', { onclick: close, 'aria-label': 'Cerrar' }, icon('cerrar'))),
    h('div.hoja-cuerpo', {}, content));
  const back = h('div.velo', { onclick: (e) => { if (e.target === back) close(); } }, panel);
  document.body.append(back);
  return { close, panel };
}

export function confirmar(title, text, action, danger = false) {
  return new Promise((resolve) => {
    let answer = false;
    const done = (value) => { answer = value; dialog.close(); };
    const dialog = sheet(title, [h('p.suave', {}, text), h('div.fila.fin', {},
      h('button.boton', { onclick: () => done(false) }, 'Cancelar'),
      h(`button.boton.${danger ? 'peligro' : 'principal'}`, { onclick: () => done(true) }, action))], { onClose: () => resolve(answer) });
  });
}

export const num = (value, digits = 0, fallback = '–') =>
  (value === null || value === undefined || Number.isNaN(value)) ? fallback
    : Number(value).toLocaleString('es', { minimumFractionDigits: digits, maximumFractionDigits: digits });
export const pct = (value, digits = 0) => (value === null || value === undefined ? '–' : `${num(value * 100, digits)} %`);
export const duration = (s) => {
  if (s === null || s === undefined) return '–';
  const t = Math.max(0, Math.round(s));
  const parts = [Math.floor(t / 60) % 60, t % 60].map((v) => String(v).padStart(2, '0'));
  return (t >= 3600 ? `${Math.floor(t / 3600)}:` : '') + parts.join(':');
};
export const date = (epoch) => new Date(epoch * 1000).toLocaleString('es', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
export const bandName = (band) => (band ? `${band.replace('.', ',')} GHz` : '–');

const TRUTH = {
  'VERIFICADA FÍSICAMENTE': 'bien', 'IMPLEMENTADA SIN VALIDACIÓN FÍSICA': 'neutro', EXPERIMENTAL: 'experimental',
  'PENDIENTE DE INVESTIGACIÓN': 'neutro', 'INCOMPATIBLE CON EL HARDWARE': 'mal', 'SIN DATOS SUFICIENTES': 'neutro',
};
export const truthTag = (status) => h(`span.etiqueta.${TRUTH[status] || 'neutro'}`, {},
  icon({ bien: 'ok', experimental: 'aviso', mal: 'cerrar' }[TRUTH[status]] || 'info', 13), status);

export function download(name, text) {
  const url = URL.createObjectURL(new Blob([text], { type: 'application/json' }));
  const a = h('a', { href: url, download: name });
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 10000);
}

// Preferencias visuales: se quedan en este iPhone.
const PREFS = { ondas: true, cuadricula: true, etiquetas: true, calor: false, zonas: true, paredes: true, techo: false, fresnel: true,
  opacidad: 0.6, velocidad: 1, particulas: 0.5, brillo: 0.6, calidad: 'auto', calorCampo: 'rssi', calorCelda: 1 };
export const prefs = { ...PREFS };
try { Object.assign(prefs, JSON.parse(localStorage.getItem('wv_prefs') || '{}')); } catch { /* almacenamiento bloqueado */ }
export function setPref(key, value) {
  prefs[key] = value;
  try { localStorage.setItem('wv_prefs', JSON.stringify(prefs)); } catch { /* sin persistencia */ }
}
