// Original synthetic dishes. Shapes and colours are authored here; no photo or scan is used.
import { RoundedBoxGeometry } from "three/addons/geometries/RoundedBoxGeometry.js";
import { THREE, clamp, fbm, group, lathe, mix, noise, paint, place, plain, random, rgb, scatter, smooth, surface, worley } from "./kit.js";

const TAU = Math.PI * 2;

function plate(radius, tone = "#efe9e1", rim = "#e4dbd0") {
  const a = rgb(tone), b = rgb(rim), r = radius;
  return lathe({
    profile: [[0, 0], [r * 0.55, 0], [r * 0.6, 0.15], [r * 0.95, 1.15], [r, 1.35], [r * 0.985, 1.5], [r * 0.93, 1.38], [r * 0.66, 0.62], [r * 0.6, 0.5], [0, 0.5]],
    nu: 120, nv: 64, planar: r * 1.02, rough: 0.28, size: 256, name: "ceramic",
    color: (x, z) => { const d = Math.hypot(x, z) / r, s = noise(x * 5, z * 5) > 0.52 ? 0.35 : 0; return mix(mix(a, b, smooth(0.6, 1, d)), rgb("#8b7768"), s + smooth(0.965, 0.99, d) * 0.5); },
  });
}

const leafGreen = [rgb("#2c5c1d"), rgb("#7fae45"), rgb("#c9d987")];

function lettuce(radius, y, seed) {
  return surface({
    nu: 220, nv: 14, side: THREE.DoubleSide, rough: 0.45, size: 512, name: "lettuce",
    f(u, v) {
      const a = u * TAU, ruffle = Math.sin(a * 17 + seed + 2 * Math.sin(a * 5)) * 0.42 + Math.sin(a * 29 + seed * 2) * 0.2;
      const r = radius * (0.55 + 0.52 * v) + 0.35 * v * Math.sin(a * 7 + seed);
      return [Math.cos(a) * r, y + v * v * v * (ruffle - 0.35), Math.sin(a) * r];
    },
    color: (u, v) => { const vein = Math.abs(Math.sin(u * TAU * 24 + 3 * noise(u * 30, v * 4))); return mix(mix(leafGreen[2], leafGreen[1], smooth(0.35, 0.8, v)), leafGreen[0], smooth(0.75, 1, v) * 0.55 + (1 - smooth(0, 0.12, vein)) * -0.2 + fbm(u * 40, v * 8) * 0.5); },
    bump: (u, v) => fbm(u * 50, v * 9),
  });
}

function patty(y, seed, radius = 5.75) {
  return lathe({
    profile: [[0, y], [radius * 0.85, y], [radius, y + 0.45], [radius * 0.98, y + 1], [radius * 0.86, y + 1.35], [0, y + 1.4]],
    nu: 180, nv: 60, wobble: 0.13, freq: 1.1, lift: 0.5, seed, rough: 0.62, size: 1024, name: "beef", bumpScale: 1.6,
    color: (u, v) => { const [d, , id] = worley(u * 90, v * 34, seed); const n = fbm(u * 26, v * 12, seed); return mix(mix(rgb("#5a2f1c"), rgb("#2b130b"), 0.5 + n * 1.4), rgb("#8a4b2b"), (1 - smooth(0.1, 0.55, d)) * 0.55 * id + 0.1); },
    bump: (u, v) => { const [d] = worley(u * 90, v * 34, seed); return -d * 0.9 + fbm(u * 60, v * 26, seed); },
  });
}

function cheese(y, turn, size = 5.6) {
  const mesh = surface({
    closed: false, nu: 70, nv: 70, side: THREE.DoubleSide, rough: 0.34, size: 128, name: "cheddar",
    f(u, v) {
      const x = (u - 0.5) * 2, z = (v - 0.5) * 2, X = x * size, Z = z * size, r = Math.hypot(X, Z);
      const drop = Math.max(0, r - 5.5), sag = 1 - Math.exp(-drop * 0.9);
      const k = r > 5.5 ? (5.5 + drop * 0.32) / r : 1;
      return [X * k, y - sag * 1.35 + 0.05 * noise(X, Z), Z * k];
    },
    color: (u, v) => mix(rgb("#f6a821"), rgb("#ffc34d"), 0.5 + fbm(u * 6, v * 6)),
  });
  mesh.rotation.y = turn;
  return mesh;
}

function tomato(x, y, z, r, tilt = 0) {
  return place(lathe({
    profile: [[0, 0], [r * 0.95, 0], [r, 0.12], [r, 0.4], [r * 0.95, 0.5], [0, 0.5]], nu: 60, nv: 24, planar: r * 1.02, rough: 0.22, size: 256, name: "tomato",
    color: (px, pz) => { const d = Math.hypot(px, pz) / r, a = Math.atan2(pz, px), wall = Math.abs(Math.sin(a * 2.5)); const seed = smooth(0.25, 0.4, d) * (1 - smooth(0.68, 0.8, d)) * smooth(0.25, 0.45, wall); return mix(mix(rgb("#d63a26"), rgb("#ee7a4e"), seed), rgb("#a81d14"), smooth(0.88, 1, d)); },
  }), x, y, z, tilt, 0, tilt * 0.6);
}

const crumb = (dark) => (u, v) => {
  const n = fbm(u * 12, v * 5) * 0.7 + fbm(u * 60, v * 30) * 0.25, top = smooth(0.18, 0.62, v);
  return mix(mix(rgb("#efc98a"), rgb("#c97a2b"), top + n), rgb(dark), smooth(0.45, 1, v) * 0.75 + n * 0.5);
};

function sesame(y0, h, r, seed, count) {
  const rnd = random(seed), spots = [];
  for (let i = 0; i < count; i++) {
    const a = rnd() * TAU, t = Math.sqrt(rnd()) * 0.8, x = Math.cos(a) * t * r, z = Math.sin(a) * t * r;
    const y = y0 + h * Math.pow(1 - t ** 2.6, 0.55);
    spots.push([[x, y, z], [z / r * 1.1, rnd() * TAU, -x / r * 1.1], [0.27, 0.1, 0.16]]);
  }
  return scatter(new THREE.SphereGeometry(1, 8, 6), spots, plain("#f6e4b8", 0.5, "sesame"));
}

export function burger({ patties = 1 } = {}) {
  const parts = [plate(12.5)], lift = 0.5;
  parts.push(lathe({ profile: [[0, lift], [5.1, lift], [5.75, lift + 0.5], [5.8, lift + 1.1], [5.5, lift + 1.5], [0, lift + 1.55]], nu: 110, nv: 40, wobble: 0.03, freq: 0.5, rough: 0.6, name: "bun", color: (u, v) => mix(crumb("#a85a1c")(u, v * 0.9), rgb("#f4dcae"), smooth(0.62, 0.72, v)) }));
  let y = lift + 1.75;
  parts.push(lettuce(6.6, y + 0.35, 1.3)); y += 0.3;
  for (let i = 0; i < patties; i++) { parts.push(patty(y, i * 7 + 3)); y += 1.42; parts.push(cheese(y + 0.14, 0.35 + i * 0.7)); y += 0.2; }
  parts.push(tomato(-2.1, y, 1.9, 3.1, 0.02), tomato(2.2, y + 0.04, 1.2, 3.1, -0.03), tomato(0, y + 0.12, -2.4, 3.1, 0.03)); y += 0.6;
  const onion = plain("#8d3f73", 0.3, "onion");
  for (const [x, z, r] of [[1.6, 2.7, 2.6], [-2.4, -0.9, 2.7]]) { const ring = new THREE.Mesh(new THREE.TorusGeometry(r, 0.17, 8, 48), onion); ring.castShadow = true; parts.push(place(ring, x, y + 0.08, z, Math.PI / 2)); }
  parts.push(lettuce(5.9, y + 0.35, 4.2)); y += 0.45;
  const r = 6.15, h = 3.7;
  parts.push(lathe({ profile: [[0, y], [r * 0.9, y], [r * 0.99, y + 0.4], [r, y + 1.0], [r * 0.9, y + 2.2], [r * 0.62, y + 3.3], [r * 0.25, y + h], [0, y + h + 0.03]], nu: 130, nv: 80, wobble: 0.035, freq: 0.45, seed: 2, rough: 0.36, size: 1024, name: "brioche", color: crumb("#96470f"), bump: (u, v) => fbm(u * 40, v * 20) * 0.35, bumpScale: 0.7 }));
  parts.push(sesame(y, h + 0.02, r, 11, 170));
  return group(parts);
}

const leaf = (length, width, colour = ["#2f6b22", "#5f9a3a"]) => surface({
  closed: false, nu: 16, nv: 28, side: THREE.DoubleSide, rough: 0.4, size: 128, name: "leaf",
  f: (u, v) => { const s = (u - 0.5) * 2, w = width * Math.sin(Math.PI * Math.pow(v, 0.75)) ** 0.8; return [s * w, 0.35 * (1 - s * s) * Math.sin(v * Math.PI) + 0.25 * v * v * length * 0.25, (v - 0.5) * length]; },
  color: (u, v) => { const s = Math.abs(u - 0.5), rib = 1 - smooth(0.008, 0.03, s), side = 1 - smooth(0.02, 0.1, Math.abs(((v * 9 + s * 5) % 1) - 0.5)); return mix(mix(rgb(colour[0]), rgb(colour[1]), 0.35 + fbm(u * 8, v * 8)), rgb("#a9cc77"), rib * 0.7 + side * 0.18); },
});

export function pizza({ topping = "basil" } = {}) {
  const R = 14.5, rnd = random(5), pools = [];
  for (let i = 0; i < 17; i++) { const a = i * 2.4, d = 10.6 * Math.sqrt((i + 0.5) / 17); pools.push([Math.cos(a) * d + rnd() - 0.5, Math.sin(a) * d + rnd() - 0.5, 1.25 + rnd() * 1.05]); }
  const melt = (x, z) => { let m = 0; const wx = x + fbm(x * 0.7, z * 0.7) * 1.6, wz = z + fbm(z * 0.7, x * 0.7, 3) * 1.6; for (const [px, pz, r] of pools) m = Math.max(m, 1 - smooth(r * 0.72, r * 1.12, Math.hypot(wx - px, wz - pz))); return m; };
  const edge = (x, z) => Math.hypot(x, z) + fbm(x * 0.35, z * 0.35) * 1.1;
  const base = lathe({
    profile: [[0, 0.45], [R * 0.93, 0.45], [R, 0.95], [R * 0.99, 1.75], [R * 0.93, 2.1], [R * 0.86, 1.55], [R * 0.82, 1.12], [R * 0.4, 1.05], [0, 1.05]],
    nu: 190, nv: 110, wobble: 0.045, freq: 0.6, lift: 0.28, planar: R * 1.05, rough: 0.55, size: 1536, bumpScale: 1.1, name: "pizza",
    color(x, z) {
      const d = edge(x, z), m = melt(x, z), n = fbm(x * 1.6, z * 1.6), fine = fbm(x * 6, z * 6);
      const sauce = mix(rgb("#b5301a"), rgb("#7f1a0e"), 0.45 + n * 1.5 + fine * 0.6);
      const [bd] = worley(x * 0.55, z * 0.55, 9), brown = (1 - smooth(0.05, 0.32, bd)) * smooth(0.5, 0.9, m);
      let c = mix(sauce, rgb("#e9873f"), smooth(0.02, 0.3, m) * 0.7);
      c = mix(c, mix(rgb("#fff1d3"), rgb("#f1cf94"), 0.4 + n * 1.2), smooth(0.25, 0.7, m));
      c = mix(c, rgb("#b56a2a"), brown * 0.55);
      const crust = smooth(R * 0.8, R * 0.85, d), char = smooth(0.12, 0.3, fbm(x * 0.9, z * 0.9, 7)) * smooth(R * 0.85, R * 0.92, d);
      c = mix(c, mix(rgb("#e7b56b"), rgb("#c07a30"), 0.45 + n * 1.6), crust);
      return mix(c, rgb("#40200f"), char * 0.75);
    },
    bump: (x, z) => melt(x, z) * 1.1 + fbm(x * 2.2, z * 2.2) * 0.5,
  });
  const board = lathe({ profile: [[0, -0.9], [16.6, -0.9], [16.9, -0.6], [16.9, 0.1], [16.6, 0.4], [0, 0.4]], nu: 100, nv: 24, planar: 17.2, rough: 0.6, size: 512, name: "board", color: (x, z) => { const g = fbm(x * 0.25, z * 3.2); return mix(rgb("#8a5a35"), rgb("#5c3820"), 0.5 + g * 1.5 + 0.3 * Math.sin(z * 2 + 4 * noise(x * 0.1, z * 0.3))); } });
  const parts = [board, base];
  if (topping === "basil") for (const [x, z, a, l] of [[0.6, 0.4, 0.3, 4.6], [1.9, 1.7, 2.3, 3.6], [-6, 4, 1.2, 4.2], [6.6, -3.6, 4.1, 4.4], [-4.6, -6.2, 5.2, 4], [5, 7.2, 0.8, 3.7]]) parts.push(place(leaf(l, l * 0.3), x, 1.45, z, 0.08, a, 0.1));
  else for (let i = 0; i < 20; i++) {
    const a = i * 2.4 + 0.7, d = 10.8 * Math.sqrt((i + 0.4) / 20);
    const m = surface({ closed: false, nu: 30, nv: 10, side: THREE.DoubleSide, rough: 0.6, size: 128, name: "mushroom",
      f: (u, v) => { const t = u * Math.PI, r = 1.7 * (0.35 + 0.65 * v); return [Math.cos(t) * r, 0.25 + 0.12 * Math.sin(u * 9), Math.sin(t) * r * 0.85 - (1 - v) * 0.9 * (Math.abs(u - 0.5) < 0.18 ? 1.6 : 0)]; },
      color: (u, v) => mix(rgb("#ead3b0"), rgb("#7a4a2a"), smooth(0.72, 1, v) * 0.9 + (1 - smooth(0.1, 0.4, v)) * 0.35 + fbm(u * 9, v * 9) * 0.5) });
    parts.push(place(m, Math.cos(a) * d, 1.15, Math.sin(a) * d, 0.1 * Math.sin(i), i * 1.7, 0.08));
  }
  return group(parts);
}

const riceColour = (x, z, s) => { const [d, , id] = worley(x * 3.6, z * 3.6 + 0.35 * Math.sin(x * 4), s); return mix(rgb("#fffdf6"), rgb("#cfc5b2"), smooth(0.28, 0.75, d) + (id - 0.5) * 0.12); };

function maki(seed, filling) {
  const R = 2.35, H = 2.5;
  const nori = lathe({ profile: [[0, 0], [R * 0.95, 0], [R * 1.03, 0.2], [R * 1.03, H - 0.2], [R * 0.99, H]], nu: 64, nv: 20, wobble: 0.03, seed, rough: 0.5, size: 256, name: "nori", color: (u, v) => mix(rgb("#16241a"), rgb("#2c4030"), 0.4 + fbm(u * 30, v * 10, seed) * 1.4), bump: (u, v) => fbm(u * 50, v * 14) });
  const blobs = filling === "avocado" ? [[-0.42, 0.1, 0.62, "avocado"], [0.5, 0.32, 0.55, "salmon"], [0.2, -0.55, 0.42, "cucumber"]] : [[0, 0, 0.95, "salmon"]];
  const fill = (x, z) => { for (const [bx, bz, r, k] of blobs) { const d = Math.max(Math.abs(x - bx), Math.abs(z - bz)) * 0.55 + Math.hypot(x - bx, z - bz) * 0.45 + noise(x * 2, z * 2, seed) * 0.12; if (d < r) return [k, d / r]; } return null; };
  const top = lathe({
    profile: [[R * 1.0, H - 0.05], [R * 0.95, H + 0.06], [R * 0.6, H + 0.1], [0, H + 0.1]], nu: 64, nv: 30, lift: 0.12, freq: 2, seed, planar: R * 1.08, rough: 0.5, size: 384, bumpScale: 1, name: "rice",
    color(x, z) {
      const e = Math.hypot(x, z), hit = fill(x, z);
      if (e > R * 0.965) return rgb("#1b2a20");
      if (!hit) return riceColour(x, z, seed);
      if (hit[0] === "salmon") return mix(rgb("#f27a45"), rgb("#ffc3a0"), smooth(0.55, 0.95, Math.sin((x + z * 0.5) * 9 + noise(x, z) * 3)) * 0.8);
      if (hit[0] === "avocado") return mix(rgb("#e4e48f"), rgb("#7fa03c"), smooth(0.45, 1, hit[1]));
      return mix(rgb("#dcecc0"), rgb("#3e7a34"), smooth(0.7, 0.95, hit[1]));
    },
    bump: (x, z) => fill(x, z) ? 0.2 : -worley(x * 3.6, z * 3.6 + 0.35 * Math.sin(x * 4), seed)[0],
  });
  return group(nori, top);
}

export function sushi({ filling = "avocado" } = {}) {
  const slate = surface({ closed: false, nu: 60, nv: 60, rough: 0.55, size: 512, name: "slate", f: (u, v) => [(u - 0.5) * 25, 0.02 * noise(u * 9, v * 9), (v - 0.5) * -14], color: (u, v) => mix(rgb("#3a3d42"), rgb("#23252a"), 0.5 + fbm(u * 14, v * 8) * 1.6), bump: (u, v) => fbm(u * 24, v * 14) });
  const body = new THREE.Mesh(new RoundedBoxGeometry(25, 0.8, 14, 2, 0.15), plain("#2b2d32", 0.7, "slate-side")); body.position.y = -0.42; body.castShadow = body.receiveShadow = true;
  const parts = [slate, body];
  [[-6.6, -2.4], [-1.5, -2.7], [3.6, -2.3], [-6.2, 2.6], [-1.1, 2.4], [4, 2.7]].forEach(([x, z], i) => parts.push(place(maki(i + 1, filling), x, 0, z, 0, i * 1.9, 0)));
  const wasabi = lathe({ profile: [[0, 0], [1.25, 0], [1.3, 0.4], [0.8, 1.05], [0, 1.3]], nu: 40, nv: 24, wobble: 0.5, freq: 0.8, rough: 0.7, size: 128, name: "wasabi", color: (u, v) => mix(rgb("#a9c46a"), rgb("#88a54a"), 0.5 + fbm(u * 12, v * 8)) });
  parts.push(place(wasabi, 9.4, 0, 3.6));
  for (let i = 0; i < 9; i++) parts.push(place(surface({ closed: false, nu: 26, nv: 12, side: THREE.DoubleSide, rough: 0.35, size: 64, name: "ginger", f: (u, v) => { const a = (u - 0.5) * 3.4, r = 1 + 0.35 * v; return [Math.sin(a) * r, 0.5 + v * 0.75 + 0.22 * Math.sin(u * 13 + i), Math.cos(a) * r * 0.55]; }, color: (u, v) => mix(rgb("#f6cdbf"), rgb("#eba793"), v * 0.7 + noise(u * 5, v * 5)) }), 9.2 + Math.sin(i * 2.1) * 0.9, -0.3 + i * 0.05, -2.6 + Math.cos(i * 2.1) * 1.1, 0.2 * Math.sin(i), i * 1.3, 0.2));
  return group(parts);
}

export function bowl() {
  const parts = [], R = 9.6;
  parts.push(lathe({ profile: [[0, 0], [4.2, 0], [4.5, 0.4], [4.4, 0.8], [7.4, 2.6], [9.2, 5.2], [R, 6.7], [R - 0.2, 6.95], [R - 0.5, 6.7], [8.7, 5.2], [6, 4.6], [0, 4.6]], nu: 130, nv: 80, rough: 0.35, size: 512, name: "stoneware", color: (u, v) => { const g = fbm(u * 18, v * 9), lip = smooth(0.52, 0.56, v) * (1 - smooth(0.58, 0.64, v)); return mix(mix(rgb("#33475a"), rgb("#1f2c3a"), 0.5 + g * 1.6), rgb("#b48d5f"), lip * 0.8 + (noise(u * 80, v * 40) > 0.5 ? 0.3 : 0)); } }));
  parts.push(lathe({ profile: [[8.9, 5.1], [8.4, 5.6], [5, 6.0], [0, 6.2]], nu: 90, nv: 40, lift: 0.5, freq: 0.8, planar: 9.2, rough: 0.6, size: 1024, name: "rice", color: (x, z) => riceColour(x * 0.7, z * 0.7, 4), bump: (x, z) => -worley(x * 2.5, z * 2.5, 4)[0] }));
  const rnd = random(21), sector = (a0, a1, count, minR = 2, maxR = 8) => Array.from({ length: count }, () => { const a = a0 + (a1 - a0) * rnd(), r = Math.sqrt(rnd() * (maxR ** 2 - minR ** 2) + minR ** 2); return [Math.cos(a) * r, Math.sin(a) * r]; });
  const salmon = paint({ rough: 0.3, size: 256, name: "salmon", color: (u, v) => mix(rgb("#f0703c"), rgb("#ffc9a6"), smooth(0.7, 0.98, Math.sin((u * 1.4 + v) * 16 + noise(u * 5, v * 5) * 3)) * 0.85) });
  const cube = new RoundedBoxGeometry(1.75, 1.35, 1.75, 3, 0.28);
  parts.push(scatter(cube, sector(-0.15, 1.1, 26, 2.2, 7.7).map(([x, z], i) => [[x, 6.6 + (i % 3) * 0.55, z], [rnd() * 0.7, rnd() * 3, rnd() * 0.7]]), salmon));
  const mango = paint({ rough: 0.35, size: 64, name: "mango", color: (u, v) => mix(rgb("#ffb52e"), rgb("#f58f12"), 0.4 + fbm(u * 5, v * 5)) });
  parts.push(scatter(new RoundedBoxGeometry(1.25, 1.1, 1.25, 3, 0.22), sector(3.35, 4.2, 26, 2.6, 7.8).map(([x, z], i) => [[x, 6.45 + (i % 3) * 0.45, z], [rnd(), rnd() * 3, rnd()]]), mango));
  parts.push(scatter(new THREE.SphereGeometry(0.6, 14, 10), sector(4.35, 5.2, 46, 2.4, 7.9).map(([x, z], i) => [[x, 6.35 + (i % 3) * 0.4, z], [rnd(), rnd() * 6, rnd()], [1.15, 0.78, 0.85]]), plain("#8fbf4a", 0.35, "edamame")));
  const cabbage = Array.from({ length: 80 }, () => { const [[x, z]] = sector(5.3, 6.1, 1, 2.2, 7.9); return [[x, 6.3 + rnd() * 0.9, z], [rnd() * 2, rnd() * 6, rnd() * 2], 0.75 + rnd() * 0.5]; });
  parts.push(scatter(new THREE.TorusGeometry(1.1, 0.1, 5, 14, 2.4), cabbage, plain("#83306f", 0.4, "cabbage")));
  for (let i = 0; i < 7; i++) { // Fanned avocado slices.
    const s = surface({ nu: 40, nv: 20, rough: 0.4, size: 128, name: "avocado", closed: true,
      f: (u, v) => { const a = u * TAU, w = Math.sin(v * Math.PI) ** 0.6, t = (v - 0.5) * 3.2; return [Math.sin(a) * 0.22 * w, 0.75 * w * Math.cos(a) + 0.55 * Math.cos(t * 0.9) , t * 1.25]; },
      color: (u) => mix(rgb("#e8e690"), rgb("#4f7f2d"), smooth(0.55, 1, Math.cos(u * TAU))) });
    parts.push(place(s, -4.4 + i * 0.32, 6.35, 3.2 + i * 0.52, 0.1, 0.95 - i * 0.03, -0.75));
  }
  for (let i = 0; i < 6; i++) { const a = 2.55 + i * 0.13; parts.push(place(lathe({ profile: [[0, 0], [1.35, 0], [1.4, 0.12], [1.35, 0.26], [0, 0.26]], nu: 32, nv: 10, planar: 1.45, rough: 0.35, size: 128, name: "cucumber", color: (x, z) => { const d = Math.hypot(x, z) / 1.4, k = Math.abs(Math.sin(Math.atan2(z, x) * 4)); return mix(mix(rgb("#e3efc4"), rgb("#bcd68d"), smooth(0.2, 0.5, d) * (1 - smooth(0.5, 0.65, d)) * k), rgb("#2f6a2c"), smooth(0.86, 0.95, d)); } }), Math.cos(a) * (3.4 + i * 0.55), 6.55 + i * 0.05, Math.sin(a) * 4.2 - 1.2, 0.5, a, 0.55)); }
  const seeds = Array.from({ length: 90 }, () => { const a = rnd() * TAU, r = Math.sqrt(rnd()) * 6; return [[Math.cos(a) * r, 7.45 + rnd() * 0.25 - r * 0.05, Math.sin(a) * r], [rnd(), rnd() * 6, rnd()], [0.17, 0.07, 0.1]]; });
  parts.push(scatter(new THREE.SphereGeometry(1, 6, 5), seeds, plain("#f3e3bd", 0.5, "sesame")));
  parts.push(scatter(new THREE.TorusGeometry(0.34, 0.1, 6, 14), Array.from({ length: 22 }, () => [[(rnd() - 0.5) * 5, 7.6 + rnd() * 0.2, (rnd() - 0.5) * 5], [Math.PI / 2 + rnd() * 0.6, rnd(), rnd()]]), plain("#5fa03a", 0.4, "scallion")));
  return group(parts);
}

function blueberry(x, y, z, r = 0.78) {
  const m = lathe({ profile: [[0, 0], [r * 0.7, r * 0.25], [r, r * 0.95], [r * 0.72, r * 1.65], [r * 0.4, r * 1.88], [r * 0.32, r * 1.78], [0, r * 1.6]], nu: 28, nv: 22, rough: 0.5, size: 64, name: "blueberry", color: (u, v) => mix(rgb("#2e3a63"), rgb("#7482ad"), 0.35 + fbm(u * 6, v * 5) * 1.3 - smooth(0.85, 0.95, v)) });
  return place(m, x, y, z, 0.3 * Math.sin(x * 9), x, 0.35 * Math.cos(z * 7));
}

export function pancakes() {
  const parts = [plate(12.5, "#f3f0ec", "#e2dcd4")];
  let y = 0.5;
  for (let i = 0; i < 5; i++) {
    const R = 7.3 - i * 0.12, h = 1.18;
    const cake = lathe({ profile: [[0, 0], [R * 0.93, 0], [R, h * 0.45], [R * 0.95, h * 0.95], [R * 0.86, h], [0, h]], nu: 120, nv: 40, wobble: 0.035, freq: 0.5, seed: i * 5, lift: 0.12, rough: 0.7, size: 512, name: "pancake",
      color: (u, v) => { const n = fbm(u * 14, v * 6, i), side = smooth(0.4, 0.47, v) * (1 - smooth(0.55, 0.63, v)); const [d] = worley(u * 70, v * 30, i); return mix(mix(rgb("#b9681f"), rgb("#8d4510"), 0.4 + n * 1.5), mix(rgb("#f3cf85"), rgb("#cf9643"), d + n), side); } });
    parts.push(place(cake, Math.sin(i * 2.2) * 0.35, y, Math.cos(i * 1.7) * 0.3, 0.012 * Math.sin(i), i, 0.012 * Math.cos(i))); y += h * 0.99;
  }
  const drip = (a) => 2.2 + 2.9 * Math.max(0, Math.sin(a * 3 + 0.7)) ** 3 + 1.9 * Math.max(0, Math.sin(a * 7 + 2)) ** 4;
  parts.push(surface({ nu: 200, nv: 60, rough: 0.1, size: 64, name: "syrup",
    f(u, v) {
      const a = u * TAU, R = 6.75, flat = 5.6 + 1.15 * smooth(1.8, 3, drip(a)), long = flat + (flat > 6.4 ? drip(a) : 0), s = v * long, thick = 0.13 * Math.sqrt(Math.max(0, 1 - (s / long) ** 6));
      const over = Math.max(0, s - R), bend = Math.min(over, 0.7);
      const r = Math.min(s, R) + bend * 0.75 + thick * (over > 0 ? 1.3 : 0), py = y + thick - (over > 0 ? over - bend * 0.35 : 0);
      return [Math.cos(a) * r, py + 0.02, Math.sin(a) * r];
    }, flip: true, color: (u, v) => mix(rgb("#9a4a0a"), rgb("#6d2f05"), v * 0.8 + noise(u * 5, v * 5) * 0.4) }));
  const butter = new THREE.Mesh(new RoundedBoxGeometry(2.7, 1, 2.5, 4, 0.28), plain("#ffe08a", 0.35, "butter")); butter.castShadow = butter.receiveShadow = true;
  parts.push(place(butter, -0.2, y + 0.62, -0.2, 0.05, 0.5, -0.04));
  for (const [x, z] of [[2.7, 1.3], [3.3, -0.4], [1.9, 2.7]]) parts.push(blueberry(x, y + 0.1, z));
  for (const [x, z] of [[9.2, 1.8], [8.6, 3.6], [-8.8, 2.6], [9.8, 0]]) parts.push(blueberry(x, 0.95, z));
  parts.push(place(raspberry(1.05), 1.6, y + 0.75, -2.4, 0.4, 0, 0.3), place(raspberry(1.1), -9, 1.6, 0.4, 0.8, 0, 0.4), place(raspberry(1.05), 7.7, 1.5, 5.3, 1, 1, 0.4));
  return group(parts);
}

function raspberry(r = 1) {
  const spots = [];
  for (let i = 0; i < 70; i++) { const t = (i + 0.5) / 70, y = 1 - 1.75 * t, k = Math.sqrt(Math.max(0, 1 - y * y)), a = i * 2.399963; spots.push([[Math.cos(a) * k * r * 0.82, y * r, Math.sin(a) * k * r * 0.82], [0, 0, 0], r * 0.23]); }
  return scatter(new THREE.SphereGeometry(1, 9, 7), spots, plain("#c21f3f", 0.32, "raspberry"));
}

function donut(glaze, seed, sprinkles) {
  const R = 3.35, r = 1.75, parts = [];
  parts.push(surface({ nu: 90, nv: 48, rough: 0.7, size: 512, name: "dough",
    f: (u, v) => { const a = u * TAU, b = v * TAU, k = r * (1 + 0.06 * fbm(Math.cos(a) * 2 + seed, Math.sin(a) * 2, b)); return [Math.cos(a) * (R + k * Math.cos(b)), r * 0.86 + k * 0.86 * Math.sin(b), Math.sin(a) * (R + k * Math.cos(b))]; },
    color: (u, v) => { const band = 1 - smooth(0.02, 0.09, Math.min(v, 1 - v)); return mix(mix(rgb("#c98238"), rgb("#a05c20"), 0.4 + fbm(u * 16, v * 10, seed) * 1.6), rgb("#f1d29a"), band * 0.85); } }));
  const low = (a) => -0.08 + 0.2 * Math.sin(a * 5 + seed) + 0.13 * Math.sin(a * 11 + seed * 3), k = r * 1.075;
  parts.push(surface({ nu: 150, nv: 44, rough: 0.16, size: 64, name: "glaze", side: THREE.DoubleSide,
    f: (u, v) => { const a = u * TAU, s = low(a), b = s + (Math.PI - 2 * s + 0.12) * v, e = 1 - 0.09 * (Math.abs(v - 0.5) * 2) ** 8; return [Math.cos(a) * (R + k * e * Math.cos(b)), r * 0.86 + k * 0.88 * e * Math.sin(b), Math.sin(a) * (R + k * e * Math.cos(b))]; },
    color: () => rgb(glaze) }));
  if (sprinkles) {
    const rnd = random(seed * 9 + 1);
    for (const tint of ["#fff4e0", "#ffcf3f", "#66c6c0", "#ff7c5c"]) parts.push(scatter(new THREE.CapsuleGeometry(0.075, 0.34, 3, 6), Array.from({ length: 34 }, () => { const a = rnd() * TAU, b = 0.55 + rnd() * 2.05, q = k + 0.05; return [[Math.cos(a) * (R + q * Math.cos(b)), r * 0.86 + q * 0.88 * Math.sin(b), Math.sin(a) * (R + q * Math.cos(b))], [Math.PI / 2, 0, rnd() * TAU]]; }), plain(tint, 0.4, "sprinkle")));
  }
  return group(parts);
}

export function donuts({ look = "berry" } = {}) {
  const tones = look === "berry" ? ["#e0648d", "#5a2c18", "#f6ead4"] : ["#4a2112", "#4a2112", "#6b3417"];
  return group(plate(12.8, "#dfe4e2", "#c6cecb"), place(donut(tones[0], 1, true), -4.3, 0.55, 2.7), place(donut(tones[1], 2, look !== "berry"), 4.6, 0.55, 2.3), place(donut(tones[2], 3, look === "berry"), 0.2, 2.75, -2.4, -0.5, 0.4, 0));
}

export function cheesecake() {
  const L = 11.5, half = 0.36, parts = [plate(11.5, "#f4f1ee", "#ded7d2")], top = 6.1, base = 0.55;
  const tip = -6.2, at = (s, t) => { const a = (s - 0.5) * 2 * half, r = 0.25 + t * L; return [tip + Math.cos(a) * r, Math.sin(a) * r]; };
  const creamy = (u, v) => mix(rgb("#fff3d6"), rgb("#f3dba6"), 0.35 + fbm(u * 10, v * 8) * 1.1), bake = (u, v) => mix(rgb("#b57a3c"), rgb("#7f4d21"), 0.5 + fbm(u * 30, v * 20) * 1.8);
  const layered = (u, v) => v < 0.19 + 0.012 * noise(u * 20, 1) ? bake(u, v * 0.3) : v > 0.965 ? mix(creamy(u, v), rgb("#e0a95a"), 0.6) : creamy(u, v);
  const wall = (path) => surface({ closed: false, nu: 60, nv: 40, side: THREE.DoubleSide, rough: 0.55, size: 512, name: "cheesecake", f: (u, v) => { const [x, z] = path(u); return [x, base + v * (top - base), z]; }, color: layered, bump: (u, v) => (v < 0.19 ? 2.5 : 0.5) * fbm(u * 40, v * 30) });
  parts.push(wall((u) => at(0, u)), wall((u) => at(1, 1 - u)), wall((u) => at(u, 1)), wall((u) => at(1 - u, 0)));
  parts.push(surface({ closed: false, nu: 50, nv: 30, side: THREE.DoubleSide, rough: 0.5, size: 256, name: "top", f: (u, v) => { const [x, z] = at(u, v); return [x, top, z]; }, color: (u, v) => mix(rgb("#f6dfae"), rgb("#d9a154"), 0.35 + smooth(0.8, 1, v) * 0.5 + fbm(u * 8, v * 8)) }));
  parts.push(surface({ closed: false, nu: 90, nv: 70, side: THREE.DoubleSide, rough: 0.1, size: 64, name: "coulis",
    f(u, v) { // A pool that spills over one cut side.
      const t = 0.22 + 0.74 * v, spill = 1.35 * Math.max(0, Math.sin(v * 9 + 0.6)) ** 2 + 0.5 * Math.max(0, Math.sin(v * 21)) ** 2, s = u * (1 + 0.42 * spill), [x, z] = at(Math.min(1, Math.max(0.12, s)), t);
      const over = Math.max(0, s - 1) * 7, edge = Math.min(u, 1 - u, v, 1 - v); return [x, top + 0.02 + 0.16 * smooth(0, 0.08, edge) - over, z + (over > 0 ? 0.09 : 0)];
    }, color: (u, v) => mix(rgb("#a3122f"), rgb("#6e0a1f"), 0.4 + noise(u * 6, v * 6)) }));
  for (const [t, s, r] of [[0.78, 0.32, 1.1], [0.84, 0.66, 1.15], [0.6, 0.5, 1.05]]) { const [x, z] = at(s, t); parts.push(place(raspberry(r), x, top + r * 0.85, z, 0.3, t * 9, 0.2)); }
  { const [x, z] = at(0.45, 0.93); parts.push(blueberry(x, top + 0.1, z, 0.8)); }
  parts.push(place(leaf(2.6, 0.8, ["#3f7d36", "#7db560"]), ...(() => { const [x, z] = at(0.5, 0.7); return [x, top + 1.9, z]; })(), 0.5, 1, 0.2));
  parts.push(place(raspberry(1.1), 3.4, 1.4, 6.6, 0.7, 0, 0.3), blueberry(5.2, 0.8, 5.6), blueberry(1.6, 0.8, 7.4));
  return group(parts);
}
