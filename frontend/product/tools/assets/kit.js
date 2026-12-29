// Small procedural modelling kit: parametric surfaces with painted colour and height maps.
import * as THREE from "three";
import { ImprovedNoise } from "three/addons/math/ImprovedNoise.js";
import { mergeGeometries } from "three/addons/utils/BufferGeometryUtils.js";

export const quality = { mesh: 1, texture: 1, lumps: 0 };
const perlin = new ImprovedNoise();
export const noise = (x, y, z = 0) => perlin.noise(x + 31.7, y + 11.3, z + 5.1);
export const fbm = (x, y, z = 0, octaves = 4) => {
  let sum = 0, amp = 0.5, f = 1;
  for (let i = 0; i < octaves; i++) { sum += amp * noise(x * f, y * f, z * f); amp *= 0.5; f *= 2.03; }
  return sum;
};
export function random(seed) {
  let s = seed >>> 0;
  return () => { s = (s + 0x6d2b79f5) | 0; let t = Math.imul(s ^ (s >>> 15), 1 | s); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
}
export const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
export const smooth = (a, b, x) => { const t = clamp((x - a) / (b - a)); return t * t * (3 - 2 * t); };
export const rgb = (hex) => [parseInt(hex.slice(1, 3), 16), parseInt(hex.slice(3, 5), 16), parseInt(hex.slice(5, 7), 16)];
export const mix = (a, b, t) => { const k = clamp(t); return [a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k, a[2] + (b[2] - a[2]) * k]; };

/** Nearest and second-nearest feature point distances in 2D, for grains, bubbles and pools. */
export function worley(x, y, seed = 1) {
  const xi = Math.floor(x), yi = Math.floor(y);
  let d1 = 9, d2 = 9, id = 0;
  for (let i = -1; i <= 1; i++) for (let j = -1; j <= 1; j++) {
    const h = Math.sin((xi + i) * 127.1 + (yi + j) * 311.7 + seed * 74.7) * 43758.5453;
    const k = Math.sin((xi + i) * 269.5 + (yi + j) * 183.3 + seed * 41.3) * 28001.8384;
    const d = Math.hypot(xi + i + h - Math.floor(h) - x, yi + j + k - Math.floor(k) - y);
    if (d < d1) { d2 = d1; d1 = d; id = h - Math.floor(h); } else if (d < d2) d2 = d;
  }
  return [d1, d2, id];
}

function canvas(size) { const c = document.createElement("canvas"); c.width = c.height = size; return c; }

function texture(c, colour) {
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = colour ? THREE.SRGBColorSpace : THREE.NoColorSpace;
  t.wrapS = t.wrapT = THREE.RepeatWrapping;
  t.anisotropy = 8;
  t.userData.mimeType = "image/jpeg";
  return t;
}

/** Paint colour(u, v) and optional height(u, v) into a material. */
export function paint({ color, bump, bumpScale = 1, rough = 0.6, size = 512, name = "food" }) {
  const n = Math.max(64, Math.round(size * quality.texture));
  const c = canvas(n), g = c.getContext("2d"), image = g.createImageData(n, n);
  for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) {
    const p = color((x + 0.5) / n, 1 - (y + 0.5) / n), i = (y * n + x) * 4;
    image.data[i] = p[0]; image.data[i + 1] = p[1]; image.data[i + 2] = p[2]; image.data[i + 3] = 255;
  }
  g.putImageData(image, 0, 0);
  const material = new THREE.MeshStandardMaterial({ map: texture(c, true), roughness: rough, metalness: 0, name });
  if (bump) {
    const h = new Float32Array(n * n);
    for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) h[y * n + x] = bump((x + 0.5) / n, 1 - (y + 0.5) / n);
    const nc = canvas(n), ng = nc.getContext("2d"), out = ng.createImageData(n, n);
    const at = (x, y) => h[((y + n) % n) * n + ((x + n) % n)];
    for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) {
      const dx = (at(x + 1, y) - at(x - 1, y)) * bumpScale * n / 100, dy = (at(x, y - 1) - at(x, y + 1)) * bumpScale * n / 100;
      const l = Math.hypot(dx, dy, 1), i = (y * n + x) * 4;
      out.data[i] = 127.5 - (dx / l) * 127.5; out.data[i + 1] = 127.5 - (dy / l) * 127.5; out.data[i + 2] = 127.5 + 127.5 / l; out.data[i + 3] = 255;
    }
    ng.putImageData(out, 0, 0);
    material.normalMap = texture(nc, false);
  }
  return material;
}

export const plain = (hex, rough = 0.6, name = "plain") => new THREE.MeshStandardMaterial({ color: new THREE.Color(hex), roughness: rough, metalness: 0, name });

/** Mesh from f(u, v) -> [x, y, z]. `planar` maps the texture from above over that radius. */
export function surface({ nu = 96, nv = 48, f, planar = 0, side = THREE.FrontSide, flip = false, closed = true, ...skin }, material) {
  const U = Math.max(12, Math.round(nu * quality.mesh)), V = Math.max(4, Math.round(nv * quality.mesh));
  const pos = [], uv = [], idx = [];
  for (let j = 0; j <= V; j++) for (let i = 0; i <= U; i++) {
    const u = i / U, v = j / V, p = f(closed && i === U ? 0 : u, v);
    if (quality.lumps) { const k = quality.lumps; p[0] += k * noise(p[0], p[1], p[2]); p[1] += k * noise(p[1], p[2], p[0] + 9); p[2] += k * noise(p[2], p[0], p[1] + 4); }
    pos.push(...p);
    if (planar) uv.push(p[0] / planar / 2 + 0.5, p[2] / planar / 2 + 0.5); else uv.push(u, v);
  }
  for (let j = 0; j < V; j++) for (let i = 0; i < U; i++) {
    const a = j * (U + 1) + i, b = a + 1, c = a + U + 1, d = c + 1;
    if (flip) idx.push(a, b, c, b, d, c); else idx.push(a, c, b, b, c, d);
  }
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
  geometry.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2));
  geometry.setIndex(idx);
  geometry.computeVertexNormals();
  if (closed) { // Hide the seam where the surface meets itself.
    const n = geometry.attributes.normal;
    for (let j = 0; j <= V; j++) {
      const a = j * (U + 1), b = a + U, v = new THREE.Vector3(n.getX(a) + n.getX(b), n.getY(a) + n.getY(b), n.getZ(a) + n.getZ(b)).normalize();
      n.setXYZ(a, v.x, v.y, v.z); n.setXYZ(b, v.x, v.y, v.z);
    }
  }
  const m = material ?? paint(planar ? { ...skin, color: (s, t) => skin.color((s - 0.5) * 2 * planar, (t - 0.5) * 2 * planar), bump: skin.bump && ((s, t) => skin.bump((s - 0.5) * 2 * planar, (t - 0.5) * 2 * planar)) } : skin);
  m.side = side;
  const mesh = new THREE.Mesh(geometry, m);
  mesh.castShadow = mesh.receiveShadow = true;
  return mesh;
}

/** Turned shape: profile points [radius, height] from the bottom centre to the top centre. */
export function lathe({ profile, wobble = 0, freq = 0.5, seed = 0, lift = 0, ...rest }) {
  const curve = new THREE.CatmullRomCurve3(profile.map(([r, y]) => new THREE.Vector3(r, y, 0)), false, "centripetal");
  const points = curve.getSpacedPoints(400);
  return surface({
    ...rest,
    f(u, v) {
      const p = points[Math.round(v * 400)], a = u * Math.PI * 2, r0 = Math.max(0, p.x);
      const x = Math.cos(a), z = Math.sin(a), d = 1 + wobble * fbm(x * freq * 4 + seed, p.y * freq + seed, z * freq * 4);
      const y = p.y + lift * fbm(x * r0 * freq + seed, z * r0 * freq, seed);
      return [x * r0 * d, y, z * r0 * d];
    },
  });
}

/** Many copies of one shape as a single mesh. Each placement: [position, rotation, scale]. */
export function scatter(geometry, placements, material) {
  const base = geometry;
  const q = new THREE.Quaternion(), kept = quality.mesh < 0.5 && placements.length > 60 ? placements.filter((_, i) => i % 3 === 0) : placements, parts = kept.map(([p, r = [0, 0, 0], s = 1]) => {
    const g = base.clone();
    g.applyMatrix4(new THREE.Matrix4().compose(new THREE.Vector3(...p), q.setFromEuler(new THREE.Euler(...r)), typeof s === "number" ? new THREE.Vector3(s, s, s) : new THREE.Vector3(...s)));
    return g;
  });
  const mesh = new THREE.Mesh(mergeGeometries(parts), material);
  mesh.castShadow = mesh.receiveShadow = true;
  return mesh;
}

export const group = (...items) => { const g = new THREE.Group(); g.add(...items.flat()); return g; };
export const place = (object, x, y, z, rx = 0, ry = 0, rz = 0) => { object.position.set(x, y, z); object.rotation.set(rx, ry, rz); return object; };
export { THREE };
