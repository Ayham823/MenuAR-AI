// Draw saved 3D packages on <canvas data-model>. Points, colours and counts come from
// /ai/models/<id>/points, which reads the hash-checked package; nothing is filled in or smoothed.
// Textured surface packages are drawn from their own GLB with WebGL (photo texture, soft light,
// and the baked ambient occlusion of colmap-surface-v2 packages when present).
// Thumbnails render once when visible and turn while dragged; the main viewer adds zoom, reset,
// a turntable and keyboard control.

const cache = new Map();
const THUMB_POINTS = 4000;

function load(id) {
  if (!cache.has(id)) {
    cache.set(id, fetch(`/ai/models/${encodeURIComponent(id)}/points`, { cache: "no-store" })
      .then((response) => {
        if (!response.ok) throw new Error("unavailable");
        return response.json();
      })
      .then((data) => (data.kind === "mesh" ? loadMesh(data) : prepare(data))));
  }
  return cache.get(id);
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

async function loadMesh(data) {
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
  const bitmap = (index) => {
    const image = doc.images[doc.textures[index].source];
    return createImageBitmap(new Blob([slice(image.bufferView)], { type: image.mimeType }));
  };
  const material = doc.materials[0];
  const texture = await bitmap(material.pbrMetallicRoughness.baseColorTexture.index);
  const occlusion = material.occlusionTexture ? await bitmap(material.occlusionTexture.index) : null;
  return {
    ...data,
    mesh: true,
    position,
    normal: new Float32Array(attribute("NORMAL")),
    uv: new Float32Array(attribute("TEXCOORD_0")),
    index: new Uint32Array(slice(doc.accessors[primitive.indices].bufferView)),
    texture,
    occlusion,
  };
}

const VERTEX = `#version 300 es
in vec3 p; in vec3 n; in vec2 t;
uniform mat4 m; uniform mat4 v;
out vec3 vn; out vec2 vt;
void main() { vn = mat3(m) * n; vt = t; gl_Position = v * m * vec4(p, 1.0); }`;
const FRAGMENT = `#version 300 es
precision highp float;
in vec3 vn; in vec2 vt; uniform sampler2D tex; uniform sampler2D orm; out vec4 colour;
void main() {
  vec3 n = normalize(vn); if (!gl_FrontFacing) n = -n;
  float key = max(dot(n, normalize(vec3(0.4, 1.0, 0.5))), 0.0);
  float sky = 0.5 + 0.5 * n.y;
  float ao = mix(1.0, texture(orm, vt).r, 0.6);
  vec3 base = texture(tex, vt).rgb;
  colour = vec4(min(base * ((0.72 + 0.18 * sky) * ao + 0.3 * key), vec3(1.0)), 1.0);
}`;

class Surface {
  constructor(canvas, model) {
    const gl = canvas.getContext("webgl2", { antialias: true, preserveDrawingBuffer: true });
    if (!gl) throw new Error("webgl2 unavailable");
    this.gl = gl;
    const compile = (type, source) => {
      const shader = gl.createShader(type);
      gl.shaderSource(shader, source);
      gl.compileShader(shader);
      return shader;
    };
    const program = gl.createProgram();
    gl.attachShader(program, compile(gl.VERTEX_SHADER, VERTEX));
    gl.attachShader(program, compile(gl.FRAGMENT_SHADER, FRAGMENT));
    gl.linkProgram(program);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw new Error("shader");
    this.program = program;
    const buffer = (name, data, size) => {
      const location = gl.getAttribLocation(program, name);
      gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
      gl.bufferData(gl.ARRAY_BUFFER, data, gl.STATIC_DRAW);
      gl.enableVertexAttribArray(location);
      gl.vertexAttribPointer(location, size, gl.FLOAT, false, 0, 0);
    };
    this.vao = gl.createVertexArray();
    gl.bindVertexArray(this.vao);
    buffer("p", model.position, 3);
    buffer("n", model.normal, 3);
    buffer("t", model.uv, 2);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, model.index, gl.STATIC_DRAW);
    this.count = model.index.length;
    const upload = (unit, source) => {
      gl.activeTexture(gl.TEXTURE0 + unit);
      gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
      if (source) {
        gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, source);
        gl.generateMipmap(gl.TEXTURE_2D);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
      } else {
        // no occlusion map: one white texel (nothing occluded)
        const white = new Uint8Array([255, 255, 255, 255]);
        gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, 1, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, white);
      }
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    };
    upload(0, model.texture);
    upload(1, model.occlusion);
    gl.useProgram(program);
    gl.uniform1i(gl.getUniformLocation(program, "tex"), 0);
    gl.uniform1i(gl.getUniformLocation(program, "orm"), 1);
  }

  draw(width, height, yaw, pitch, zoom) {
    const gl = this.gl;
    gl.viewport(0, 0, width, height);
    gl.clearColor(0, 0, 0, 0);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    gl.enable(gl.DEPTH_TEST);
    gl.useProgram(this.program);
    const cy = Math.cos(yaw), sy = Math.sin(yaw), cp = Math.cos(pitch), sp = Math.sin(pitch);
    // Same turn as the point view: yaw about Y, then pitch towards the viewer (column-major).
    const model = [cy, sy * sp, sy * cp, 0, 0, cp, -sp, 0, sy, -cy * sp, -cy * cp, 0, 0, 0, 0, 1];
    const f = 1 / Math.tan(0.35), aspect = width / height, near = 0.1, far = 20;
    const a = (far + near) / (near - far), b = (2 * far * near) / (near - far);
    const distance = 4.4 / zoom; // perspective(...) * translate(0, 0, -distance)
    const view = [f / aspect, 0, 0, 0, 0, f, 0, 0, 0, 0, a, -1, 0, 0, b - a * distance, distance];
    gl.uniformMatrix4fv(gl.getUniformLocation(this.program, "m"), false, model);
    gl.uniformMatrix4fv(gl.getUniformLocation(this.program, "v"), false, view);
    gl.bindVertexArray(this.vao);
    gl.drawElements(gl.TRIANGLES, this.count, gl.UNSIGNED_INT, 0);
  }
}

function thin(model, limit) {
  if (model.mesh || model.n <= limit) return model;
  const step = Math.ceil(model.n / limit), n = Math.floor(model.n / step);
  const xyz = new Float32Array(n * 3), rgb = new Array(n * 3);
  for (let i = 0; i < n; i++) {
    for (let a = 0; a < 3; a++) {
      xyz[i * 3 + a] = model.xyz[i * step * 3 + a];
      rgb[i * 3 + a] = model.rgb[i * step * 3 + a];
    }
  }
  return { ...model, n, xyz, rgb };
}

class View {
  constructor(canvas) {
    this.canvas = canvas;
    this.context = null;
    this.interactive = canvas.dataset.interactive === "true";
    this.status = canvas.parentElement.querySelector("[data-viewer-status]");
    this.reset();
    this.spin = false;
    this.bind();
  }

  reset() {
    this.yaw = -0.6;
    // surfaces rest on the floor (Y up): look down at them; point packages keep their framing
    this.pitch = this.model?.mesh ? -0.55 : 0.45;
    this.zoom = 1.4;
    this.draw();
  }

  async show(id) {
    this.canvas.dataset.model = id;
    if (this.status) this.status.textContent = "Loading saved points…";
    try {
      const model = await load(id);
      this.model = this.interactive ? model : thin(model, THUMB_POINTS);
      if (model.mesh) {
        this.replaceCanvas();
        this.surface = new Surface(this.canvas, model);
        this.pitch = -0.55;
      }
      if (this.status) {
        this.status.textContent = model.mesh
          ? `Textured surface: ${model.triangles?.toLocaleString() ?? "?"} triangles, ${model.texture_px}px photo texture`
          : `${model.shown.toLocaleString()} of ${model.total.toLocaleString()} saved points shown`;
      }
      this.canvas.dataset.ready = "true";
      this.draw();
    } catch {
      this.model = null;
      if (this.status) this.status.textContent = "This saved model could not be read.";
      this.canvas.dataset.ready = "error";
    }
  }

  replaceCanvas() {
    // A canvas keeps the first context type it was asked for; switching between a point
    // package (2D) and a surface (WebGL) needs a fresh element with the same attributes.
    if (!this.context && !this.surface) return;
    const fresh = this.canvas.cloneNode(false);
    this.canvas.replaceWith(fresh);
    this.canvas = fresh;
    this.context = null;
    this.surface = null;
    this.bind();
  }

  size() {
    const ratio = Math.min(window.devicePixelRatio || 1, 2);
    const width = Math.round(this.canvas.clientWidth * ratio) || this.canvas.width;
    const height = Math.round(this.canvas.clientHeight * ratio) || this.canvas.height;
    if (this.canvas.width !== width || this.canvas.height !== height) {
      this.canvas.width = width;
      this.canvas.height = height;
    }
    return { width, height, ratio };
  }

  draw() {
    const model = this.model;
    if (!model) return;
    const { width, height, ratio } = this.size();
    if (model.mesh) {
      this.surface?.draw(width, height, this.yaw, this.pitch, this.zoom);
      return;
    }
    if (this.surface) {
      this.replaceCanvas();
      return this.draw();
    }
    this.context ??= this.canvas.getContext("2d");
    const ctx = this.context;
    ctx.clearRect(0, 0, width, height);
    const cy = Math.cos(this.yaw), sy = Math.sin(this.yaw);
    const cp = Math.cos(this.pitch), sp = Math.sin(this.pitch);
    const scale = Math.min(width, height) * 0.4 * this.zoom;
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
    const dot = Math.max(1.5, (this.interactive ? 2.2 : 1.6) * ratio * Math.sqrt(this.zoom));
    for (const i of order) {
      ctx.fillStyle = `rgb(${model.rgb[i * 3]},${model.rgb[i * 3 + 1]},${model.rgb[i * 3 + 2]})`;
      ctx.fillRect(sx[i] - dot / 2, syy[i] - dot / 2, dot, dot);
    }
  }

  turn(dx, dy) {
    this.yaw += dx;
    this.pitch = Math.max(-1.45, Math.min(1.45, this.pitch + dy));
    this.draw();
  }

  scaleBy(factor) {
    this.zoom = Math.max(0.4, Math.min(6, this.zoom * factor));
    this.draw();
  }

  toggleSpin(button) {
    this.spin = !this.spin;
    button?.setAttribute("aria-pressed", String(this.spin));
    const step = () => {
      if (!this.spin) return;
      this.turn(0.01, 0);
      requestAnimationFrame(step);
    };
    if (this.spin && !matchMedia("(prefers-reduced-motion: reduce)").matches) requestAnimationFrame(step);
  }

  bind() {
    const canvas = this.canvas;
    const pointers = new Map();
    let pinch = 0;
    canvas.addEventListener("pointerdown", (event) => {
      canvas.setPointerCapture(event.pointerId);
      pointers.set(event.pointerId, [event.clientX, event.clientY]);
    });
    canvas.addEventListener("pointermove", (event) => {
      const last = pointers.get(event.pointerId);
      if (!last) return;
      if (pointers.size === 2 && this.interactive) {
        pointers.set(event.pointerId, [event.clientX, event.clientY]);
        const [a, b] = [...pointers.values()];
        const distance = Math.hypot(a[0] - b[0], a[1] - b[1]);
        if (pinch) this.scaleBy(distance / pinch);
        pinch = distance;
        return;
      }
      this.turn((event.clientX - last[0]) * 0.01, (event.clientY - last[1]) * 0.01);
      pointers.set(event.pointerId, [event.clientX, event.clientY]);
    });
    const end = (event) => {
      pointers.delete(event.pointerId);
      pinch = 0;
    };
    canvas.addEventListener("pointerup", end);
    canvas.addEventListener("pointercancel", end);
    if (!this.interactive) return;
    canvas.addEventListener("wheel", (event) => {
      event.preventDefault();
      this.scaleBy(event.deltaY < 0 ? 1.1 : 1 / 1.1);
    }, { passive: false });
    if (this.bound) return;
    this.bound = true;
    const frame = canvas.closest(".viewer-frame");
    frame?.addEventListener("keydown", (event) => {
      const keys = {
        ArrowLeft: () => this.turn(-0.15, 0), ArrowRight: () => this.turn(0.15, 0),
        ArrowUp: () => this.turn(0, -0.15), ArrowDown: () => this.turn(0, 0.15),
        "+": () => this.scaleBy(1.2), "=": () => this.scaleBy(1.2), "-": () => this.scaleBy(1 / 1.2),
        "0": () => this.reset(),
      };
      if (keys[event.key]) {
        event.preventDefault();
        keys[event.key]();
      }
    });
    addEventListener("resize", () => this.draw());
  }
}

const main = document.getElementById("model-view");
if (main) {
  const view = new View(main);
  view.show(main.dataset.model);
  const actions = {
    reset: () => view.reset(),
    in: () => view.scaleBy(1.25),
    out: () => view.scaleBy(1 / 1.25),
  };
  for (const button of document.querySelectorAll("[data-view]")) {
    button.addEventListener("click", () => {
      if (button.dataset.view === "spin") view.toggleSpin(button);
      else actions[button.dataset.view]();
    });
  }
  for (const pick of document.querySelectorAll("[data-pick]")) {
    pick.addEventListener("click", () => {
      const id = pick.dataset.pick;
      for (const other of document.querySelectorAll("[data-pick]")) {
        other.setAttribute("aria-pressed", String(other === pick));
      }
      for (const info of document.querySelectorAll("[data-model-info]")) {
        info.hidden = info.dataset.modelInfo !== id;
      }
      const url = new URL(location.href);
      url.searchParams.set("model", id);
      history.replaceState(null, "", url);
      view.reset();
      view.show(id);
    });
  }
}

const thumbs = [...document.querySelectorAll("canvas.model-canvas--thumb[data-model]")];
const reveal = (canvas) => new View(canvas).show(canvas.dataset.model);
if ("IntersectionObserver" in window) {
  const watcher = new IntersectionObserver((entries) => {
    for (const entry of entries) {
      if (entry.isIntersecting) {
        watcher.unobserve(entry.target);
        reveal(entry.target);
      }
    }
  }, { rootMargin: "200px" });
  thumbs.forEach((canvas) => watcher.observe(canvas));
} else {
  thumbs.forEach(reveal);
}
