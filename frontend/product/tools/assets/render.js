// Exports GLB and USDZ and renders photos of the same models with a dome of shadowed lights.
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";
import { GLTFExporter } from "three/addons/exporters/GLTFExporter.js";
import { USDZExporter } from "three/addons/exporters/USDZExporter.js";
import { THREE, noise, quality } from "./kit.js";
import * as foods from "./foods.js";

const base64 = (buffer) => new Promise((done) => { const r = new FileReader(); r.onload = () => done(r.result.split(",")[1]); r.readAsDataURL(new Blob([buffer])); });

let renderer, environment;
function setup() {
  if (renderer) return;
  renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: true });
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFShadowMap;
  renderer.toneMapping = THREE.NoToneMapping;
  environment = new THREE.PMREMGenerator(renderer).fromScene(new RoomEnvironment(), 0.03).texture;
}

function build(name, options) {
  const { draft, light, ...rest } = options ?? {};
  Object.assign(quality, draft ? { mesh: 0.34, texture: 0.22, lumps: 0.28 } : light ? { mesh: 0.42, texture: 0.5, lumps: 0 } : { mesh: 1, texture: 1, lumps: 0 });
  const model = foods[name](rest);
  Object.assign(quality, { mesh: 1, texture: 1, lumps: 0 });
  const box = new THREE.Box3().setFromObject(model), size = box.getSize(new THREE.Vector3()), centre = box.getCenter(new THREE.Vector3());
  const root = new THREE.Group(), k = 0.24 / Math.max(size.x, size.z); // Display width used by ai.ar_model.
  model.position.set(-centre.x * k, -box.min.y * k, -centre.z * k);
  model.scale.setScalar(k);
  root.add(model);
  root.updateMatrixWorld(true);
  return root;
}

window.exportModel = async (name, options) => {
  setup();
  const root = build(name, options), scene = new THREE.Scene();
  scene.add(root);
  scene.updateMatrixWorld(true);
  const glb = await new GLTFExporter().parseAsync(scene, { binary: true });
  const exporter = new USDZExporter();
  exporter.setTextureUtils?.({ decompress: () => { throw new Error("no compressed textures"); } });
  const small = new THREE.Scene(); // USDZ stores the mesh as text, so phones get a lighter mesh.
  small.add(build(name, { ...options, light: true }));
  small.updateMatrixWorld(true);
  const usdz = await exporter.parseAsync(small, { maxTextureSize: 1024, quickLookCompatible: true });
  const size = new THREE.Box3().setFromObject(root).getSize(new THREE.Vector3());
  let triangles = 0;
  root.traverse((o) => { if (o.isMesh) triangles += (o.geometry.index?.count ?? o.geometry.attributes.position.count) / 3; });
  return { glb: await base64(glb), usdz: await base64(usdz), extent: size.toArray().map((x) => +x.toFixed(4)), triangles };
};

window.renderPhoto = async (name, options, view) => {
  setup();
  const { width, height, azimuth = 30, elevation = 28, zoom = 1, ground = "#4a2542", surfaceTone = "#5b3152", lights = 90, transparent = false, target = 0 } = view;
  renderer.setSize(width, height, false);
  const scene = new THREE.Scene(), root = build(name, options);
  scene.environment = environment;
  scene.environmentIntensity = 0.32;
  scene.add(root);
  root.traverse((o) => { if (o.isMesh && o.material.map) o.material.map.anisotropy = 16; });
  const height3d = new THREE.Box3().setFromObject(root).max.y;
  const floorMaterial = transparent ? new THREE.ShadowMaterial({ opacity: 0.5 }) : new THREE.MeshStandardMaterial({ color: surfaceTone, roughness: 0.85 });
  const floor = new THREE.Mesh(new THREE.PlaneGeometry(8, 8), floorMaterial);
  floor.rotation.x = -Math.PI / 2; floor.receiveShadow = true;
  if (transparent) floor.visible = false;
  scene.add(floor);
  if (!transparent) { scene.background = new THREE.Color(ground); scene.fog = new THREE.Fog(new THREE.Color(ground), 1.1, 3.2); }
  const camera = new THREE.PerspectiveCamera(24, width / height, 0.01, 20), a = (azimuth * Math.PI) / 180, e = (elevation * Math.PI) / 180, d = 0.78 / zoom;
  camera.position.set(Math.sin(a) * Math.cos(e) * d, Math.sin(e) * d + height3d * 0.42, Math.cos(a) * Math.cos(e) * d);
  camera.lookAt(0, height3d * 0.42 + target, 0);
  const light = new THREE.DirectionalLight(0xffffff, 1);
  light.castShadow = true;
  light.shadow.mapSize.set(2048, 2048);
  Object.assign(light.shadow.camera, { left: -0.24, right: 0.24, top: 0.24, bottom: -0.24, near: 0.1, far: 3 });
  light.shadow.bias = -0.0004; light.shadow.normalBias = 0.0009; light.shadow.radius = 2;
  scene.add(light);
  const pixels = new Float32Array(width * height * 4);
  const target3d = new THREE.WebGLRenderTarget(width, height, { type: THREE.FloatType, samples: 4 });
  const sum = new THREE.WebGLRenderTarget(width, height, { type: THREE.FloatType, depthBuffer: false });
  const adder = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), new THREE.ShaderMaterial({ uniforms: { map: { value: target3d.texture } }, depthTest: false, transparent: true, blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneFactor, blendSrcAlpha: THREE.OneFactor, blendDstAlpha: THREE.OneFactor, vertexShader: "varying vec2 q; void main(){ q = uv; gl_Position = vec4(position.xy, 0., 1.); }", fragmentShader: "uniform sampler2D map; varying vec2 q; void main(){ gl_FragColor = texture2D(map, q); }" }));
  const flat = new THREE.Scene(), flatCamera = new THREE.Camera();
  adder.frustumCulled = false; flat.add(adder);
  renderer.setClearColor(0, 0);
  renderer.setRenderTarget(sum); renderer.clear();
  for (let i = 0; i < lights; i++) { // A large window behind the dish plus a sky dome, averaged.
    const key = i % 5 < 2, t = (i + 0.5) / lights, p = i * 2.399963;
    const dir = key ? new THREE.Vector3(-0.75 + 0.5 * Math.sin(p), 0.95 + 0.25 * Math.cos(p * 1.7), -0.65 + 0.4 * Math.cos(p)).normalize() : new THREE.Vector3(Math.cos(p) * Math.sqrt(1 - t * t * 0.9), 0.25 + t * 0.85, Math.sin(p) * Math.sqrt(1 - t * t * 0.9)).normalize();
    light.position.copy(dir.applyAxisAngle(new THREE.Vector3(0, 1, 0), a));
    light.intensity = key ? 6.6 : 1.35;
    light.color.set(key ? "#fff0dc" : "#eef1ff");
    camera.setViewOffset(width, height, ((i * 0.618) % 1) - 0.5, ((i * 0.414) % 1) - 0.5, width, height);
    renderer.setRenderTarget(target3d);
    renderer.render(scene, camera);
    renderer.setRenderTarget(sum);
    renderer.autoClear = false;
    renderer.render(flat, flatCamera);
    renderer.autoClear = true;
  }
  renderer.readRenderTargetPixels(sum, 0, 0, width, height, pixels);
  renderer.setRenderTarget(null);
  const out = document.createElement("canvas"); out.width = width; out.height = height;
  const g = out.getContext("2d"), image = g.createImageData(width, height);
  const curve = (x) => { const v = x * 0.95, m = v <= 0.72 ? v : 0.72 + 0.28 * (1 - Math.exp(-(v - 0.72) / 0.28)); return (m <= 0.0031308 ? m * 12.92 : 1.055 * m ** (1 / 2.4) - 0.055) * 255; };
  for (let y = 0; y < height; y++) for (let x = 0; x < width; x++) {
    const s = ((height - 1 - y) * width + x) * 4, o = (y * width + x) * 4, alpha = transparent ? pixels[s + 3] / lights : 1, w = alpha > 0 ? 1 / (lights * alpha) : 0;
    const vignette = transparent ? 1 : 1 - 0.28 * (((x / width - 0.5) ** 2 + (y / height - 0.5) ** 2) * 2), grain = transparent ? 0 : 1.6 * noise(x * 0.9, y * 0.9);
    const tone = [0, 1, 2].map((c) => curve(pixels[s + c] * w * vignette) / 255), grey = tone[0] * 0.3 + tone[1] * 0.59 + tone[2] * 0.11;
    for (let c = 0; c < 3; c++) { // A gentle contrast curve and a little more colour.
      const v = Math.min(1, Math.max(0, grey + (tone[c] - grey) * 1.14)), punch = v * v * (3 - 2 * v);
      image.data[o + c] = (v * 0.55 + punch * 0.45) * 255 + grain;
    }
    image.data[o + 3] = alpha * 255;
  }
  g.putImageData(image, 0, 0);
  target3d.dispose();
  return out.toDataURL("image/webp", 0.86).split(",")[1];
};
window.ready = true;
