import { act, api, confirmar, date, download, fill, h, icon, num, sheet, toast } from '../util.js';
import { loadRoom, store } from '../store.js';
import { scene } from '../shared.js';

const clone = (v) => JSON.parse(JSON.stringify(v));

export default function editor(root) {
  const view = scene();
  let room = clone(store.room), undo = [], redo = [], selected = null, corners = false, dirty = false, before = null;
  const stage = h('div.escenario');
  const tools = h('div.herramientas');
  stage.append(tools);
  const bar = h('div.fila.barra-editor');
  const panel = h('section.bandeja.alta');
  fill(root, stage, bar, panel);

  const remember = (snapshot = clone(room)) => { undo.push(snapshot); if (undo.length > 60) undo.shift(); redo = []; dirty = true; };
  const change = (fn) => { remember(); fn(); refresh(); };
  const find = (id) => (id?.startsWith('zona:') ? room.zones.find((z) => z.id === id.slice(5)) : room.objects.find((o) => o.id === id));
  const freshId = (base) => { let n = 1; const used = new Set([...room.objects, ...room.zones].map((o) => o.id)); while (used.has(`${base}_${n}`)) n += 1; return `${base}_${n}`; };

  // Puertas y ventanas se pegan a la pared más cercana.
  function snapToWall(item, x, y) {
    let best = null;
    room.floor.forEach((a, i) => {
      const b = room.floor[(i + 1) % room.floor.length], dx = b[0] - a[0], dy = b[1] - a[1], len = Math.hypot(dx, dy);
      const margin = Math.min(0.5, item.w / 2 / len);
      const t = Math.min(1 - margin, Math.max(margin, ((x - a[0]) * dx + (y - a[1]) * dy) / (len * len)));
      const px = a[0] + dx * t, py = a[1] + dy * t, d = Math.hypot(px - x, py - y);
      if (!best || d < best.d) best = { d, x: px, y: py, rot: (Math.atan2(dy, dx) * 180 / Math.PI + 360) % 360 };
    });
    Object.assign(item, { x: Number(best.x.toFixed(3)), y: Number(best.y.toFixed(3)), rot: Number(best.rot.toFixed(1)) });
  }

  const bounds = () => {
    // El plano empieza siempre en (0, 0): si una esquina lo rebasa, se desplaza todo.
    const mx = Math.min(...room.floor.map((p) => p[0])), my = Math.min(...room.floor.map((p) => p[1]));
    if (mx || my) {
      room.floor = room.floor.map(([x, y]) => [Number((x - mx).toFixed(3)), Number((y - my).toFixed(3))]);
      for (const o of [...room.objects, ...room.zones]) { o.x = Number((o.x - mx).toFixed(3)); o.y = Number((o.y - my).toFixed(3)); }
    }
    room.width = Math.max(1, ...room.floor.map((p) => p[0]));
    room.length = Math.max(1, ...room.floor.map((p) => p[1]));
    for (const z of room.zones) { z.x = Math.min(room.width, Math.max(0, z.x)); z.y = Math.min(room.length, Math.max(0, z.y)); }
  };

  function onMove(id, x, y, done) {
    before ||= clone(room);
    if (done) { remember(before); before = null; if (id.startsWith('esquina:')) bounds(); return refresh(); }
    if (id.startsWith('esquina:')) {
      room.floor[Number(id.slice(8))] = [Math.min(20, Math.max(-5, x)), Math.min(20, Math.max(-5, y))];
      view.moveCorner(Number(id.slice(8)), x, y);
      return;
    }
    const item = find(id);
    if (item.kind === 'puerta' || item.kind === 'ventana') snapToWall(item, x, y);
    else { item.x = Math.min(room.width, Math.max(0, x)); item.y = Math.min(room.length, Math.max(0, y)); }
    view.moveItem(id, item.x, item.y, item.rot);
  }

  const handlers = () => ({ onSelect: (id) => { selected = id; drawPanel(); }, onMove, corners });

  function refresh() {
    view.edit = handlers();
    view.selected = find(selected) ? selected : null;
    selected = view.selected;
    view.setRoom(room, true);
    drawBar();
    drawPanel();
  }

  const step = (from, to) => () => { if (!from().length) return; to().push(clone(room)); room = from().pop(); dirty = true; refresh(); };

  function drawBar() {
    const tool = (name, label, fn, off) => h('button.icono', { onclick: fn, disabled: off, 'aria-label': label, title: label }, icon(name, 20));
    fill(tools, tool('deshacer', 'Deshacer', step(() => undo, () => redo), !undo.length), tool('rehacer', 'Rehacer', step(() => redo, () => undo), !redo.length));
    fill(bar,
      h('button.boton.mini', { 'aria-pressed': corners, onclick: () => { corners = !corners; selected = null; view.setEdit(handlers()); refresh(); } }, 'Forma'),
      h('button.boton.mini', { onclick: addSheet }, 'Añadir'), h('button.boton.mini', { onclick: filesSheet }, 'Archivos'),
      h('button.boton.mini.principal', { disabled: !dirty, onclick: act(save) }, 'Guardar'));
  }

  async function save() {
    room.provisional = false;
    const data = await api('room', room);
    store.room = data.room;
    room = clone(data.room);
    dirty = false;
    toast('Habitación guardada en el Xiaomi.', 'ok');
    refresh();
  }

  const field = (label, value, set, { min = 0, max = 20, step: s = 0.05, unit = 'm' } = {}) => h('label.campo', {}, `${label} (${unit})`, h('input', {
    type: 'number', inputmode: 'decimal', min, max, step: s, value: String(value), onchange: (e) => {
      const v = Number(e.target.value.replace(',', '.'));
      if (!Number.isFinite(v) || v < min || v > max) { toast(`${label}: entre ${num(min, 2)} y ${num(max, 2)}.`, 'error'); e.target.value = value; return; }
      change(() => set(v));
    } }));

  const resize = (axis, value) => {
    const old = axis === 'width' ? room.width : room.length, k = value / old, i = axis === 'width' ? 0 : 1;
    room.floor = room.floor.map((p) => p.map((v, j) => (j === i ? Number((v * k).toFixed(3)) : v)));
    for (const o of [...room.objects, ...room.zones]) o[i ? 'y' : 'x'] = Number((o[i ? 'y' : 'x'] * k).toFixed(3));
    room[axis] = value;
  };

  function drawPanel() {
    const item = find(selected);
    if (corners) {
      return fill(panel, h('h2', {}, 'Forma del suelo'), h('p.suave', {}, 'Arrastra las esquinas naranjas.'), h('div.fila', {},
        h('button.boton.mini', { onclick: () => change(() => { room.floor = [[0, 0], [room.width, 0], [room.width, room.length], [0, room.length]]; }) }, 'Rectángulo'),
        h('button.boton.mini', { onclick: () => change(() => { const { width: w, length: l } = room; room.floor = [[0, 0], [w, 0], [w, l * 0.6], [w * 0.6, l * 0.6], [w * 0.6, l], [0, l]]; }) }, 'Forma de L'),
        h('button.boton.mini', { disabled: room.floor.length >= 24, onclick: () => change(() => {
          let at = 0, best = 0;
          room.floor.forEach((a, i) => { const b = room.floor[(i + 1) % room.floor.length], d = Math.hypot(b[0] - a[0], b[1] - a[1]); if (d > best) { best = d; at = i; } });
          const a = room.floor[at], b = room.floor[(at + 1) % room.floor.length];
          room.floor.splice(at + 1, 0, [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2]);
        }) }, 'Más esquinas'),
        h('button.boton.mini', { disabled: room.floor.length <= 3, onclick: () => change(() => { room.floor.pop(); bounds(); }) }, 'Quitar una')));
    }
    if (!item) {
      return fill(panel, h('h2', {}, 'Habitación'), h('p.suave', {}, room.provisional ? 'Medidas provisionales: ajústalas a las reales. ' : '', 'Toca un objeto para seleccionarlo y arrástralo.'),
        h('div.campos', {}, field('Ancho', room.width, (v) => resize('width', v), { min: 1 }), field('Largo', room.length, (v) => resize('length', v), { min: 1 }), field('Techo', room.height, (v) => { room.height = v; }, { min: 1.8, max: 6 })));
    }
    const zone = selected.startsWith('zona:'), fixed = ['router', 'xiaomi'].includes(item.kind);
    const position = zone ? null : [field('Alto desde el suelo', item.z, (v) => { item.z = v; }, { max: 6 }), field('Giro', item.rot, (v) => { item.rot = v % 360; }, { max: 360, step: 5, unit: '°' })];
    fill(panel, h('label.campo.nombre', {}, 'Nombre', h('input', { value: item.name, maxlength: '40', onchange: (e) => { const v = e.target.value.trim(); if (v) change(() => { item.name = v; }); } })),
      h('div.fila', {}, zone ? null : h('button.boton.mini', { onclick: () => change(() => { item.rot = (item.rot + 45) % 360; }) }, icon('girar', 16), 'Girar'),
        fixed ? null : h('button.boton.mini', { onclick: () => change(() => {
          const copy = { ...clone(item), id: freshId(zone ? 'zona' : item.kind), x: Math.min(room.width, item.x + 0.3), y: Math.min(room.length, item.y + 0.3) };
          (zone ? room.zones : room.objects).push(copy);
          selected = zone ? `zona:${copy.id}` : copy.id;
        }) }, icon('copiar', 16), 'Duplicar'),
        fixed ? null : h('button.boton.mini.peligro', { onclick: () => change(() => {
          if (zone) room.zones = room.zones.filter((z) => z !== item); else room.objects = room.objects.filter((o) => o !== item);
          selected = null;
        }) }, icon('borrar', 16), 'Eliminar')),
      h('div.campos', {}, field('Posición a lo ancho', item.x, (v) => { item.x = v; }, { max: room.width }), field('Posición a lo largo', item.y, (v) => { item.y = v; }, { max: room.length }),
        zone ? field('Radio', item.r, (v) => { item.r = v; }, { min: 0.3, max: 5 }) : [position,
          field('Ancho', item.w, (v) => { item.w = v; }, { min: 0.02, max: 10 }), field('Fondo', item.d, (v) => { item.d = v; }, { min: 0.02, max: 10 }), field('Altura', item.h, (v) => { item.h = v; }, { min: 0.02, max: 6 })]));
  }

  function addSheet() {
    const dialog = sheet('Añadir', h('div.rejilla', {}, store.kinds.filter((k) => !['router', 'xiaomi'].includes(k.kind)).map((k) => h('button.boton', { onclick: () => {
      change(() => {
        const item = { id: freshId(k.kind), kind: k.kind, name: k.name, x: room.width / 2, y: room.length / 2, z: k.z, rot: 0, w: k.w, d: k.d, h: k.h };
        if (k.kind === 'puerta' || k.kind === 'ventana') snapToWall(item, item.x, 0);
        room.objects.push(item);
        selected = item.id;
      });
      dialog.close();
    } }, k.name)), h('button.boton', { onclick: () => {
      change(() => { const id = freshId('zona'); room.zones.push({ id, name: 'Zona nueva', x: room.width / 2, y: room.length / 2, r: 0.7 }); selected = `zona:${id}`; });
      dialog.close();
    } }, 'Zona')));
  }

  async function filesSheet() {
    const { rooms } = await api('rooms').catch((e) => { toast(e.message, 'error'); return { rooms: [] }; });
    const open = (value) => { change(() => { room = clone(value); }); selected = null; refresh(); dialog.close(); };
    const file = h('input', { type: 'file', accept: '.json,application/json', hidden: true, onchange: act(async () => {
      const text = await file.files[0].text();
      let value;
      // Las fotos incrustadas que añaden algunas apps se quitan aquí: no salen del iPhone.
      try { value = JSON.parse(text, (key, v) => (typeof v === 'string' && v.length > 2000 ? undefined : v)); } catch { throw new Error('El archivo no es un JSON válido.'); }
      if (Array.isArray(value)) value = { rooms: value };
      const { room: clean, notes, scan } = await api('room/validate', value);
      open(clean);
      view.setView('iso');
      if (scan) sheet('Escaneo importado', [h('ul.consejos', {}, notes.map((n) => h('li', {}, n))), h('p.nota', {}, 'Revisa el resultado y pulsa Guardar. Si no te convence, usa Deshacer.')]);
      else toast('Distribución importada. Pulsa Guardar para usarla.');
    }) });
    const dialog = sheet('Archivos', [h('div.rejilla', {},
      h('button.boton', { onclick: act(async () => { if (dirty) await save(); await api('rooms', { name: `${room.name} ${new Date().toLocaleDateString('es')}` }); toast('Copia guardada.', 'ok'); dialog.close(); }) }, 'Guardar copia'),
      h('button.boton', { onclick: () => download('habitacion.json', JSON.stringify(room, null, 2)) }, 'Exportar JSON'), h('button.boton', { onclick: () => file.click() }, 'Importar JSON o escaneo'),
      h('button.boton', { onclick: act(async () => { if (await confirmar('Volver a la inicial', 'Se cargará la habitación provisional de 4 × 5 m. Puedes deshacerlo.', 'Cargar')) open(store.defaultRoom); }) }, 'Distribución inicial')), file,
    rooms.length ? h('ul.lista', {}, rooms.map((r) => h('li', {}, h('div', {}, h('strong', {}, r.name), h('small', {}, date(r.created))), h('div.fila', {}, h('button.boton.mini', { onclick: () => open(r.room) }, 'Abrir'),
      h('button.icono', { 'aria-label': 'Borrar copia', onclick: act(async (e) => { const li = e.currentTarget.closest('li'); await api(`rooms/${r.id}`, undefined, 'DELETE'); li.remove(); }) }, icon('borrar', 18)))))) : null]);
  }

  view.setEdit(handlers());
  view.mount(stage);
  view.setView('iso', true);
  refresh();
  return () => {
    view.setEdit(null);
    view.unmount();
    if (dirty) toast('Los cambios sin guardar de la habitación se han descartado.');
    loadRoom().catch(() => {});
  };
}
