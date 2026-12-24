// Draw saved 3D packages on <canvas data-model>. Points, colours and counts come from
// /ai/models/<id>/points, which reads the hash-checked package; nothing is filled in or smoothed.
// Textured surface packages are drawn from their own GLB with WebGL (photo texture, soft light).
//
// The main viewer shows one model, or two that turn together. Previews are loaded one at a time,
// only while they are in view, after the main viewer. They all share one WebGL context: a browser
// keeps about sixteen, and drops the oldest when a page asks for more.

const PREVIEW_POINTS = 4000;
const PREVIEW_TEXTURE = 512;
const KEPT_PREVIEWS = 3;

async function load(id, preview) {
  const limit = preview ? `?limit=${PREVIEW_POINTS}` : "";
  const response = await fetch(`/ai/models/${encodeURIComponent(id)}/points${limit}`, { cache: "no-store" });
  if (!response.ok) throw new Error("unavailable");
  const data = await response.json();
  return data.kind === "mesh" ? loadMesh(data, preview) : prepare(data);
}

function prepare(data) {
  // Frame the bulk of the saved points: centre on the median and size to the 92nd percentile
  // distance, so a few far strays do not shrink the food. Every point is still drawn.
  const n = data.points.length / 3;
  const median = [0, 1, 2].map((a) => {
    const values = Array.from({ length: n }, (_, i) => data.points[i * 3 + a]).sort((x, y) => x - y);
    return values[Math.floor(n / 2)] ?? 0;
  });
  const distances = Array.from({ length: n }, (_, i) => Math.hypot(
    data.points[i * 3] - median[0], data.points[i * 3 + 1] - median[1], data.points[i * 3 + 2] - median[2],
  )).sort((x, y) => x - y);
  const radius = distances[Math.floor(n * 0.92)] || 1;
  const xyz = new Float32Array(n * 3);
  for (let i = 0; i < n; i++) {
    for (let a = 0; a < 3; a++) xyz[i * 3 + a] = (data.points[i * 3 + a] - median[a]) / radius;
  }
  return { ...data, n, xyz, rgb: data.colors };
}

async function loadMesh(data, preview) {
  const response = await fetch(data.glb, { cache: "no-store" });
  if (!response.ok) throw new Error("unavailable");
  const bytes = await response.arrayBuffer();
  const view = new DataView(bytes);
  if (view.getUint32(0, true) !== 0x46546c67) throw new Error("not glb");
  const jsonLength = view.getUint32(12, true);
  const doc = JSON.parse(new TextDecoder().decode(new Uint8Array(bytes, 20, jsonLength)));
  const bin = 20 + jsonLength + 8;
  const slice = (index) => {
    const v = doc.bufferViews[index];
    return bytes.slice(bin + (v.byteOffset || 0), bin + (v.byteOffset || 0) + v.byteLength);
  };
  const primitive = doc.meshes[0].primitives[0];
  const attribute = (name) => slice(doc.accessors[primitive.attributes[name]].bufferView);
  const position = new Float32Array(attribute("POSITION"));
  const lo = [Infinity, Infinity, Infinity], hi = [-Infinity, -Infinity, -Infinity];
  for (let i = 0; i < position.length; i += 3) {
    for (let a = 0; a < 3; a++) {
      lo[a] = Math.min(lo[a], position[i + a]);
      hi[a] = Math.max(hi[a], position[i + a]);
    }
  }
  const centre = lo.map((v, a) => (v + hi[a]) / 2);
  const radius = Math.hypot(hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]) / 2 || 1;
  for (let i = 0; i < position.length; i += 3) {
    for (let a = 0; a < 3; a++) position[i + a] = (position[i + a] - centre[a]) / radius;
  }
  const image = doc.images[doc.textures[doc.materials[0].pbrMetallicRoughness.baseColorTexture.index].source];
  const texture = await createImageBitmap(
    new Blob([slice(image.bufferView)], { type: image.mimeType }),
    preview ? { resizeWidth: PREVIEW_TEXTURE, resizeHeight: PREVIEW_TEXTURE } : {},
  );
  return {
    ...data,
    mesh: true,
    position,
    normal: new Float32Array(attribute("NORMAL")),
    uv: new Float32Array(attribute("TEXCOORD_0")),
    index: new Uint32Array(slice(doc.accessors[primitive.indices].bufferView)),
    texture,
  };
}

const VERTEX = `#version 300 es
in vec3 p; in vec3 n; in vec2 t;
uniform mat4 m; uniform mat4 v;
out vec3 vn; out vec2 vt;
void main() { vn = mat3(m) * n; vt = t; gl_Position = v * m * vec4(p, 1.0); }`;
const FRAGMENT = `#version 300 es
precision highp float;
in vec3 vn; in vec2 vt; uniform sampler2D tex; out vec4 colour;
void main() {
  vec3 n = normalize(vn); if (!gl_FrontFacing) n = -n;
  float key = max(dot(n, normalize(vec3(0.4, 1.0, 0.5))), 0.0);
  float sky = 0.5 + 0.5 * n.y;
  vec3 base = texture(tex, vt).rgb;
  colour = vec4(min(base * (0.72 + 0.18 * sky + 0.3 * key), vec3(1.0)), 1.0);
}`;

class Renderer {
  constructor(canvas) {
    const gl = canvas.getContext("webgl2", { antialias: true, preserveDrawingBuffer: true });
    if (!gl) throw new Error("webgl2 unavailable");
    this.canvas = canvas;
    this.gl = gl;
    const compile = (type, source) => {
      const shader = gl.createShader(type);
      gl.shaderSource(shader, source);
      gl.compileShader(shader);
      return shader;
    };
    this.program = gl.createProgram();
    gl.attachShader(this.program, compile(gl.VERTEX_SHADER, VERTEX));
    gl.attachShader(this.program, compile(gl.FRAGMENT_SHADER, FRAGMENT));
    gl.linkProgram(this.program);
    if (!gl.getProgramParameter(this.program, gl.LINK_STATUS)) throw new Error("shader");
  }

  // Hold one model on the graphics card at a time; the one before it is released.
  use(model) {
    if (this.model === model) return;
    const gl = this.gl;
    this.release?.();
    const buffers = [];
    const buffer = (target, data) => {
      const made = gl.createBuffer();
      gl.bindBuffer(target, made);
      gl.bufferData(target, data, gl.STATIC_DRAW);
      buffers.push(made);
    };
    const attribute = (name, data, size) => {
      const location = gl.getAttribLocation(this.program, name);
      buffer(gl.ARRAY_BUFFER, data);
      gl.enableVertexAttribArray(location);
      gl.vertexAttribPointer(location, size, gl.FLOAT, false, 0, 0);
    };
    const vao = gl.createVertexArray();
    gl.bindVertexArray(vao);
    attribute("p", model.position, 3);
    attribute("n", model.normal, 3);
    attribute("t", model.uv, 2);
    buffer(gl.ELEMENT_ARRAY_BUFFER, model.index);
    const texture = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, texture);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, model.texture);
    gl.generateMipmap(gl.TEXTURE_2D);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    this.model = model;
    this.release = () => {
      gl.deleteVertexArray(vao);
      gl.deleteTexture(texture);
      for (const made of buffers) gl.deleteBuffer(made);
    };
  }

  draw(model, width, height, yaw, pitch, zoom) {
    const { canvas, gl } = this;
    if (canvas.width !== width || canvas.height !== height) {
      canvas.width = width;
      canvas.height = height;
    }
    this.use(model);
    gl.viewport(0, 0, width, height);
    gl.clearColor(0, 0, 0, 0);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    gl.enable(gl.DEPTH_TEST);
    gl.useProgram(this.program);
    const cy = Math.cos(yaw), sy = Math.sin(yaw), cp = Math.cos(pitch), sp = Math.sin(pitch);
    // Same turn as the point view: yaw about Y, then pitch towards the viewer (column-major).
    const turn = [cy, sy * sp, sy * cp, 0, 0, cp, -sp, 0, sy, -cy * sp, -cy * cp, 0, 0, 0, 0, 1];
    const f = 1 / Math.tan(0.35), aspect = width / height, near = 0.1, far = 20;
    const a = (far + near) / (near - far), b = (2 * far * near) / (near - far);
    const distance = 4.4 / zoom; // perspective(...) * translate(0, 0, -distance)
    const view = [f / aspect, 0, 0, 0, 0, f, 0, 0, 0, 0, a, -1, 0, 0, b - a * distance, distance];
    gl.uniformMatrix4fv(gl.getUniformLocation(this.program, "m"), false, turn);
    gl.uniformMatrix4fv(gl.getUniformLocation(this.program, "v"), false, view);
    gl.drawElements(gl.TRIANGLES, model.index.length, gl.UNSIGNED_INT, 0);
  }
}

function drawPoints(context, model, width, height, yaw, pitch, zoom, dot) {
  context.clearRect(0, 0, width, height);
  const cy = Math.cos(yaw), sy = Math.sin(yaw), cp = Math.cos(pitch), sp = Math.sin(pitch);
  const scale = Math.min(width, height) * 0.4 * zoom;
  const n = model.n, depth = new Float32Array(n), sx = new Float32Array(n), syy = new Float32Array(n);
  const order = new Uint32Array(n);
  for (let i = 0; i < n; i++) {
    const x = model.xyz[i * 3], y = model.xyz[i * 3 + 1], z = model.xyz[i * 3 + 2];
    const x1 = x * cy + z * sy, z1 = -x * sy + z * cy;
    const y2 = y * cp - z1 * sp, z2 = y * sp + z1 * cp;
    const perspective = 3 / (3 + z2);
    sx[i] = width / 2 + x1 * scale * perspective;
    syy[i] = height / 2 - y2 * scale * perspective;
    depth[i] = z2;
    order[i] = i;
  }
  order.sort((a, b) => depth[b] - depth[a]);
  const size = Math.max(1.5, dot * Math.sqrt(zoom));
  for (const i of order) {
    context.fillStyle = `rgb(${model.rgb[i * 3]},${model.rgb[i * 3 + 1]},${model.rgb[i * 3 + 2]})`;
    context.fillRect(sx[i] - size / 2, syy[i] - size / 2, size, size);
  }
}

// Surfaces rest on the floor (Y up), so they are seen from above; point packages keep their framing.
const tilt = (model) => (model.mesh ? -0.55 : 0.45);
const STEEPEST = 1.45;

function pixels(canvas) {
  const ratio = Math.min(window.devicePixelRatio || 1, 2);
  return {
    ratio,
    width: Math.round(canvas.clientWidth * ratio) || canvas.width,
    height: Math.round(canvas.clientHeight * ratio) || canvas.height,
  };
}

// Drag with the pointer; two fingers pinch when the view can zoom.
function draggable(canvas, turn, zoom) {
  const pointers = new Map();
  let pinch = 0;
  canvas.addEventListener("pointerdown", (event) => {
    canvas.setPointerCapture(event.pointerId);
    pointers.set(event.pointerId, [event.clientX, event.clientY]);
  });
  canvas.addEventListener("pointermove", (event) => {
    const last = pointers.get(event.pointerId);
    if (!last) return;
    pointers.set(event.pointerId, [event.clientX, event.clientY]);
    if (pointers.size === 2 && zoom) {
      const [a, b] = [...pointers.values()];
      const distance = Math.hypot(a[0] - b[0], a[1] - b[1]);
      if (pinch) zoom(distance / pinch);
      pinch = distance;
      return;
    }
    turn((event.clientX - last[0]) * 0.01, (event.clientY - last[1]) * 0.01);
  });
  const end = (event) => {
    pointers.delete(event.pointerId);
    pinch = 0;
  };
  canvas.addEventListener("pointerup", end);
  canvas.addEventListener("pointercancel", end);
}

// The main viewer. Every view follows one camera, so two compared models turn together.
class Camera {
  constructor(canvases) {
    this.views = canvases.map((canvas) => new View(canvas, this));
    this.spinning = false;
    this.reset();
    addEventListener("resize", () => this.draw());
  }

  show() {
    return Promise.all(this.views.map((view) => view.show()));
  }

  reset() {
    this.yaw = -0.6;
    this.pitch = 0;
    this.zoom = 1.4;
    this.draw();
  }

  turn(dx, dy, base = 0) {
    this.yaw += dx;
    this.pitch = Math.max(-STEEPEST - base, Math.min(STEEPEST - base, this.pitch + dy));
    this.draw();
  }

  scale(factor) {
    this.zoom = Math.max(0.4, Math.min(6, this.zoom * factor));
    this.draw();
  }

  draw() {
    if (this.frame) return;
    this.frame = requestAnimationFrame(() => {
      this.frame = 0;
      for (const view of this.views) view.draw();
    });
  }

  spin(button) {
    this.spinning = !this.spinning;
    button.setAttribute("aria-pressed", String(this.spinning));
    const step = () => {
      if (!this.spinning) return;
      this.turn(0.01, 0);
      requestAnimationFrame(step);
    };
    if (this.spinning && !matchMedia("(prefers-reduced-motion: reduce)").matches) requestAnimationFrame(step);
  }
}

class View {
  constructor(canvas, camera) {
    this.canvas = canvas;
    this.camera = camera;
    this.status = canvas.parentElement.querySelector("[data-viewer-status]");
    const turn = (dx, dy) => camera.turn(dx, dy, this.model ? tilt(this.model) : 0);
    draggable(canvas, turn, (factor) => camera.scale(factor));
    canvas.addEventListener("wheel", (event) => {
      event.preventDefault();
      camera.scale(event.deltaY < 0 ? 1.1 : 1 / 1.1);
    }, { passive: false });
    canvas.closest(".viewer-frame")?.addEventListener("keydown", (event) => {
      const keys = {
        ArrowLeft: () => turn(-0.15, 0), ArrowRight: () => turn(0.15, 0),
        ArrowUp: () => turn(0, -0.15), ArrowDown: () => turn(0, 0.15),
        "+": () => camera.scale(1.2), "=": () => camera.scale(1.2), "-": () => camera.scale(1 / 1.2),
        "0": () => camera.reset(),
      };
      if (keys[event.key]) {
        event.preventDefault();
        keys[event.key]();
      }
    });
  }

  async show() {
    try {
      const model = await load(this.canvas.dataset.model, false);
      if (model.mesh) this.renderer = new Renderer(this.canvas);
      this.model = model;
      this.draw();
      this.status.textContent = model.mesh
        ? `Textured surface: ${model.triangles?.toLocaleString() ?? "?"} triangles, ${model.texture_px}px photo texture`
        : `${model.shown.toLocaleString()} of ${model.total.toLocaleString()} saved points shown`;
      this.canvas.dataset.ready = "true";
    } catch {
      this.model = null;
      this.status.textContent = "This saved model could not be read.";
      this.canvas.dataset.ready = "error";
    }
  }

  draw() {
    const { canvas, model } = this;
    if (!model) return;
    const { ratio, width, height } = pixels(canvas);
    const { yaw, zoom } = this.camera;
    const pitch = Math.max(-STEEPEST, Math.min(STEEPEST, this.camera.pitch + tilt(model)));
    if (model.mesh) {
      this.renderer.draw(model, width, height, yaw, pitch, zoom);
      return;
    }
    if (canvas.width !== width || canvas.height !== height) {
      canvas.width = width;
      canvas.height = height;
    }
    drawPoints(canvas.getContext("2d"), model, width, height, yaw, pitch, zoom, 2.2 * ratio);
  }
}

// Previews: a still picture until it is dragged. Only the last few keep their model in memory.
const kept = new Map();
let shared = null;

async function previewModel(id) {
  const model = kept.get(id) ?? await load(id, true);
  kept.delete(id);
  kept.set(id, model);
  if (kept.size > KEPT_PREVIEWS) {
    const [oldest] = kept.keys();
    kept.get(oldest).texture?.close();
    kept.delete(oldest);
  }
  return model;
}

class Preview {
  constructor(canvas) {
    this.canvas = canvas;
    this.box = canvas.parentElement;
    this.yaw = -0.6;
    this.pitch = null;
    draggable(canvas, (dx, dy) => {
      this.yaw += dx;
      this.pitch = Math.max(-STEEPEST, Math.min(STEEPEST, this.pitch + dy));
      void this.draw().catch(() => {});
    });
  }

  async show() {
    this.box.dataset.state = "loading";
    try {
      await this.draw();
      this.canvas.dataset.ready = "true";
      delete this.box.dataset.state;
    } catch {
      this.canvas.dataset.ready = "error";
      this.box.dataset.state = "failed";
    }
  }

  async draw() {
    const { canvas } = this;
    const model = await previewModel(canvas.dataset.model);
    this.pitch ??= tilt(model);
    const { ratio, width, height } = pixels(canvas);
    canvas.width = width;
    canvas.height = height;
    const context = canvas.getContext("2d");
    if (model.mesh) {
      shared ??= new Renderer(document.createElement("canvas"));
      shared.draw(model, width, height, this.yaw, this.pitch, 1.4);
      context.drawImage(shared.canvas, 0, 0);
    } else {
      drawPoints(context, model, width, height, this.yaw, this.pitch, 1.4, 1.6 * ratio);
    }
  }
}

const mains = [...document.querySelectorAll("canvas[data-interactive]")];
let first = Promise.resolve();
if (mains.length) {
  const camera = new Camera(mains);
  const actions = {
    reset: () => camera.reset(),
    in: () => camera.scale(1.25),
    out: () => camera.scale(1 / 1.25),
  };
  for (const button of document.querySelectorAll("[data-view]")) {
    button.addEventListener("click", () => {
      if (button.dataset.view === "spin") camera.spin(button);
      else actions[button.dataset.view]();
    });
  }
  first = camera.show();
}

const waiting = new Set();
let working = false;

async function work() {
  if (working) return;
  working = true;
  await first;
  while (waiting.size) {
    const [preview] = waiting;
    waiting.delete(preview);
    watcher.unobserve(preview.canvas);
    await preview.show();
  }
  working = false;
}

const previews = new Map();
const watcher = new IntersectionObserver((entries) => {
  for (const { target, isIntersecting } of entries) {
    if (isIntersecting) waiting.add(previews.get(target));
    else waiting.delete(previews.get(target));
  }
  void work();
}, { rootMargin: "120px" });
for (const canvas of document.querySelectorAll("canvas.model-canvas--thumb[data-model]")) {
  previews.set(canvas, new Preview(canvas));
  watcher.observe(canvas);
}
