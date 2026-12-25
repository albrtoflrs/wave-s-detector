import { act, api, confirmar, date, fill, h, icon, num, sheet, toast } from '../util.js';
import { store } from '../store.js';
import { AvatarPreview } from '../scene.js';
import { POSES } from '../avatar.js';

export default function settings(root) {
  const body = h('div');
  fill(root, h('header.titulo', {}, h('h1', {}, 'Configuración')), body);

  async function load() {
    const [{ config }, { profiles, active }, { devices }] = await Promise.all([api('config'), api('profiles'), api('devices')]);
    const set = async (changes) => { await api('config', changes); toast('Guardado.', 'ok'); };
    const number = (key, label, props, scale = 1) => h('label.campo', {}, label, h('input', { type: 'number', inputmode: 'decimal', value: String(config[key] / scale), ...props, onchange: act(async (e) => { await set({ [key]: Number(e.target.value) * scale }); }) }));
    const toggle = (key, label) => h('label.interruptor', {}, label, h('input', { type: 'checkbox', checked: config[key], onchange: act(async (e) => { await set({ [key]: e.target.checked }); }) }));
    const sens = h('output', {}, num(config.sensitivity * 100));

    fill(body,
      h('section.panel', {}, h('h2', {}, 'Detección'), h('label.deslizador', {}, h('span', {}, 'Sensibilidad ', sens), h('input', { type: 'range', min: 0, max: 1, step: 0.05, value: String(config.sensitivity), oninput: (e) => { sens.textContent = num(e.target.value * 100); }, onchange: act(async (e) => { await set({ sensitivity: Number(e.target.value) }); }) })),
        h('p.nota', {}, 'Más sensibilidad detecta más y se equivoca más. Al cambiarla hay que repetir la prueba ciega.'),
        h('div.campos', {}, number('window_s', 'Ventana mínima (s)', { min: 6, max: 30 }), number('poll_hz', 'Consultas por segundo', { min: 0.2, max: 5, step: 0.1 })),
        h('label.campo', {}, 'Fuente de la señal', h('select', { onchange: act(async (e) => { await set({ source: e.target.value }); }) }, [['auto', 'Automática'], ['termux', 'Termux:API'], ['app', 'App WaveVision Sensor'], ['proc', 'Controlador (/proc)']].map(([v, t]) => h('option', { value: v, selected: config.source === v }, t))))),

      h('section.panel', {}, h('h2', {}, 'Perfiles de calibración'), h('p.suave', {}, 'Un perfil por cada sitio donde pongas el Xiaomi.'), h('ul.lista', {}, profiles.map((p) => h('li', {}, h('div', {}, h('strong', {}, p.name), h('small', {}, `${p.position || 'Sin descripción'}, ${p.recordings} grabaciones`)),
        h('div.fila', {}, p.id === active ? h('span.etiqueta.bien', {}, 'Activo') : h('button.boton.mini', { onclick: act(async () => { await set({ active_profile: p.id }); await load(); }) }, 'Usar'),
          h('button.icono', { 'aria-label': 'Borrar perfil', onclick: act(async () => { if (await confirmar('Borrar perfil', `Se borrarán «${p.name}», sus ${p.recordings} grabaciones y sus modelos.`, 'Borrar', true)) { await api(`profiles/${p.id}`, undefined, 'DELETE'); await load(); } }) }, icon('borrar', 18)))))),
      h('button.boton', { onclick: newProfile }, icon('sumar', 16), 'Nuevo perfil')),

      h('section.panel', {}, h('h2', {}, 'Apagado y protección'), h('div.campos', {}, number('viewer_timeout_min', 'Apagar sin visor (min, 0 = nunca)', { min: 0, max: 240 }), number('min_battery_pct', 'Batería mínima (%)', { min: 0, max: 90 }), number('max_temp_c', 'Temperatura máxima (°C)', { min: 35, max: 60 }))),

      h('section.panel', {}, h('h2', {}, 'Medición auxiliar'), toggle('link_probe', 'Medir la latencia con el router'), h('label.campo', {}, 'Dirección del router', h('input', { inputmode: 'decimal', placeholder: '192.168.1.1', value: config.router_ip, onchange: act(async (e) => { await set({ router_ip: e.target.value.trim() }); }) })),
        h('p.nota', {}, 'Experimental. Envía dos pings por segundo solo a tu router. Se aplica al volver a iniciar.')),

      h('section.panel', {}, h('h2', {}, 'Dispositivos vinculados'), h('ul.lista', {}, devices.map((d) => h('li', {}, h('div', {}, h('strong', {}, d.label), h('small', {}, `${d.role === 'visor' ? 'Ve y controla' : 'Solo envía mediciones'}, desde ${date(d.created)}`)),
        h('button.boton.mini', { onclick: act(async () => { await api('devices/revoke', { id: d.id }); await load(); }) }, 'Quitar')))),
      h('div.fila', {}, h('button.boton', { onclick: act(shortcut) }, 'iPhone como receptor'), h('button.boton.peligro', { onclick: act(async () => { if (await confirmar('Desvincular todo', 'Todos los dispositivos, incluido este, tendrán que volver a vincularse.', 'Desvincular', true)) await api('devices/revoke', {}); }) }, 'Desvincular todos'))),

      h('section.panel', {}, h('h2', {}, 'Avatares'), h('p.suave', {}, 'Vista previa de las figuras ilustrativas. En el monitor solo aparecen si la localización por zonas supera las pruebas.'), h('button.boton', { onclick: preview }, 'Ver avatares')),

      h('section.panel', {}, h('h2', {}, 'Tus datos'), h('p.suave', {}, 'Todo está guardado en el Xiaomi y no sale de tu red.'), h('div.fila', {}, h('a.boton', { href: '/api/export', download: '' }, 'Exportar todo'),
        h('button.boton.peligro', { onclick: act(async () => { if (await confirmar('Borrar todos los datos', 'Se eliminarán grabaciones, modelos, sesiones, mapas y habitaciones. No se puede deshacer.', 'Borrar todo', true)) { await api('wipe', { confirm: 'BORRAR' }); toast('Datos borrados.', 'ok'); await load(); } }) }, 'Borrar todo'))),

      h('section.panel', {}, h('h2', {}, 'Servidor'), h('div.campos', {}, number('port', 'Puerto (al reiniciar)', { min: 1024, max: 65535 })), h('button.boton.peligro', { onclick: act(async () => { if (await confirmar('Apagar servidor', 'Para volver a usarlo tendrás que ejecutar ./start.sh en el Xiaomi.', 'Apagar', true)) await api('control', { action: 'apagar' }); }) }, icon('apagar', 18), 'Apagar servidor'),
        h('p.nota', {}, `WaveVision 3D ${store.state?.version || ''}. La conexión va sin cifrar por tu red local: úsala solo en tu propia WiFi.`)));
  }

  function newProfile() {
    const name = h('input', { maxlength: '40', placeholder: 'Mesilla' }), position = h('input', { maxlength: '60', placeholder: 'Junto a la puerta 3, a 1 m' });
    const dialog = sheet('Nuevo perfil', [h('label.campo', {}, 'Nombre', name), h('label.campo', {}, 'Dónde está el Xiaomi', position), h('button.boton.principal', { onclick: act(async () => { await api('profiles', { name: name.value, position: position.value }); dialog.close(); await load(); }) }, 'Crear y usar')]);
  }

  async function shortcut() {
    const { token } = await api('receivers/token', { label: 'Atajos del iPhone' });
    const copy = (text) => h('button.copiable', { onclick: act(async () => {
      if (navigator.clipboard) { await navigator.clipboard.writeText(text); toast('Copiado.', 'ok'); } else toast('Mantén pulsado el texto para copiarlo.');
    }) }, text);
    sheet('iPhone como segundo receptor', [
      h('p.suave', {}, 'La app Atajos (iOS 17 o posterior) puede leer el RSSI del iPhone, algo que Safari no permite. El iPhone tiene que quedarse quieto y con la pantalla encendida, así que no podrás llevarlo en la mano.'),
      h('ol.instrucciones', {}, h('li', {}, 'Crea un atajo con «Repetir» 200 veces.'), h('li', {}, 'Dentro, añade «Obtener detalles de la red», elige Wi‑Fi y RSSI.'),
        h('li', {}, 'Añade «Obtener contenido de URL» con esta dirección:', copy(`${location.origin}/api/ingest`)), h('li', {}, 'Método POST. En Cabeceras añade Authorization con este valor:', copy(`Bearer ${token}`)),
        h('li', {}, 'En Cuerpo, JSON con dos textos: receiver = iphone, y rssi = el resultado de «Detalles de la red».'), h('li', {}, 'Inicia la detección y ejecuta el atajo. Aparecerá «iphone» en el Laboratorio.')),
      h('p.aviso-panel', {}, icon('aviso', 17), 'Sin validar en un iPhone real. El token se muestra solo ahora y únicamente permite enviar mediciones.')], { onClose: () => load().catch(() => {}) });
  }

  function preview() {
    const holder = h('div.previa');
    let current = null;
    const show = (pose) => { current?.stop(); holder.replaceChildren(h('b', {}, 'ILUSTRACIÓN. NO ES UNA DETECCIÓN')); current = new AvatarPreview(holder, pose); };
    sheet('Avatares', [holder, h('div.rejilla', {}, Object.entries(POSES).map(([id, name]) => h('button.boton.mini', { onclick: () => { current.avatar.pose = id; } }, name)))], { onClose: () => current?.stop() });
    show('caminar');
  }

  load().catch((e) => toast(e.message, 'error'));
}
