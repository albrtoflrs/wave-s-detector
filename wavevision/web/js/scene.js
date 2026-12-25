// Escena tridimensional: habitación, dispositivos, señal ilustrativa, zonas y edición táctil.
// La intensidad de los efectos sale de la medición real; su forma es una representación.
import * as T from '../vendor/three.js';
import { Avatar } from './avatar.js';
import { prefs } from './util.js';

const CYAN = 0x00e5ff, BLUE = 0x2563ff, ORANGE = 0xffaa00, GREEN = 0x00ff9d;
const GLSL_LINK = `
  float linkDist(vec3 p, vec3 a, vec3 b){ vec3 ab=b-a; float t=clamp(dot(p-a,ab)/max(dot(ab,ab),1e-4),0.0,1.0); return distance(p,a+ab*t); }`;

const TIERS = [
  { ratio: 1, particles: 0.25, shells: 1 },
  { ratio: 1.5, particles: 0.6, shells: 2 },
  { ratio: 2, particles: 1, shells: 3 },
];
const MAX_PARTICLES = 900;

export class RoomScene {
  constructor() {
    this.canvas = document.createElement('canvas');
    this.canvas.className = 'lienzo';
    this.canvas.setAttribute('aria-label', 'Habitación en tres dimensiones');
    this.renderer = new T.WebGLRenderer({ canvas: this.canvas, antialias: true, alpha: true, powerPreference: 'low-power' });
    this.scene = new T.Scene();
    this.camera = new T.PerspectiveCamera(42, 1, 0.05, 80);
    this.controls = new T.OrbitControls(this.camera, this.canvas);
    Object.assign(this.controls, { enableDamping: true, dampingFactor: 0.09, minDistance: 1, maxDistance: 30, maxPolarAngle: Math.PI * 0.495 });
    this.scene.add(new T.HemisphereLight(0xbfe9ff, 0x0b1220, 1.5));
    const sun = new T.DirectionalLight(0xffffff, 1.4);
    sun.position.set(3, 6, 2);
    this.scene.add(sun);
    this.static = new T.Group();
    this.dynamic = new T.Group();
    this.overlay = new T.Group();
    this.scene.add(this.static, this.dynamic, this.overlay);
    this.items = new Map();
    this.signal = { active: false, perturb: 0, strength: 0.5, level: 0, zone: null };
    this.shown = { perturb: 0, presence: 0 };
    this.time = 0;
    this.tier = 1;
    this.frames = { slow: 0, fast: 0, last: 0, fps: 0 };
    this.edit = null;
    this.selected = null;
    this.view = 'iso';
    this.canvas.addEventListener('pointerdown', (e) => this.pointerDown(e));
    this.canvas.addEventListener('pointermove', (e) => this.pointerMove(e));
    for (const name of ['pointerup', 'pointercancel']) this.canvas.addEventListener(name, (e) => this.pointerUp(e));
    this.canvas.addEventListener('webglcontextlost', (e) => { e.preventDefault(); this.lost = true; });
    this.canvas.addEventListener('webglcontextrestored', () => { this.lost = false; if (this.room) this.setRoom(this.room); });
    this.observer = new ResizeObserver(() => this.resize());
    this.loop = this.loop.bind(this);
    document.addEventListener('visibilitychange', () => { if (!document.hidden) this.wake(); });
  }

  // -- montaje ------------------------------------------------------------
  mount(parent) {
    if (this.canvas.parentNode !== parent) {
      this.observer.disconnect();
      parent.prepend(this.canvas);
      this.observer.observe(parent);
    }
    this.resize();
    this.wake();
  }

  unmount() {
    this.observer.disconnect();
    this.canvas.remove();
  }

  wake() {
    if (this.running || !this.canvas.isConnected || document.hidden) return;
    this.running = true;
    this.frames.last = 0;
    requestAnimationFrame(this.loop);
  }

  resize() {
    const box = this.canvas.parentNode?.getBoundingClientRect();
    if (!box?.width || !box.height) return;
    const auto = prefs.calidad === 'auto';
    const tier = TIERS[auto ? this.tier : Number(prefs.calidad)] || TIERS[1];
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, tier.ratio));
    this.renderer.setSize(box.width, box.height, false);
    this.camera.aspect = box.width / box.height;
    this.camera.updateProjectionMatrix();
    if (this.particles) this.particles.geometry.setDrawRange(0, Math.round(MAX_PARTICLES * tier.particles * prefs.particulas));
    this.shellCount = tier.shells;
  }

  at(x, y, z = 0) {
    return new T.Vector3(x - this.room.width / 2, z, y - this.room.length / 2);
  }

  // -- construcción -------------------------------------------------------
  clear(group) {
    group.traverse((o) => {
      o.geometry?.dispose();
      if (o.material) { o.material.map?.dispose(); o.material.dispose(); }
    });
    group.clear();
  }

  setRoom(room, keepCamera = false) {
    const first = !this.room;
    this.room = room;
    this.avatar?.dispose();
    this.avatar = null;
    for (const g of [this.static, this.dynamic, this.overlay]) this.clear(g);
    this.items.clear();
    this.buildShell();
    this.buildSignal();
    this.buildZones();
    for (const item of room.objects) this.buildObject(item);
    if (this.edit?.corners) this.buildCorners();
    this.applyPrefs();
    if (this.selected) this.select(this.selected, true);
    if (first || !keepCamera) this.setView(this.view, true);
    if (this.coverage) this.setCoverage(this.coverage);
    this.resize();
    this.wake();
  }

  line(points, color, opacity) {
    return new T.LineSegments(new T.BufferGeometry().setFromPoints(points),
      new T.LineBasicMaterial({ color, transparent: true, opacity, depthWrite: false }));
  }

  buildShell() {
    const { floor, height } = this.room;
    const shape = new T.Shape(floor.map(([x, y]) => new T.Vector2(x - this.room.width / 2, y - this.room.length / 2)));
    const geometry = new T.ShapeGeometry(shape);
    const p = geometry.attributes.position;
    for (let i = 0; i < p.count; i++) p.setXYZ(i, p.getX(i), 0, p.getY(i));
    const base = new T.Mesh(geometry, new T.MeshBasicMaterial({ color: 0x0a1630, transparent: true, opacity: 0.82, side: T.DoubleSide }));
    base.position.y = -0.012;
    this.static.add(base);
    this.floorGeometry = geometry;

    // Cuadrícula de 50 cm recortada a la forma del suelo.
    const lines = [];
    const cut = (value, axis) => {
      const hits = [];
      floor.forEach((a, i) => {
        const b = floor[(i + 1) % floor.length];
        if ((a[axis] > value) !== (b[axis] > value)) hits.push(a[1 - axis] + (b[1 - axis] - a[1 - axis]) * (value - a[axis]) / (b[axis] - a[axis]));
      });
      hits.sort((x, y) => x - y);
      for (let i = 0; i + 1 < hits.length; i += 2) {
        lines.push(axis ? this.at(hits[i], value) : this.at(value, hits[i]), axis ? this.at(hits[i + 1], value) : this.at(value, hits[i + 1]));
      }
    };
    for (let v = 0.5; v < this.room.width; v += 0.5) cut(v + 1e-6, 0);
    for (let v = 0.5; v < this.room.length; v += 0.5) cut(v + 1e-6, 1);
    this.grid = this.line(lines, 0x3b82c4, 0.22);
    this.static.add(this.grid);

    const area = floor.reduce((s, a, i) => { const b = floor[(i + 1) % floor.length]; return s + a[0] * b[1] - b[0] * a[1]; }, 0);
    this.walls = new T.Group();
    const edges = [], top = [];
    floor.forEach((a, i) => {
      const b = floor[(i + 1) % floor.length];
      const [p0, p1] = area > 0 ? [b, a] : [a, b];
      const quad = [this.at(...p0), this.at(...p1), this.at(...p1, height), this.at(...p0, height)];
      const g = new T.BufferGeometry().setFromPoints([quad[0], quad[1], quad[2], quad[0], quad[2], quad[3]]);
      // Solo se ve la cara interior: la pared más cercana a la cámara desaparece sola.
      this.walls.add(new T.Mesh(g, new T.MeshBasicMaterial({ color: 0x1c4a86, transparent: true, opacity: 0.3, side: T.BackSide, depthWrite: false })));
      edges.push(this.at(...a), this.at(...b), this.at(...a), this.at(...a, height));
      top.push(this.at(...a, height), this.at(...b, height));
    });
    this.static.add(this.walls);
    this.static.add(this.line(edges, CYAN, 0.55));
    this.ceiling = new T.Group();
    this.ceiling.add(this.line(top, CYAN, 0.5));
    const roof = new T.Mesh(geometry.clone(), new T.MeshBasicMaterial({ color: 0x123057, transparent: true, opacity: 0.25, side: T.DoubleSide, depthWrite: false }));
    roof.position.y = height;
    this.ceiling.add(roof);
    this.static.add(this.ceiling);
  }

  buildObject(item) {
    const group = new T.Group();
    const accent = { router: CYAN, xiaomi: GREEN, puerta: 0x7dd3fc, ventana: 0x93c5fd }[item.kind] || 0x5b86c4;
    const solid = (w, h, d, x = 0, y = 0, z = 0, color = 0x27446f, opacity = 0.62) => {
      const g = new T.BoxGeometry(w, h, d);
      const mesh = new T.Mesh(g, new T.MeshStandardMaterial({ color, transparent: true, opacity, roughness: 0.55, metalness: 0.15, emissive: accent, emissiveIntensity: 0.06 }));
      mesh.position.set(x, y + h / 2, z);
      const edge = new T.LineSegments(new T.EdgesGeometry(g), new T.LineBasicMaterial({ color: accent, transparent: true, opacity: 0.5 }));
      edge.position.copy(mesh.position);
      group.add(mesh, edge);
      return mesh;
    };
    const { w, d, h } = item;
    const legs = (height, t = 0.04) => { for (const sx of [-1, 1]) for (const sz of [-1, 1]) solid(t, height, t, sx * (w / 2 - t), 0, sz * (d / 2 - t)); };
    switch (item.kind) {
      case 'router':
        solid(w, h, d, 0, 0, 0, 0x10233f, 0.95);
        for (const [i, x] of [-0.45, -0.17, 0.17, 0.45].entries()) {
          const antenna = new T.Mesh(new T.CylinderGeometry(0.008, 0.011, 0.19, 8), new T.MeshStandardMaterial({ color: 0x8fbfe8, emissive: CYAN, emissiveIntensity: 0.35 }));
          antenna.position.set(x * w, h + 0.085, -d * 0.35);
          antenna.rotation.z = (i - 1.5) * -0.12;
          group.add(antenna);
        }
        break;
      case 'xiaomi': {
        solid(w, h, Math.max(d * 0.35, 0.01), 0, 0, 0, 0x0c1a2e, 1);
        const screen = new T.Mesh(new T.PlaneGeometry(w * 0.86, h * 0.9), new T.MeshBasicMaterial({ color: GREEN, transparent: true, opacity: 0.55, side: T.DoubleSide }));
        screen.position.set(0, h / 2, Math.max(d * 0.18, 0.006));
        group.add(screen);
        break;
      }
      case 'puerta':
        solid(0.05, h, d, -w / 2, 0, 0, 0x3d6ea8, 0.9);
        solid(0.05, h, d, w / 2, 0, 0, 0x3d6ea8, 0.9);
        solid(w + 0.05, 0.05, d, 0, h, 0, 0x3d6ea8, 0.9);
        solid(w - 0.06, h - 0.02, d * 0.5, 0, 0, 0, 0x2b5b94, 0.45);
        solid(0.03, 0.03, d * 1.8, w * 0.36, h * 0.48, 0, 0xbfe9ff, 1);
        break;
      case 'ventana':
        solid(w, h, d * 0.5, 0, 0, 0, 0x7ab8ff, 0.22);
        solid(0.03, h, d, 0, 0, 0, 0x7ab8ff, 0.8);
        break;
      case 'cama':
        solid(w, h * 0.5, d);
        solid(w * 0.96, h * 0.45, d * 0.96, 0, h * 0.5, 0, 0x3a5f94, 0.7);
        solid(w * 0.7, h * 0.18, d * 0.16, 0, h * 0.95, -d * 0.38, 0x6d95cc, 0.8);
        solid(w, h * 1.7, 0.05, 0, 0, -d / 2);
        break;
      case 'armario':
        solid(w, h, d);
        solid(0.012, h * 0.94, 0.012, 0, h * 0.03, d / 2, 0xbfe9ff, 0.8);
        break;
      case 'escritorio': case 'mesa':
        solid(w, 0.04, d, 0, h - 0.04, 0, 0x3a5f94, 0.8);
        legs(h - 0.04);
        break;
      case 'silla':
        solid(w, 0.05, d, 0, h * 0.48, 0, 0x3a5f94, 0.8);
        solid(w, h * 0.47, 0.04, 0, h * 0.53, -d / 2 + 0.02, 0x3a5f94, 0.7);
        legs(h * 0.48, 0.035);
        break;
      default:
        solid(w, h, d);
    }
    const hit = new T.Mesh(new T.BoxGeometry(Math.max(w, 0.45), Math.max(h, 0.45), Math.max(d, 0.45)), new T.MeshBasicMaterial());
    hit.position.y = h / 2;
    hit.visible = false;
    hit.userData.id = item.id;
    group.add(hit);
    group.position.copy(this.at(item.x, item.y, item.z));
    group.rotation.y = -item.rot * Math.PI / 180;
    group.userData.item = item;
    if (['router', 'xiaomi', 'puerta'].includes(item.kind)) {
      const label = this.label(item.name, accent);
      label.position.y = h + (item.kind === 'router' ? 0.34 : 0.17);
      group.add(label);
    }
    this.items.set(item.id, { group, hit, item });
    this.dynamic.add(group);
  }

  label(text, color) {
    const c = document.createElement('canvas');
    const g = c.getContext('2d');
    const font = '600 40px -apple-system, "SF Pro Text", Roboto, sans-serif';
    g.font = font;
    c.width = Math.ceil(g.measureText(text).width) + 44;
    c.height = 68;
    g.font = font;
    g.fillStyle = 'rgba(3,7,18,.78)';
    g.beginPath();
    if (g.roundRect) g.roundRect(1, 1, c.width - 2, 66, 18); else g.rect(1, 1, c.width - 2, 66);
    g.fill();
    g.strokeStyle = `#${new T.Color(color).getHexString()}88`;
    g.lineWidth = 2;
    g.stroke();
    g.fillStyle = '#F4F8FF';
    g.fillText(text, 22, 48);
    const map = new T.CanvasTexture(c);
    map.colorSpace = T.SRGBColorSpace;
    const sprite = new T.Sprite(new T.SpriteMaterial({ map, transparent: true, depthTest: false, sizeAttenuation: false }));
    sprite.userData.ratio = c.width / c.height;
    this.sizeLabel(sprite);
    sprite.renderOrder = 10;
    sprite.userData.label = true;
    return sprite;
  }

  // Tamaño constante en pantalla aunque cambie el ángulo de visión de la cámara.
  sizeLabel(sprite) {
    const size = 0.031 * Math.tan(this.camera.fov * Math.PI / 360) / Math.tan(21 * Math.PI / 180);
    sprite.scale.set(size * sprite.userData.ratio, size, 1);
  }

  buildSignal() {
    const router = this.room.objects.find((o) => o.kind === 'router');
    const phone = this.room.objects.find((o) => o.kind === 'xiaomi');
    const a = this.at(router.x, router.y, router.z + 0.12), b = this.at(phone.x, phone.y, phone.z + phone.h / 2);
    const u = this.uniforms = {
      time: { value: 0 }, a: { value: a }, b: { value: b }, perturb: { value: 0 }, presence: { value: 0 }, opacity: { value: 0.6 },
      glow: { value: 0.6 }, extent: { value: new T.Vector3(this.room.width / 2, this.room.height, this.room.length / 2) }, fresnel: { value: 0.25 },
      size: { value: 1 },
    };
    const shader = (vertexShader, fragmentShader, extra = {}) => new T.ShaderMaterial({
      uniforms: { ...u, ...extra }, vertexShader, fragmentShader, transparent: true, depthWrite: false, blending: T.AdditiveBlending, side: T.DoubleSide });
    const worldVertex = `varying vec3 w; varying vec3 n; varying vec3 v; void main(){ vec4 p=modelMatrix*vec4(position,1.0); w=p.xyz;
      n=normalize(mat3(modelMatrix)*normal); v=normalize(cameraPosition-w); gl_Position=projectionMatrix*viewMatrix*p; }`;

    this.floorWaves = new T.Mesh(this.floorGeometry.clone(), shader(worldVertex, `
      uniform float time, perturb, presence, opacity, glow; uniform vec3 a, b; varying vec3 w; ${GLSL_LINK}
      void main(){ vec3 fa=vec3(a.x,0.0,a.z), fb=vec3(b.x,0.0,b.z), p=vec3(w.x,0.0,w.z);
        float d=distance(p,fa); float near=exp(-pow(linkDist(p,fa,fb)/0.75,2.0))*perturb;
        float phase=d*11.0-time*3.2+near*2.6*sin(p.x*7.0+time*4.0)*sin(p.z*6.0-time*3.0);
        float ring=pow(0.5+0.5*sin(phase),5.0);
        float light=ring*(0.2+0.8*exp(-d*0.42))+near*0.5;
        vec3 color=mix(vec3(0.0,0.9,1.0),vec3(1.0,0.45,0.0),clamp(near*2.0,0.0,1.0));
        gl_FragColor=vec4(color*(0.6+glow),light*presence*opacity*0.75); }`));
    this.floorWaves.position.y = 0.012;

    this.shells = [0, 1, 2].map((i) => {
      const offset = { value: i / 3 };
      const mesh = new T.Mesh(new T.SphereGeometry(1, 40, 28), shader(`uniform float time; uniform float offset; uniform vec3 a;
        varying vec3 w; varying vec3 n; varying vec3 v; varying float age;
        void main(){ age=fract(time*0.16+offset); w=a+position*(0.05+age*6.5); n=normalize(position); v=normalize(cameraPosition-w);
          gl_Position=projectionMatrix*viewMatrix*vec4(w,1.0); }`, `
        uniform float presence, opacity, glow; uniform vec3 extent; varying vec3 w; varying vec3 n; varying vec3 v; varying float age;
        void main(){ if(abs(w.x)>extent.x||abs(w.z)>extent.z||w.y<0.0||w.y>extent.y) discard;
          float rim=pow(1.0-abs(dot(n,v)),2.6);
          gl_FragColor=vec4(vec3(0.1,0.65,1.0)*(0.5+glow),(0.03+rim*0.55)*(1.0-age)*(1.0-age)*presence*opacity); }`, { offset }));
      mesh.frustumCulled = false;
      return mesh;
    });

    // Primera zona de Fresnel a escala: donde un cuerpo altera más la señal, según la teoría.
    this.fresnel = new T.Mesh(new T.SphereGeometry(1, 36, 24), shader(worldVertex, `
      uniform float time, perturb, presence, opacity, glow; varying vec3 w; varying vec3 n; varying vec3 v;
      void main(){ float rim=pow(1.0-abs(dot(n,v)),1.8);
        vec3 color=mix(vec3(0.14,0.45,1.0),vec3(1.0,0.42,0.0),min(1.0,perturb*1.6));
        float pulse=1.0+perturb*0.5*sin(time*6.0+w.z*8.0);
        gl_FragColor=vec4(color*(0.7+glow),(0.05+rim*0.5)*presence*opacity*pulse); }`));
    this.fresnel.position.copy(a).add(b).multiplyScalar(0.5);
    this.fresnel.lookAt(b);
    this.linkLength = a.distanceTo(b);

    const seeds = new Float32Array(MAX_PARTICLES * 3);
    for (let i = 0; i < seeds.length; i++) seeds[i] = Math.random(); // solo decoración, no son datos
    const cloud = new T.BufferGeometry();
    cloud.setAttribute('position', new T.BufferAttribute(seeds, 3));
    this.particles = new T.Points(cloud, shader(`uniform float time, perturb, fresnel, size; uniform vec3 a, b; varying float k;
      void main(){ float t=fract(position.x+time*(0.05+0.05*position.y)); vec3 dir=normalize(b-a);
        vec3 s=normalize(cross(dir,vec3(0.0,1.0,0.001))); vec3 q=cross(s,dir);
        float r=sqrt(position.y)*fresnel*2.0*sqrt(max(t*(1.0-t),0.0))*(1.0+perturb*(0.5+0.8*sin(time*5.0+position.z*40.0)));
        float ang=position.z*6.2832+time*0.25; vec3 p=mix(a,b,t)+s*cos(ang)*r+q*sin(ang)*r; k=sin(t*3.1416);
        vec4 m=viewMatrix*vec4(p,1.0); gl_Position=projectionMatrix*m; gl_PointSize=size*(9.0+6.0*position.y)/max(-m.z,0.3); }`, `
      uniform float presence, perturb, opacity, glow; varying float k;
      void main(){ float d=length(gl_PointCoord-0.5); if(d>0.5) discard;
        gl_FragColor=vec4(mix(vec3(0.1,0.7,1.0),vec3(1.0,0.4,0.0),min(1.0,perturb*1.6))*(0.5+glow*0.7),smoothstep(0.5,0.0,d)*k*presence*(0.2+opacity*0.7)); }`));
    this.particles.frustumCulled = false;
    this.linkLine = new T.Line(new T.BufferGeometry().setFromPoints([a, b]), new T.LineBasicMaterial({ color: CYAN, transparent: true, opacity: 0.5 }));
    this.static.add(this.floorWaves, ...this.shells, this.fresnel, this.particles, this.linkLine);
    this.setFresnel(this.fresnelRadius || 0.25);
  }

  setFresnel(radius) {
    if (!radius) return;
    this.fresnelRadius = radius;
    if (!this.fresnel) return;
    this.fresnel.scale.set(radius, radius, this.linkLength / 2);
    this.uniforms.fresnel.value = radius;
  }

  buildZones() {
    this.zoneMeshes = new Map();
    this.zones = new T.Group();
    for (const zone of this.room.zones) {
      const g = new T.Group();
      const disc = new T.Mesh(new T.CircleGeometry(zone.r, 48), new T.MeshBasicMaterial({ color: BLUE, transparent: true, opacity: 0.1, side: T.DoubleSide, depthWrite: false }));
      const ring = new T.Mesh(new T.RingGeometry(zone.r - 0.02, zone.r, 64), new T.MeshBasicMaterial({ color: 0x6fa8ff, transparent: true, opacity: 0.5, side: T.DoubleSide, depthWrite: false }));
      disc.rotation.x = ring.rotation.x = -Math.PI / 2;
      ring.position.y = 0.002;
      g.add(disc, ring);
      g.position.copy(this.at(zone.x, zone.y, 0.02));
      const hit = new T.Mesh(new T.CylinderGeometry(zone.r, zone.r, 0.05, 20), new T.MeshBasicMaterial());
      hit.visible = false;
      hit.userData.id = `zona:${zone.id}`;
      g.add(hit);
      const label = this.label(zone.name, 0x6fa8ff);
      label.position.y = 0.05;
      label.userData.zoneLabel = true;
      // Si la zona se llama igual que su puerta, basta con la etiqueta de la puerta.
      label.userData.duplicate = this.room.objects.some((o) => o.name === zone.name);
      g.add(label);
      this.zones.add(g);
      this.zoneMeshes.set(zone.id, { group: g, disc, ring, zone, hit });
    }
    this.static.add(this.zones);
  }

  buildCorners() {
    this.cornerLine = null;
    this.cornerMeshes = this.room.floor.map(([x, y], i) => {
      const mesh = new T.Mesh(new T.SphereGeometry(0.13, 16, 12), new T.MeshBasicMaterial({ color: ORANGE, depthTest: false, transparent: true, opacity: 0.9 }));
      mesh.position.copy(this.at(x, y, 0.05));
      mesh.userData.id = `esquina:${i}`;
      mesh.renderOrder = 9;
      this.overlay.add(mesh);
      return mesh;
    });
  }

  setCoverage(map) {
    this.coverage = map;
    if (this.heat) { this.clear(this.heat); this.heat.removeFromParent(); this.heat = null; }
    if (!map || !this.room) return this.wake();
    const field = prefs.calorCampo;
    const [low, high] = field === 'rssi' ? [-85, -35] : [0, 4];
    this.heat = new T.Group();
    for (const cell of map.cells) {
      const value = cell[field];
      if (value === null || value === undefined) continue;
      const k = Math.min(1, Math.max(0, (value - low) / (high - low)));
      // Rampa de un solo tono: más claro significa más valor.
      const color = new T.Color().setHSL(0.53, 0.85, 0.14 + 0.58 * k);
      const size = map.cell * (cell.measured ? 0.94 : 0.6);
      const mesh = new T.Mesh(new T.PlaneGeometry(size, size), new T.MeshBasicMaterial({ color, transparent: true, opacity: cell.measured ? 0.85 : 0.38, side: T.DoubleSide, depthWrite: false }));
      mesh.rotation.x = -Math.PI / 2;
      mesh.position.copy(this.at(cell.x, cell.y, 0.03));
      this.heat.add(mesh);
      if (cell.measured) {
        const s = size / 2, c = [[-s, -s], [s, -s], [s, s], [-s, s]].map(([x, y]) => this.at(cell.x + x, cell.y + y, 0.035));
        this.heat.add(this.line([c[0], c[1], c[1], c[2], c[2], c[3], c[3], c[0]], 0xf4f8ff, 0.85));
      }
    }
    this.static.add(this.heat);
    this.applyPrefs();
    this.wake();
  }

  applyPrefs() {
    if (!this.room) return;
    this.grid.visible = prefs.cuadricula;
    this.walls.visible = prefs.paredes;
    this.ceiling.visible = prefs.techo;
    this.fresnel.visible = prefs.fresnel;
    this.zones.visible = prefs.zonas || Boolean(this.edit);
    this.floorWaves.visible = prefs.ondas && !prefs.calor;
    this.particles.visible = prefs.ondas;
    if (this.heat) this.heat.visible = prefs.calor;
    this.scene.traverse((o) => { if (o.userData.label) o.visible = prefs.etiquetas && (!o.userData.zoneLabel || (!o.userData.duplicate && (Boolean(this.edit) || prefs.zonas))); });
    this.resize();
    this.wake();
  }

  // -- datos en vivo --------------------------------------------------------
  update(state) {
    const last = state.acquisition?.receivers?.xiaomi?.last;
    const live = state.mode !== 'off' && !state.acquisition.paused && Boolean(last?.connected) && state.state !== 'sin_senal';
    this.signal = {
      active: live,
      // Solo a partir del nivel 2 el servidor autoriza a mostrar alteraciones.
      perturb: live && state.level >= 2 && state.score ? Math.min(1, 0.35 + (state.score / (state.threshold || 1) - 1) * 0.5) : 0,
      strength: last?.rssi ? Math.min(1, Math.max(0.15, (last.rssi + 90) / 50)) : 0.4,
      level: state.level, zone: state.zone, zoneP: state.zone_p,
    };
    this.setFresnel(state.link?.fresnel_m);
    this.updateAvatar();
    this.wake();
  }

  updateAvatar() {
    // Nivel 5: figura ilustrativa en el centro de la zona, con un área de incertidumbre igual a toda la zona.
    const { level, zone } = this.signal;
    const target = level >= 5 && zone ? this.zoneMeshes?.get(zone) : null;
    if (!target) {
      if (this.avatar) { this.avatar.group.removeFromParent(); this.avatar.dispose(); this.avatar = null; }
      return;
    }
    if (this.avatar?.zone === zone) return;
    // Al cambiar de zona aparece en la nueva: no se dibuja un recorrido que nadie ha medido.
    if (this.avatar) { this.avatar.group.removeFromParent(); this.avatar.dispose(); }
    this.avatar = new Avatar();
    this.avatar.zone = zone;
    this.avatar.pose = 'caminar';
    this.avatar.group.position.copy(target.group.position);
    this.scene.add(this.avatar.group);
  }

  // -- cámara -----------------------------------------------------------------
  setView(name, instant = false) {
    this.view = name;
    if (!this.room) return; // setRoom colocará la cámara al cargar la habitación
    const { width, length, height } = this.room;
    const span = Math.max(width, length, height);
    const aspect = this.camera.aspect || 1;
    const flat = name === 'plano';
    this.camera.fov = flat ? 14 : 42;
    this.camera.updateProjectionMatrix();
    this.scene.traverse((o) => { if (o.userData.label) this.sizeLabel(o); });
    const half = Math.tan(this.camera.fov * Math.PI / 360);
    const fit = (w, hh) => Math.max(hh / 2 / half, w / 2 / half / aspect) * 1.18;
    const target = new T.Vector3(0, flat || name === 'superior' ? 0 : height * (name === 'iso' ? 0.52 : 0.4), 0);
    let position;
    if (flat || name === 'superior') position = new T.Vector3(0, fit(width, length) + 0.01, 0.001);
    else if (name === 'lateral') position = new T.Vector3(fit(length, height) + width / 2, height * 0.55, 0.01);
    else { const r = fit(Math.hypot(width, length) * 0.97, height + span * 0.78); position = new T.Vector3(r * 0.56, r * 0.6, r * 0.62); }
    this.controls.enableRotate = !flat;
    this.controls.maxDistance = flat ? 90 : 30;
    this.camera.far = flat ? 200 : 80;
    this.controls.touches = flat ? { ONE: T.TOUCH.PAN, TWO: T.TOUCH.DOLLY_PAN } : { ONE: T.TOUCH.ROTATE, TWO: T.TOUCH.DOLLY_PAN };
    this.controls.mouseButtons = flat ? { LEFT: T.MOUSE.PAN, MIDDLE: T.MOUSE.DOLLY, RIGHT: T.MOUSE.PAN } : { LEFT: T.MOUSE.ROTATE, MIDDLE: T.MOUSE.DOLLY, RIGHT: T.MOUSE.PAN };
    this.tween = { from: this.camera.position.clone(), to: position, tf: this.controls.target.clone(), tt: target, k: instant ? 1 : 0 };
    this.wake();
  }

  center() {
    if (!this.room) return;
    this.tween = { from: this.camera.position.clone(), to: this.camera.position.clone().sub(this.controls.target), tf: this.controls.target.clone(), tt: new T.Vector3(), k: 0 };
    this.wake();
  }

  // -- edición táctil ---------------------------------------------------------
  setEdit(handlers) {
    this.edit = handlers;
    this.selected = null;
    this.clear(this.overlay);
    if (handlers?.corners) this.buildCorners();
    this.applyPrefs();
  }

  select(id, silent = false) {
    this.selected = id;
    if (this.outline) { this.outline.removeFromParent(); this.outline.geometry.dispose(); this.outline.material.dispose(); this.outline = null; }
    const entry = this.items.get(id) || this.zoneMeshes.get(id?.replace('zona:', ''));
    if (entry) {
      this.outline = new T.LineSegments(new T.EdgesGeometry(entry.hit.geometry), new T.LineBasicMaterial({ color: ORANGE, depthTest: false }));
      this.outline.position.copy(entry.hit.position);
      this.outline.renderOrder = 8;
      entry.group.add(this.outline);
    }
    if (!silent) this.edit?.onSelect?.(id);
    this.wake();
  }

  ray(event) {
    const box = this.canvas.getBoundingClientRect();
    const caster = new T.Raycaster();
    caster.setFromCamera(new T.Vector2((event.clientX - box.left) / box.width * 2 - 1, 1 - (event.clientY - box.top) / box.height * 2), this.camera);
    return caster;
  }

  onPlane(event, level) {
    const point = this.ray(event).ray.intersectPlane(new T.Plane(new T.Vector3(0, 1, 0), -level), new T.Vector3());
    return point && { x: point.x + this.room.width / 2, y: point.z + this.room.length / 2 };
  }

  pointerDown(event) {
    this.tween = null;
    if (!this.edit || !event.isPrimary) { this.drag = null; this.controls.enabled = true; return; }
    const caster = this.ray(event);
    let targets;
    if (this.edit.corners) targets = this.cornerMeshes;
    else if (this.edit.point) targets = [];
    else targets = [...this.items.values()].map((i) => i.hit);
    let hit = caster.intersectObjects(targets, false)[0];
    if (!hit && !this.edit.corners && !this.edit.point) hit = caster.intersectObjects([...this.zoneMeshes.values()].map((z) => z.hit), false)[0];
    const id = hit?.object.userData.id;
    this.press = { x: event.clientX, y: event.clientY, id };
    if (!id || (id !== this.selected && !this.edit.corners)) return;
    const level = hit.point.y;
    const from = this.onPlane(event, level);
    if (!from) return;
    const [kind, key] = id.split(':');
    const origin = kind === 'esquina' ? { x: this.room.floor[key][0], y: this.room.floor[key][1] }
      : kind === 'zona' ? this.zoneMeshes.get(key).zone : this.items.get(id).item;
    this.drag = { id, level, dx: origin.x - from.x, dy: origin.y - from.y, moved: false };
    this.controls.enabled = false;
    this.canvas.setPointerCapture?.(event.pointerId);
  }

  pointerMove(event) {
    if (!this.drag || !event.isPrimary) return;
    if (!this.drag.moved && Math.hypot(event.clientX - this.press.x, event.clientY - this.press.y) < 5) return;
    const p = this.onPlane(event, this.drag.level);
    if (!p) return;
    this.drag.moved = true;
    const snap = (v) => Math.round(v * 20) / 20;
    this.edit.onMove?.(this.drag.id, snap(p.x + this.drag.dx), snap(p.y + this.drag.dy), false);
  }

  pointerUp(event) {
    if (!event.isPrimary) return;
    const { drag, press } = this;
    this.drag = this.press = null;
    this.controls.enabled = true;
    if (!this.edit || !press) return;
    if (drag?.moved) return this.edit.onMove?.(drag.id, null, null, true);
    if (event.type === 'pointercancel' || Math.hypot(event.clientX - press.x, event.clientY - press.y) > 8) return;
    if (this.edit.point) {
      const p = this.onPlane(event, 0);
      if (p) this.edit.point(p.x, p.y);
    } else if (!this.edit.corners) this.select(press.id || null);
  }

  moveItem(id, x, y, rot) {
    const entry = this.items.get(id) || this.zoneMeshes.get(id.replace('zona:', ''));
    if (!entry) return;
    const y3 = entry.group.position.y;
    entry.group.position.copy(this.at(x, y));
    entry.group.position.y = y3;
    if (rot !== undefined) entry.group.rotation.y = -rot * Math.PI / 180;
    this.wake();
  }

  moveCorner(index, x, y) {
    this.cornerMeshes[index].position.copy(this.at(x, y, 0.05));
    if (this.cornerLine) { this.cornerLine.removeFromParent(); this.cornerLine.geometry.dispose(); this.cornerLine.material.dispose(); }
    const points = this.cornerMeshes.flatMap((m, i) => [m.position, this.cornerMeshes[(i + 1) % this.cornerMeshes.length].position]);
    this.cornerLine = this.line(points, ORANGE, 0.9);
    this.overlay.add(this.cornerLine);
    this.wake();
  }

  setMarker(x, y) {
    if (this.marker) { this.marker.removeFromParent(); this.marker.geometry.dispose(); this.marker.material.dispose(); this.marker = null; }
    if (x === undefined) return;
    this.marker = new T.Mesh(new T.RingGeometry(0.12, 0.18, 32), new T.MeshBasicMaterial({ color: GREEN, side: T.DoubleSide, depthTest: false, transparent: true }));
    this.marker.rotation.x = -Math.PI / 2;
    this.marker.position.copy(this.at(x, y, 0.06));
    this.marker.renderOrder = 9;
    this.scene.add(this.marker);
    this.wake();
  }

  // -- bucle --------------------------------------------------------------------
  loop(now) {
    if (!this.canvas.isConnected || document.hidden || this.lost) { this.running = false; return; }
    requestAnimationFrame(this.loop);
    const dt = Math.min(0.1, this.frames.last ? (now - this.frames.last) / 1000 : 0.016);
    this.adapt(now);
    this.frames.last = now;
    this.time += dt * prefs.velocidad;

    if (this.tween) {
      const t = this.tween;
      t.k = Math.min(1, t.k + dt * 2.4);
      const e = 1 - (1 - t.k) ** 3;
      this.camera.position.lerpVectors(t.from, t.to, e);
      this.controls.target.lerpVectors(t.tf, t.tt, e);
      if (t.k >= 1) this.tween = null;
    }
    this.controls.update();

    if (this.uniforms) {
      const ease = (from, to, rate) => from + (to - from) * Math.min(1, dt * rate);
      this.shown.perturb = ease(this.shown.perturb, this.signal.perturb, 3);
      this.shown.presence = ease(this.shown.presence, this.signal.active ? 0.35 + 0.65 * this.signal.strength : 0, 2.5);
      const u = this.uniforms;
      u.time.value = this.time;
      u.perturb.value = this.shown.perturb;
      u.presence.value = this.shown.presence;
      u.opacity.value = prefs.opacidad;
      u.glow.value = prefs.brillo;
      u.size.value = this.renderer.getPixelRatio() * 2.6;
      this.linkLine.material.opacity = 0.15 + 0.45 * this.shown.presence;
      this.linkLine.material.color.setHex(CYAN).lerp(new T.Color(ORANGE), this.shown.perturb);
      this.shells.forEach((s, i) => { s.visible = prefs.ondas && i < (this.shellCount || 1) && this.shown.presence > 0.01; });
      for (const [id, z] of this.zoneMeshes) {
        const lit = this.signal.level >= 4 && this.signal.zone === id;
        z.disc.material.opacity = ease(z.disc.material.opacity, lit ? 0.5 + 0.14 * Math.sin(this.time * 4) : 0.08, 5);
        z.disc.material.color.setHex(lit ? GREEN : BLUE);
        z.ring.material.color.setHex(lit ? GREEN : 0x6fa8ff);
        z.ring.material.opacity = lit ? 0.95 : 0.4;
      }
    }
    this.avatar?.update(dt);
    this.renderer.render(this.scene, this.camera);
  }

  adapt(now) {
    const f = this.frames;
    if (!f.last) return;
    const fps = 1000 / Math.max(1, now - f.last);
    f.fps = f.fps ? f.fps * 0.95 + fps * 0.05 : fps;
    if (prefs.calidad !== 'auto') return;
    f.slow = f.fps < 28 ? f.slow + 1 : 0;
    f.fast = f.fps > 54 ? f.fast + 1 : 0;
    if (f.slow > 60 && this.tier > 0) { this.tier -= 1; f.slow = 0; f.ceiling = this.tier; this.resize(); }
    // No se vuelve a subir a un nivel que ya resultó lento.
    if (f.fast > 600 && this.tier < Math.min(2, f.ceiling ?? 2)) { this.tier += 1; f.fast = 0; this.resize(); }
  }
}

// Vista previa independiente de los avatares: deja claro que no es una detección.
export class AvatarPreview {
  constructor(parent, pose) {
    this.renderer = new T.WebGLRenderer({ antialias: true, alpha: true });
    this.renderer.setPixelRatio(Math.min(2, window.devicePixelRatio || 1));
    const width = parent.clientWidth || 300, height = 300;
    this.renderer.setSize(width, height);
    parent.append(this.renderer.domElement);
    this.scene = new T.Scene();
    this.camera = new T.PerspectiveCamera(34, width / height, 0.1, 20);
    this.camera.position.set(1.4, 1.5, 3.2);
    this.camera.lookAt(0, 0.92, 0);
    this.avatar = new Avatar();
    this.avatar.pose = pose;
    const disc = new T.Mesh(new T.RingGeometry(0.5, 0.53, 64), new T.MeshBasicMaterial({ color: CYAN, transparent: true, opacity: 0.6, side: T.DoubleSide }));
    disc.rotation.x = -Math.PI / 2;
    this.scene.add(this.avatar.group, disc);
    let last = 0;
    const frame = (now) => {
      if (this.stopped) return;
      requestAnimationFrame(frame);
      this.avatar.update(Math.min(0.1, last ? (now - last) / 1000 : 0));
      last = now;
      this.avatar.group.rotation.y = now / 4000;
      this.renderer.render(this.scene, this.camera);
    };
    requestAnimationFrame(frame);
  }

  stop() {
    this.stopped = true;
    this.avatar.dispose();
    this.renderer.dispose();
    this.renderer.forceContextLoss();
  }
}
