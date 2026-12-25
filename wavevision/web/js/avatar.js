// Avatar humano original, anónimo y estilizado. Es una ILUSTRACIÓN: nunca una reconstrucción corporal.
import * as T from '../vendor/three.js';

const material = (color, opacity) => new T.ShaderMaterial({
  transparent: true, depthWrite: false, blending: T.AdditiveBlending,
  uniforms: { color: { value: new T.Color(color) }, time: { value: 0 }, opacity: { value: opacity } },
  vertexShader: `varying vec3 n; varying vec3 v; varying float y;
    void main(){ vec4 p = modelViewMatrix * vec4(position,1.0); n = normalize(normalMatrix*normal); v = normalize(-p.xyz);
      y = (modelMatrix*vec4(position,1.0)).y; gl_Position = projectionMatrix*p; }`,
  fragmentShader: `uniform vec3 color; uniform float time; uniform float opacity; varying vec3 n; varying vec3 v; varying float y;
    void main(){ float rim = pow(1.0-abs(dot(n,v)),1.6); float scan = 0.75+0.25*sin(y*90.0-time*4.0);
      gl_FragColor = vec4(color, (0.16+rim*0.95)*scan*opacity); }`,
});

export const POSES = { caminar: 'Caminar', de_pie: 'De pie', sentarse: 'Sentarse y levantarse', desplazarse: 'Desplazarse', detenerse: 'Detenerse' };

export class Avatar {
  constructor(color = '#00E5FF') {
    this.group = new T.Group();
    this.material = material(color, 1);
    this.pose = 'de_pie';
    this.t = 0;
    const m = this.material;
    const capsule = (r, l) => new T.Mesh(new T.CapsuleGeometry(r, l, 4, 10), m);
    this.body = new T.Group();
    this.group.add(this.body);
    const torso = capsule(0.15, 0.34); torso.scale.set(1.15, 1, 0.72); torso.position.y = 1.2;
    const hips = capsule(0.13, 0.08); hips.scale.set(1.1, 1, 0.8); hips.position.y = 0.93;
    const head = new T.Mesh(new T.SphereGeometry(0.115, 18, 14), m); head.scale.set(0.92, 1.15, 1); head.position.y = 1.65;
    this.body.add(torso, hips, head);
    const limb = (x, y, r, upper, lower) => {
      const root = new T.Group(); root.position.set(x, y, 0);
      const a = capsule(r, upper - r); a.position.y = -upper / 2; root.add(a);
      const joint = new T.Group(); joint.position.y = -upper; root.add(joint);
      const b = capsule(r * 0.82, lower - r); b.position.y = -lower / 2; joint.add(b);
      this.body.add(root);
      return { root, joint };
    };
    this.legs = [limb(-0.09, 0.9, 0.07, 0.43, 0.43), limb(0.09, 0.9, 0.07, 0.43, 0.43)];
    this.arms = [limb(-0.225, 1.4, 0.05, 0.29, 0.27), limb(0.225, 1.4, 0.05, 0.29, 0.27)];
  }

  update(dt) {
    this.t += dt;
    this.material.uniforms.time.value = this.t;
    const { legs, arms, body } = this;
    let stride = 0, sit = 0;
    if (this.pose === 'caminar' || this.pose === 'desplazarse') stride = 1;
    if (this.pose === 'detenerse') stride = Math.max(0, Math.cos(this.t * 0.8));
    if (this.pose === 'sentarse') sit = 0.5 - 0.5 * Math.cos(this.t * 1.3);
    const phase = this.t * 5.2;
    for (const [i, sign] of [[0, 1], [1, -1]]) {
      const swing = Math.sin(phase) * sign * stride;
      legs[i].root.rotation.x = -swing * 0.5 - sit * 1.5;
      legs[i].joint.rotation.x = Math.max(0, Math.sin(phase + (sign > 0 ? 1.2 : 4.34))) * 0.7 * stride + sit * 1.5;
      arms[i].root.rotation.x = swing * 0.45 - sit * 0.5;
      arms[i].root.rotation.z = -sign * 0.08;
      arms[i].joint.rotation.x = -0.25 - 0.2 * stride;
    }
    body.position.y = Math.abs(Math.cos(phase)) * 0.025 * stride - sit * 0.43 + Math.sin(this.t * 1.6) * 0.004;
    body.rotation.x = sit * 0.12 + stride * 0.04;
  }

  dispose() {
    this.group.traverse((o) => o.geometry?.dispose());
    this.material.dispose();
  }
}
