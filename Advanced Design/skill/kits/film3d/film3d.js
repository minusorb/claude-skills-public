// film3d.js: a seek-safe Three.js FILM (whole scenes, cuts, camera moves, styles, atmosphere), no Blender.
// Every frame is a pure function of t: render.mjs seeks any frame in any order and gets the same pixels.
// Usage (ES module, see README.md and examples/typewriter/index.html):
//   import * as F from 'file:///<home>/.claude/skills/advanced-design/kits/film3d/film3d.js';
//   const film = F.film({ canvas, width: 1080, height: 1920, duration: 20, fps: 30 });
//   const m = film.mesh(geometry, { color: '#7a1f2b', rough: 0.4, map }); film.scene.add(m);
//   film.frame((t, film) => { film.style = t < 3 ? 'raw' : 'cinematic'; film.cam(...); });
//   await film.ready();
// Styles: raw (blockout: flat light, no maps, no post), cinematic (PBR, ACES, shadows, DoF, bloom, grade, grain),
// toon (cel shading, ink outlines, posterize), clay (matte single-hue, soft light), noir (b/w, hard key, heavy grain).
// Rules: no Math.random, no Date, no requestAnimationFrame. Use F.rng(seed) and F.noise(x).

import * as THREE from '../motionmaxxing/runtime/hero3d/vendor/three.module.js';
import { RoomEnvironment } from '../motionmaxxing/runtime/hero3d/vendor/addons/environments/RoomEnvironment.js';
import { RoundedBoxGeometry } from '../motionmaxxing/runtime/hero3d/vendor/addons/geometries/RoundedBoxGeometry.js';
import { EffectComposer } from '../motionmaxxing/runtime/hero3d/vendor/addons/postprocessing/EffectComposer.js';
import { RenderPass } from '../motionmaxxing/runtime/hero3d/vendor/addons/postprocessing/RenderPass.js';
import { BokehPass } from '../motionmaxxing/runtime/hero3d/vendor/addons/postprocessing/BokehPass.js';
import { UnrealBloomPass } from '../motionmaxxing/runtime/hero3d/vendor/addons/postprocessing/UnrealBloomPass.js';
import { ShaderPass } from '../motionmaxxing/runtime/hero3d/vendor/addons/postprocessing/ShaderPass.js';
import { OutputPass } from '../motionmaxxing/runtime/hero3d/vendor/addons/postprocessing/OutputPass.js';

export { THREE, RoundedBoxGeometry };

/* ---------- deterministic helpers ---------- */
export function rng(seed = 1) {
  let s = seed >>> 0 || 1;
  return () => ((s = (s * 1664525 + 1013904223) >>> 0) / 4294967296);
}
const hash = (n) => { const x = Math.sin(n * 127.1 + 311.7) * 43758.5453; return x - Math.floor(x); };
export function noise(x) { const i = Math.floor(x), f = x - i, u = f * f * (3 - 2 * f); return hash(i) * (1 - u) + hash(i + 1) * u; }
export function fbm(x, oct = 3) { let a = 0, w = 0.5, s = 0; for (let i = 0; i < oct; i++) { a += w * noise(x); s += w; x *= 2.03; w *= 0.5; } return a / s; }
export const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
export const lerp = (a, b, k) => a + (b - a) * k;
export const smooth = (a, b, x) => { const k = clamp((x - a) / (b - a)); return k * k * (3 - 2 * k); };
export const ease = {
  linear: (k) => k,
  inOut: (k) => k * k * (3 - 2 * k),
  out: (k) => 1 - Math.pow(1 - k, 3),
  in: (k) => k * k * k,
  expoOut: (k) => (k >= 1 ? 1 : 1 - Math.pow(2, -10 * k)),
  whip: (k) => (k < 0.5 ? 16 * k ** 5 : 1 - Math.pow(-2 * k + 2, 5) / 2),
};
// keyframes: [[t, value(s)], ...]; value may be a number or an array; e = ease name per segment end
export function kf(keys, t, e = 'inOut') {
  if (t <= keys[0][0]) return keys[0][1];
  for (let i = 1; i < keys.length; i++) {
    const [t1, v1, e1] = keys[i];
    if (t <= t1) {
      const [t0, v0] = keys[i - 1];
      const k = (ease[e1 || e] || ease.inOut)((t - t0) / (t1 - t0));
      return Array.isArray(v0) ? v0.map((a, j) => lerp(a, v1[j], k)) : lerp(v0, v1, k);
    }
  }
  return keys[keys.length - 1][1];
}
// which shot is live at t: shots = [{at, ...}], sorted by at
export function shotAt(shots, t) { let s = shots[0]; for (const x of shots) if (t >= x.at) s = x; return s; }

/* ---------- textures drawn in canvas (seeded, made once) ---------- */
export function canvasTex(w, h, draw, { srgb = true, repeat = null } = {}) {
  const c = document.createElement('canvas'); c.width = w; c.height = h;
  draw(c.getContext('2d'), w, h);
  const tx = new THREE.CanvasTexture(c);
  if (srgb) tx.colorSpace = THREE.SRGBColorSpace;
  tx.anisotropy = 8;
  if (repeat) { tx.wrapS = tx.wrapT = THREE.RepeatWrapping; tx.repeat.set(repeat[0], repeat[1]); }
  tx.userData.canvas = c;
  return tx;
}
export function woodTex(seed = 3, base = '#6b3f22', dark = '#3b2010', w = 1024, h = 1024) {
  const r = rng(seed);
  return canvasTex(w, h, (g) => {
    g.fillStyle = base; g.fillRect(0, 0, w, h);
    for (let y = 0; y < h; y++) {
      const v = 0.5 + 0.5 * Math.sin(y * 0.045 + 6 * fbm(y * 0.008 + 3) + 2 * fbm(y * 0.05));
      g.fillStyle = dark; g.globalAlpha = 0.08 + 0.5 * v * v; g.fillRect(0, y, w, 1);
    }
    g.globalAlpha = 1;
    for (let i = 0; i < 2600; i++) { // pores and streaks
      const x = r() * w, y = r() * h, l = 10 + r() * 70;
      g.fillStyle = r() < 0.5 ? 'rgba(20,8,2,0.18)' : 'rgba(255,220,170,0.05)';
      g.fillRect(x, y, l, 1);
    }
  });
}
export function plasterTex(seed = 5, base = '#b9a58c', w = 512, h = 512) {
  const r = rng(seed);
  return canvasTex(w, h, (g) => {
    g.fillStyle = base; g.fillRect(0, 0, w, h);
    for (let i = 0; i < 9000; i++) {
      const s = 1 + r() * 3; g.fillStyle = `rgba(${r() < 0.5 ? '255,245,230' : '60,40,20'},${0.02 + r() * 0.05})`;
      g.fillRect(r() * w, r() * h, s, s);
    }
  });
}
// window blinds cookie for a SpotLight.map: bright slats with soft edges
export function blindsTex(slats = 9, duty = 0.55, w = 512, h = 512) {
  return canvasTex(w, h, (g) => {
    g.fillStyle = '#000'; g.fillRect(0, 0, w, h);
    const grd = g.createRadialGradient(w / 2, h / 2, 0, w / 2, h / 2, w / 2);
    grd.addColorStop(0, 'rgba(255,255,255,1)'); grd.addColorStop(0.75, 'rgba(255,255,255,0.9)'); grd.addColorStop(1, 'rgba(255,255,255,0)');
    const step = h / slats;
    for (let i = 0; i < slats; i++) {
      const y0 = i * step, hh = step * duty;
      const lg = g.createLinearGradient(0, y0, 0, y0 + hh);
      lg.addColorStop(0, 'rgba(255,255,255,0)'); lg.addColorStop(0.18, '#fff'); lg.addColorStop(0.82, '#fff'); lg.addColorStop(1, 'rgba(255,255,255,0)');
      g.fillStyle = lg; g.fillRect(0, y0, w, hh);
    }
    g.globalCompositeOperation = 'destination-in'; g.fillStyle = grd; g.fillRect(0, 0, w, h);
    g.globalCompositeOperation = 'source-over';
  });
}

/* ---------- style rig ---------- */
const TOON_RAMP = (() => {
  const d = new Uint8Array([60, 60, 60, 255, 150, 150, 150, 255, 255, 255, 255, 255]);
  const t = new THREE.DataTexture(d, 3, 1, THREE.RGBAFormat); t.minFilter = t.magFilter = THREE.NearestFilter; t.needsUpdate = true; return t;
})();
const OUTLINE_MAT = new THREE.ShaderMaterial({
  uniforms: { uW: { value: 0.012 }, uC: { value: new THREE.Color('#1a1210') } },
  vertexShader: `uniform float uW; void main(){ vec4 mv = modelViewMatrix * vec4(position,1.); vec3 n = normalize(normalMatrix*normal); mv.xyz += n * uW * -mv.z; gl_Position = projectionMatrix*mv; }`,
  fragmentShader: `uniform vec3 uC; void main(){ gl_FragColor = vec4(uC,1.); }`,
  side: THREE.BackSide,
});
const desat = (c, k) => { const l = c.r * 0.3 + c.g * 0.59 + c.b * 0.11; return new THREE.Color(lerp(c.r, l, k), lerp(c.g, l, k), lerp(c.b, l, k)); };

const GRADE = {
  uniforms: {
    tDiffuse: { value: null }, uSeed: { value: 0 }, uGrain: { value: 0.05 }, uVig: { value: 0.35 }, uCA: { value: 0.0015 },
    uLift: { value: new THREE.Vector3(0.0, 0.0, 0.0) }, uGain: { value: new THREE.Vector3(1, 1, 1) }, uSat: { value: 1 },
    uPoster: { value: 0 }, uFade: { value: 0 }, uFlash: { value: 0 }, uMono: { value: 0 }, uRes: { value: new THREE.Vector2(1, 1) },
  },
  vertexShader: `varying vec2 vUv; void main(){ vUv=uv; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.); }`,
  fragmentShader: `
    uniform sampler2D tDiffuse; uniform float uSeed,uGrain,uVig,uCA,uSat,uPoster,uFade,uFlash,uMono; uniform vec3 uLift,uGain; uniform vec2 uRes; varying vec2 vUv;
    float h(vec2 p){ return fract(sin(dot(p, vec2(12.9898,78.233)) + uSeed*7.13) * 43758.5453); }
    void main(){
      vec2 d = vUv - 0.5;
      vec3 c = vec3(texture2D(tDiffuse, vUv - d*uCA).r, texture2D(tDiffuse, vUv).g, texture2D(tDiffuse, vUv + d*uCA).b);
      c = c*uGain + uLift*(1.0-c);
      float l = dot(c, vec3(0.2126,0.7152,0.0722));
      c = mix(vec3(l), c, uSat);
      c = mix(c, vec3(l), uMono);
      if (uPoster > 0.5) c = floor(c*uPoster + 0.5)/uPoster;
      c *= 1.0 - uVig * smoothstep(0.25, 0.85, length(d*vec2(uRes.x/uRes.y,1.0)*1.2));
      c += (h(vUv*uRes) - 0.5) * uGrain;
      c = mix(c, vec3(1.0, 0.97, 0.92), uFlash);
      c *= 1.0 - uFade;
      gl_FragColor = vec4(c, 1.0);
    }`,
};

export const STYLES = {
  raw: { tone: THREE.NoToneMapping, exposure: 1, shadows: false, bloom: 0, dof: 0, grain: 0, vig: 0, ca: 0, sat: 1, poster: 0, mono: 0, lift: [0, 0, 0], gain: [1, 1, 1], outline: false, env: 0 },
  cinematic: { tone: THREE.ACESFilmicToneMapping, exposure: 1.05, shadows: true, bloom: 0.35, dof: 1, grain: 0.045, vig: 0.42, ca: 0.0018, sat: 1.04, poster: 0, mono: 0, lift: [0.035, 0.022, 0.03], gain: [1.06, 1.0, 0.9], outline: false, env: 0.35 },
  toon: { tone: THREE.NoToneMapping, exposure: 1, shadows: true, bloom: 0, dof: 0, grain: 0, vig: 0.1, ca: 0, sat: 1.2, poster: 0, mono: 0, lift: [0, 0, 0], gain: [1, 1, 1], outline: true, env: 0 },
  clay: { tone: THREE.ACESFilmicToneMapping, exposure: 1.15, shadows: true, bloom: 0, dof: 0.6, grain: 0.02, vig: 0.25, ca: 0, sat: 0.85, poster: 0, mono: 0, lift: [0.02, 0.02, 0.02], gain: [1, 0.98, 0.95], outline: false, env: 0.2 },
  noir: { tone: THREE.ACESFilmicToneMapping, exposure: 1.1, shadows: true, bloom: 0.2, dof: 1, grain: 0.09, vig: 0.6, ca: 0.001, sat: 1, poster: 0, mono: 1, lift: [0.0, 0.0, 0.0], gain: [1.15, 1.15, 1.15], outline: false, env: 0.2 },
};

/* ---------- the film ---------- */
export function film({ canvas, width = 1920, height = 1080, duration = 10, fps = 30, fov = 35, background = '#0d0a08' }) {
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, preserveDrawingBuffer: true, powerPreference: 'high-performance' });
  renderer.setPixelRatio(1); renderer.setSize(width, height, false);
  renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  const scene = new THREE.Scene(); scene.background = new THREE.Color(background);
  const camera = new THREE.PerspectiveCamera(fov, width / height, 0.05, 200);
  const pmrem = new THREE.PMREMGenerator(renderer);
  const envTex = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;

  const composer = new EffectComposer(renderer); composer.setPixelRatio(1); composer.setSize(width, height);
  const renderPass = new RenderPass(scene, camera);
  const bokeh = new BokehPass(scene, camera, { focus: 5, aperture: 0.002, maxblur: 0.01 });
  const bloom = new UnrealBloomPass(new THREE.Vector2(width, height), 0.25, 0.5, 0.93);
  const grade = new ShaderPass(GRADE); grade.uniforms.uRes.value.set(width, height);
  composer.addPass(renderPass); composer.addPass(bokeh); composer.addPass(bloom); composer.addPass(new OutputPass()); composer.addPass(grade);

  const meshes = [], styleLights = [];
  let frameFn = () => {}, pending = [];
  const f = {
    THREE, scene, camera, renderer, width, height, duration, fps, style: 'cinematic',
    post: { focus: 5, aperture: 0.002, maxblur: 0.012, flash: 0, fade: 0, bloom: null, grain: null, outline: 0.012 },
    events: [],
    // a mesh with one material per style (toonFlat: unlit in toon, for paper and screens); spec: {color, rough, metal, map, emissive, emissiveIntensity, transparent, opacity, side, toon:'#hex', clay:'#hex', castShadow, receiveShadow, outline}
    mesh(geo, spec = {}) {
      const m = new THREE.Mesh(geo, null);
      m.castShadow = spec.castShadow !== false; m.receiveShadow = spec.receiveShadow !== false;
      const col = new THREE.Color(spec.color || '#999');
      const common = { transparent: !!spec.transparent, opacity: spec.opacity ?? 1, side: spec.side ?? THREE.FrontSide };
      const emi = spec.emissive ? new THREE.Color(spec.emissive) : new THREE.Color(0);
      const mats = {
        raw: new THREE.MeshLambertMaterial({ color: desat(col, 0.35), ...common, map: spec.rawMap || null, emissive: emi, emissiveIntensity: (spec.emissiveIntensity ?? 0) * 0.5 }),
        cinematic: new THREE.MeshPhysicalMaterial({ color: col, roughness: spec.rough ?? 0.6, metalness: spec.metal ?? 0, map: spec.map || null, roughnessMap: spec.roughMap || null, bumpMap: spec.bump || null, bumpScale: spec.bumpScale ?? 1, clearcoat: spec.clearcoat ?? 0, clearcoatRoughness: spec.clearcoatRough ?? 0.3, emissive: emi, emissiveIntensity: spec.emissiveIntensity ?? 0, emissiveMap: spec.emissiveMap || null, ...common }),
        toon: spec.toonFlat ? new THREE.MeshBasicMaterial({ color: new THREE.Color(spec.toon || '#ffffff'), map: spec.toonMap || spec.map || null, ...common })
          : new THREE.MeshToonMaterial({ color: new THREE.Color(spec.toon || spec.color || '#999'), gradientMap: TOON_RAMP, map: spec.toonMap || null, emissive: emi, emissiveIntensity: (spec.emissiveIntensity ?? 0) * 0.6, ...common }),
        clay: new THREE.MeshStandardMaterial({ color: new THREE.Color(spec.clay || '#d8cbbd'), roughness: 0.95, metalness: 0, map: spec.clayMap || null, ...common }),
      };
      mats.noir = mats.cinematic;
      m.userData.mats = mats; m.userData.spec = spec;
      m.material = mats.cinematic;
      if (spec.outline !== false && !spec.transparent) {
        const o = new THREE.Mesh(geo, OUTLINE_MAT); o.castShadow = o.receiveShadow = false; o.visible = false; o.userData.isOutline = true; m.add(o); m.userData.outline = o;
      }
      meshes.push(m);
      return m;
    },
    // a light that only exists in some styles: f.light(new THREE.SpotLight(...), {cinematic: 1, toon: 0.8}) (values = intensity multipliers)
    light(l, per = {}) { l.userData.base = l.intensity; l.userData.per = per; styleLights.push(l); scene.add(l); if (l.target) scene.add(l.target); return l; },
    cam(pos, look, fovv) { camera.position.set(...pos); camera.lookAt(...look); if (fovv) { camera.fov = fovv; camera.updateProjectionMatrix(); } },
    mark(t, type, label) { f.events.push({ t, frame: Math.round(t * fps), type, label }); },
    frame(fn) { frameFn = fn; },
    wait(p) { pending.push(p); },
    async ready() { await Promise.all(pending); if (document.fonts) await document.fonts.ready; },
    renderAt(t) {
      f.post.flash = 0; f.post.fade = 0;
      frameFn(t, f);
      const S = STYLES[f.style] || STYLES.cinematic;
      renderer.toneMapping = S.tone; renderer.toneMappingExposure = S.exposure; renderer.shadowMap.enabled = S.shadows;
      scene.environment = S.env > 0 ? envTex : null; scene.environmentIntensity = S.env;
      for (const m of meshes) {
        const mat = m.userData.mats[f.style] || m.userData.mats.cinematic; if (m.material !== mat) m.material = mat;
        if (m.userData.outline) m.userData.outline.visible = S.outline && m.visible;
      }
      OUTLINE_MAT.uniforms.uW.value = f.post.outline;
      for (const l of styleLights) { const k = l.userData.per[f.style] ?? 0; l.visible = k > 0; l.intensity = l.userData.base * k * (l.userData.flicker ?? 1); l.castShadow = !!l.userData.shadow && S.shadows; }
      bokeh.enabled = S.dof > 0;
      bokeh.uniforms.focus.value = f.post.focus; bokeh.uniforms.aperture.value = f.post.aperture * S.dof; bokeh.uniforms.maxblur.value = f.post.maxblur;
      bloom.enabled = (f.post.bloom ?? S.bloom) > 0; bloom.strength = f.post.bloom ?? S.bloom;
      const u = grade.uniforms;
      u.uSeed.value = Math.round(t * fps) % 97; u.uGrain.value = f.post.grain ?? S.grain; u.uVig.value = S.vig; u.uCA.value = S.ca; u.uSat.value = S.sat;
      u.uPoster.value = S.poster; u.uMono.value = S.mono; u.uLift.value.set(...S.lift); u.uGain.value.set(...S.gain); u.uFlash.value = f.post.flash; u.uFade.value = f.post.fade;
      composer.render();
    },
  };
  window.__duration = duration;
  window.__seek = (t) => f.renderAt(Math.min(t, duration - 1 / fps));
  window.__events = f.events;
  return f;
}

/* ---------- atmosphere ---------- */
// dust motes in a box, lit only where the shaft is (shaftFn in the vertex shader: stripes along y)
export function dust(f, { count = 900, box = [[-4, 0, -3], [4, 5, 3]], seed = 9, size = 0.035, color = '#ffe2b8', slats = 9, lightDir = [0.6, -0.55, -0.45] } = {}) {
  const r = rng(seed), pos = new Float32Array(count * 3), ph = new Float32Array(count);
  for (let i = 0; i < count; i++) {
    pos[i * 3] = lerp(box[0][0], box[1][0], r()); pos[i * 3 + 1] = lerp(box[0][1], box[1][1], r()); pos[i * 3 + 2] = lerp(box[0][2], box[1][2], r()); ph[i] = r() * 100;
  }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(pos, 3)); g.setAttribute('ph', new THREE.BufferAttribute(ph, 1));
  const mat = new THREE.ShaderMaterial({
    transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
    uniforms: { uT: { value: 0 }, uA: { value: 1 }, uS: { value: size * 900 }, uC: { value: new THREE.Color(color) }, uSl: { value: slats }, uL: { value: new THREE.Vector3(...lightDir).normalize() } },
    vertexShader: `attribute float ph; uniform float uT,uS,uSl; uniform vec3 uL; varying float vB;
      void main(){ vec3 p = position; p.x += sin(uT*0.23+ph)*0.25 + uT*0.04; p.y += sin(uT*0.31+ph*1.7)*0.18 + mod(uT*0.03+ph,1.)*0.2; p.z += cos(uT*0.19+ph*0.7)*0.2;
        float proj = dot(p, cross(uL, vec3(1.,0.,0.)));
        float stripe = smoothstep(0.15,0.45, fract(proj*uSl*0.22)) * smoothstep(0.85,0.55, fract(proj*uSl*0.22));
        vB = 0.15 + 0.85*stripe; vB *= 0.6 + 0.4*sin(uT*2.+ph*9.);
        vec4 mv = modelViewMatrix*vec4(p,1.); gl_Position = projectionMatrix*mv; gl_PointSize = uS * (0.4+fract(ph)*0.8) / -mv.z; }`,
    fragmentShader: `uniform vec3 uC; uniform float uA; varying float vB; void main(){ vec2 d = gl_PointCoord-0.5; float a = smoothstep(0.5,0.0,length(d)); gl_FragColor = vec4(uC*vB*a*uA, a*vB*uA); }`,
  });
  const p = new THREE.Points(g, mat); p.frustumCulled = false; f.scene.add(p);
  return { obj: p, set(t, a) { mat.uniforms.uT.value = t; mat.uniforms.uA.value = a; p.visible = a > 0.001; } };
}
// steam: three crossed planes with scrolling fbm, fading at top and sides
export function steam(f, { at = [0, 0, 0], h = 1.6, w = 0.7, color = '#fff6ea' } = {}) {
  const grp = new THREE.Group(); grp.position.set(...at);
  const mat = new THREE.ShaderMaterial({
    transparent: true, depthWrite: false, side: THREE.DoubleSide,
    uniforms: { uT: { value: 0 }, uA: { value: 1 }, uC: { value: new THREE.Color(color) } },
    vertexShader: `varying vec2 vUv; void main(){ vUv=uv; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.); }`,
    fragmentShader: `uniform float uT,uA; uniform vec3 uC; varying vec2 vUv;
      float h(vec2 p){return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453);} float n(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(h(i),h(i+vec2(1,0)),f.x),mix(h(i+vec2(0,1)),h(i+vec2(1,1)),f.x),f.y);}
      float fb(vec2 p){float a=0.,w=.5;for(int i=0;i<5;i++){a+=w*n(p);p*=2.1;w*=.5;}return a;}
      void main(){ vec2 p = vUv; float y = p.y; p.x += (fb(vec2(y*2.,uT*0.3))-0.5)*0.5*y;
        float s = fb(vec2(p.x*3., y*2.5 - uT*0.6)); float core = smoothstep(0.5,0.05,abs(p.x-0.5)*(1.6-y));
        float a = smoothstep(0.35,0.85,s) * core * smoothstep(0.,0.15,y) * smoothstep(1.,0.4,y) * 0.55 * uA;
        gl_FragColor = vec4(uC, a); }`,
  });
  for (let i = 0; i < 3; i++) { const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h), mat); m.position.y = h / 2; m.rotation.y = (i * Math.PI) / 3; grp.add(m); }
  f.scene.add(grp);
  return { obj: grp, set(t, a) { mat.uniforms.uT.value = t; mat.uniforms.uA.value = a; grp.visible = a > 0.001; } };
}
// visible light shaft: a long box with additive stripes, aligned from `from` to `to`
export function shaft(f, { from = [-8, 7, 4], to = [0, 0, 0], width = 4, slats = 9, color = '#ffd9a0', strength = 0.08 } = {}) {
  const a = new THREE.Vector3(...from), b = new THREE.Vector3(...to), len = a.distanceTo(b);
  const mat = new THREE.ShaderMaterial({
    transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide,
    uniforms: { uA: { value: 1 }, uC: { value: new THREE.Color(color) }, uSl: { value: slats }, uS: { value: strength }, uT: { value: 0 } },
    vertexShader: `varying vec3 vP; void main(){ vP = position; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.); }`,
    fragmentShader: `uniform float uA,uSl,uS,uT; uniform vec3 uC; varying vec3 vP;
      void main(){ float st = smoothstep(0.2,0.5,fract(vP.y*uSl/${width.toFixed(2)}+0.5)) * smoothstep(0.95,0.6,fract(vP.y*uSl/${width.toFixed(2)}+0.5));
        float edge = smoothstep(${(width / 2).toFixed(2)}, ${(width / 2 * 0.5).toFixed(2)}, max(abs(vP.x),abs(vP.y)));
        float along = smoothstep(${(len / 2).toFixed(2)}, ${(len * 0.2).toFixed(2)}, abs(vP.z));
        gl_FragColor = vec4(uC * st * edge * along * uS * uA, 1.); }`,
  });
  const m = new THREE.Mesh(new THREE.BoxGeometry(width, width, len), mat);
  m.position.copy(a.clone().add(b).multiplyScalar(0.5)); m.lookAt(b);
  f.scene.add(m);
  return { obj: m, set(t, a2) { mat.uniforms.uA.value = a2; m.visible = a2 > 0.001; } };
}
// handheld camera shake as a pure function of t
export function shake(t, amp = 0.02, speed = 0.7, seed = 0) {
  return [(fbm(t * speed + seed) - 0.5) * amp, (fbm(t * speed + seed + 40) - 0.5) * amp, (fbm(t * speed + seed + 90) - 0.5) * amp * 0.5];
}
