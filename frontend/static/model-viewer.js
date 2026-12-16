// Draw saved 3D point packages on <canvas data-model>. Points, colours and counts come from
// /ai/models/<id>/points, which reads the hash-checked package; nothing is filled in or smoothed.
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
      .then(prepare));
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

function thin(model, limit) {
  if (model.n <= limit) return model;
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
    this.context = canvas.getContext("2d");
    this.interactive = canvas.dataset.interactive === "true";
    this.status = canvas.parentElement.querySelector("[data-viewer-status]");
    this.reset();
    this.spin = false;
    this.bind();
  }

  reset() {
    this.yaw = -0.6;
    this.pitch = 0.45;
    this.zoom = 1.4;
    this.draw();
  }

  async show(id) {
    this.canvas.dataset.model = id;
    if (this.status) this.status.textContent = "Loading saved points…";
    try {
      const model = await load(id);
      this.model = this.interactive ? model : thin(model, THUMB_POINTS);
      if (this.status) {
        this.status.textContent = `${model.shown.toLocaleString()} of ${model.total.toLocaleString()} saved points shown`;
      }
      this.canvas.dataset.ready = "true";
      this.draw();
    } catch {
      this.model = null;
      if (this.status) this.status.textContent = "This saved model could not be read.";
      this.canvas.dataset.ready = "error";
    }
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
