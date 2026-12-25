// Gráficos SVG con cursor táctil. Colores validados para daltonismo sobre #0B1220.
import { h, num, svg } from './util.js';

export const SERIES = ['#00A6BF', '#8C7BFF'];
const INK = '#8FA3C0', GRID = 'rgba(143,163,192,.16)';

const nice = (low, high, n = 4) => {
  const raw = (high - low) / n || 1, mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 5, 10].map((m) => m * mag).find((s) => s >= raw);
  const out = [];
  for (let v = Math.ceil(low / step) * step; v <= high + 1e-9; v += step) out.push(Number(v.toFixed(6)));
  return out;
};

// series: [{ name, points: [[x, y], …], dots }]
export function lineChart({ series, unit = '', height = 170, min, max, digits = 0, xLabel = (x) => `${num(x)} s`, xName = 'Tiempo', reference }) {
  const root = h('figure.grafico');
  const visible = series.filter((s) => s.points.some((p) => p[1] !== null));
  if (!visible.length) return h('p.vacio', {}, 'Todavía no hay datos que dibujar.');
  if (series.length > 1) root.append(h('div.leyenda', {}, series.map((s, i) => h('span', {}, h('i', { style: `background:${SERIES[i]}` }), s.name))));
  const holder = h('div.lienzo-svg');
  const tip = h('div.globo', { hidden: true });
  root.append(holder, tip);

  const draw = () => {
    const width = holder.clientWidth || 320;
    const pad = { l: 38, r: 10, t: 10, b: 22 };
    const all = visible.flatMap((s) => s.points).filter((p) => p[1] !== null);
    const xs = all.map((p) => p[0]), ys = all.map((p) => p[1]).concat(reference ? [reference.value] : []);
    const x0 = Math.min(...xs), x1 = Math.max(...xs, x0 + 1e-6);
    let y0 = min ?? Math.min(...ys), y1 = max ?? Math.max(...ys);
    if (min === undefined && max === undefined && y1 - y0 < 6) { const mid = (y0 + y1) / 2; y0 = mid - 3; y1 = mid + 3; }
    if (y1 <= y0) y1 = y0 + 1;
    const X = (v) => pad.l + (v - x0) / (x1 - x0) * (width - pad.l - pad.r);
    const Y = (v) => pad.t + (y1 - v) / (y1 - y0) * (height - pad.t - pad.b);
    const el = svg('svg', { width, height, viewBox: `0 0 ${width} ${height}`, role: 'img', 'aria-label': series.map((s) => s.name).join(', ') });
    const text = (x, y, value, anchor) => { const t = svg('text', { x, y, 'text-anchor': anchor, fill: INK, 'font-size': 11 }); t.textContent = value; return t; };
    const ticks = nice(y0, y1), tickDigits = ticks.every(Number.isInteger) ? 0 : ticks.every((v) => Number.isInteger(v * 10)) ? 1 : 2;
    for (const v of ticks) el.append(svg('line', { x1: pad.l, x2: width - pad.r, y1: Y(v), y2: Y(v), stroke: GRID }), text(pad.l - 6, Y(v) + 4, num(v, tickDigits), 'end'));
    el.append(text(pad.l, height - 5, xLabel(x0), 'start'), text(width - pad.r, height - 5, xLabel(x1), 'end'));
    if (reference) {
      el.append(svg('line', { x1: pad.l, x2: width - pad.r, y1: Y(reference.value), y2: Y(reference.value), stroke: INK, 'stroke-dasharray': '4 4' }),
        text(width - pad.r, Y(reference.value) - 5, reference.name, 'end'));
    }
    series.forEach((s, i) => {
      let path = '', pen = false;
      for (const [x, y] of s.points) {
        if (y === null || y === undefined) { pen = false; continue; }
        path += `${pen ? 'L' : 'M'}${X(x).toFixed(1)} ${Y(y).toFixed(1)}`;
        pen = true;
      }
      el.append(svg('path', { d: path, fill: 'none', stroke: SERIES[i], 'stroke-width': 2, 'stroke-linejoin': 'round', 'stroke-linecap': 'round' }));
      if (s.dots) for (const [x, y] of s.points) el.append(svg('circle', { cx: X(x), cy: Y(y), r: 4, fill: SERIES[i], stroke: '#0B1220', 'stroke-width': 2 }));
    });
    const hair = svg('line', { y1: pad.t, y2: height - pad.b, stroke: '#F4F8FF', 'stroke-opacity': 0.5, visibility: 'hidden' });
    el.append(hair);
    const move = (event) => {
      const box = el.getBoundingClientRect();
      const at = x0 + (event.clientX - box.left - pad.l) / (width - pad.l - pad.r) * (x1 - x0);
      const nearest = visible[0].points.reduce((a, b) => (Math.abs(b[0] - at) < Math.abs(a[0] - at) ? b : a));
      hair.setAttribute('x1', X(nearest[0]));
      hair.setAttribute('x2', X(nearest[0]));
      hair.setAttribute('visibility', 'visible');
      tip.replaceChildren(h('small', {}, xLabel(nearest[0])), ...series.map((s, i) => {
        const p = s.points.reduce((a, b) => (Math.abs(b[0] - nearest[0]) < Math.abs(a[0] - nearest[0]) ? b : a));
        return h('div', {}, h('i', { style: `background:${SERIES[i]}` }), h('strong', {}, `${num(p[1], digits)} ${unit}`), ` ${s.name}`);
      }));
      tip.hidden = false;
      tip.style.left = `${Math.min(width - 150, Math.max(0, X(nearest[0]) - 70))}px`;
    };
    const leave = () => { hair.setAttribute('visibility', 'hidden'); tip.hidden = true; };
    el.addEventListener('pointerdown', move);
    el.addEventListener('pointermove', move);
    el.addEventListener('pointerleave', leave);
    holder.replaceChildren(el);
  };
  requestAnimationFrame(draw);
  const details = h('details.tabla', {}, h('summary', {}, 'Ver como tabla'));
  root.append(details);
  details.addEventListener('toggle', () => {
    if (!details.open || details.querySelector('table')) return;
    const rows = visible[0].points.slice(-60);
    details.append(h('div.desliza', {}, h('table', {}, h('tr', {}, h('th', {}, xName), series.map((s) => h('th', {}, `${s.name}${unit ? ` (${unit})` : ''}`))),
      rows.map((row, i) => h('tr', {}, h('td', {}, xLabel(row[0])), series.map((s) => h('td', {}, num(s.points.slice(-60)[i]?.[1], digits))))))));
  });
  return root;
}

// Barras horizontales con valor directo. rows: [{ label, value, note, strong }]
export function bars(rows, { max = 1, format = (v) => num(v, 2), reference } = {}) {
  return h('div.barras', {}, rows.map((r) => h('div.barra', { title: r.note || '' },
    h('span.barra-nombre', {}, r.label),
    h('span.barra-pista', {}, h('i', { style: `width:${Math.max(0, Math.min(100, (r.value || 0) / max * 100))}%;opacity:${r.strong === false ? 0.45 : 1}` }),
      reference ? h('b', { style: `left:${reference / max * 100}%` }) : null),
    h('span.barra-valor', {}, r.value === null || r.value === undefined ? '–' : format(r.value)))),
  reference ? h('p.nota', {}, `La marca vertical es el azar (${format(reference)}).`) : null);
}

export function confusion(result, names = (c) => c) {
  const top = Math.max(1, ...result.confusion.flat());
  return h('div.desliza', {}, h('table.confusion', {},
    h('tr', {}, h('th', {}, 'Real \\ Estimado'), result.classes.map((c) => h('th', {}, names(c)))),
    result.confusion.map((row, i) => h('tr', {}, h('th', {}, names(result.classes[i])), row.map((v, j) => h('td', {
      style: `background:rgba(0,166,191,${(v / top * 0.75).toFixed(2)})`, class: i === j ? 'acierto' : '',
      title: `${names(result.classes[i])} estimado como ${names(result.classes[j])}: ${v}` }, v))))));
}

// Trazado compacto para el monitor: solo RSSI real recibido.
export function sparkline(samples, width, height, seconds = 60) {
  const usable = samples.filter((s) => s.ok && s.rx === 'xiaomi');
  const el = svg('svg', { width, height, viewBox: `0 0 ${width} ${height}`, 'aria-hidden': 'true' });
  if (usable.length < 2) return el;
  const end = usable[usable.length - 1].t, points = usable.filter((s) => s.t >= end - seconds);
  let low = Math.min(...points.map((s) => s.rssi)), high = Math.max(...points.map((s) => s.rssi));
  if (high - low < 6) { const mid = (low + high) / 2; low = mid - 3; high = mid + 3; }
  const d = points.map((s, i) => `${i ? 'L' : 'M'}${((s.t - end + seconds) / seconds * (width - 4) + 2).toFixed(1)} ${((high - s.rssi) / (high - low) * (height - 6) + 3).toFixed(1)}`).join('');
  el.append(svg('path', { d, fill: 'none', stroke: SERIES[0], 'stroke-width': 2, 'stroke-linejoin': 'round' }));
  return el;
}
