import { bindPage } from "./api.js";

const REFRESH_SECONDS = 10;
const SVG = "http://www.w3.org/2000/svg";
const STATES = {
  ok: ["Working", "good"], degraded: ["Needs attention", "warn"], failed: ["Failed", "bad"],
  unknown: ["Unknown", "neutral"], off: ["Off", "neutral"], missing: ["Not installed", "neutral"],
  not_available: ["Not available", "neutral"], review: ["Review", "warn"],
};
const SUMMARY = {
  ok: "Everything checked is working.",
  degraded: "The workspace is running. Some items need attention.",
  failed: "Something has failed. See Needs attention.",
};

const root = document.querySelector("[data-observability]");
const context = document.querySelector('meta[name="workspace-context"]')?.content;
const find = (name) => root.querySelector(`[data-obs-${name}]`);

function element(name, text, className) {
  const node = document.createElement(name);
  if (text !== undefined && text !== null) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function shape(name, attributes) {
  const node = document.createElementNS(SVG, name);
  for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
  return node;
}

function badge(state, ok) {
  const [name, tone] = STATES[state] ?? [state, "neutral"];
  const label = state === "ok" && ok ? ok : name;
  return element("span", label, `badge badge--${tone}`);
}

const known = (value) => typeof value === "number" && Number.isFinite(value);
const percent = (value) => known(value) ? `${value.toFixed(1)}%` : "Unknown";
const milliseconds = (value) => known(value) ? `${value < 10 ? value.toFixed(1) : Math.round(value)} ms` : "Unknown";
const seconds = (value) => known(value) ? `${value.toFixed(1)} s` : "Not measured";
function bytes(value) {
  if (!known(value)) return "Unknown";
  for (const [unit, size] of [["GiB", 2 ** 30], ["MiB", 2 ** 20], ["KiB", 2 ** 10]]) {
    if (value >= size) return `${(value / size).toFixed(1)} ${unit}`;
  }
  return `${value} B`;
}
const clock = (value) => new Date(value).toLocaleTimeString();
function duration(value) {
  const minutes = Math.floor(value / 60);
  return minutes < 60 ? `${minutes} min` : `${Math.floor(minutes / 60)} h ${minutes % 60} min`;
}

function fill(key, rows, empty) {
  const body = root.querySelector(`[data-rows="${key}"]`);
  const columns = [...body.closest("table").querySelectorAll("thead th")].map((head) => head.textContent);
  const line = () => {
    const row = element("tr");
    row.setAttribute("role", "row");
    return row;
  };
  if (!rows.length) {
    const cell = element("td", empty);
    cell.colSpan = columns.length;
    cell.setAttribute("role", "cell");
    const row = line();
    row.append(cell);
    body.replaceChildren(row);
    return;
  }
  body.replaceChildren(...rows.map((values) => {
    const row = line();
    values.forEach((value, index) => {
      const cell = element(index ? "td" : "th");
      if (index) {
        cell.setAttribute("role", "cell");
        cell.dataset.label = columns[index];
      } else cell.scope = "row";
      cell.append(value instanceof Node ? value : String(value));
      row.append(cell);
    });
    return row;
  }));
}

function problem(title, state, detail, cause, action) {
  const item = element("li");
  const head = element("div");
  head.append(element("strong", title), " ", badge(state));
  item.append(head);
  if (detail) item.append(element("p", detail));
  item.append(element("p", `Cause: ${cause}`), element("p", `Next step: ${action}`));
  return item;
}

const CHARTS = [
  ["process_cpu_percent", "Workspace CPU", percent, 100],
  ["host_cpu_percent", "Computer CPU", percent, 100],
  ["process_rss_bytes", "Workspace memory", bytes, null],
  ["host_memory_percent", "Computer memory in use", percent, 100],
];
const charts = new Map();

function createChart(label) {
  const figure = element("figure", undefined, "obs-chart");
  const value = element("strong");
  const svg = shape("svg", { viewBox: "0 0 100 40", preserveAspectRatio: "none", tabindex: "0", role: "img" });
  const line = shape("path", { class: "obs-line" });
  const hair = shape("line", { class: "obs-hair", y1: 0, y2: 40, visibility: "hidden" });
  svg.append(shape("line", { class: "obs-grid", x1: 0, x2: 100, y1: 40, y2: 40 }), line, hair);
  const note = element("small");
  figure.append(element("figcaption", label), value, svg, note);
  const chart = { figure, value, svg, line, hair, note, points: [], format: String, summary: "" };
  const show = (index) => {
    const point = chart.points[index];
    if (!point) return;
    chart.selected = index;
    hair.setAttribute("x1", point.x);
    hair.setAttribute("x2", point.x);
    hair.setAttribute("visibility", "visible");
    note.textContent = `${chart.format(point.value)} at ${clock(point.at)}`;
  };
  const clear = () => {
    hair.setAttribute("visibility", "hidden");
    chart.selected = undefined;
    note.textContent = chart.summary;
  };
  svg.addEventListener("pointermove", (event) => {
    const box = svg.getBoundingClientRect();
    const x = 100 * (event.clientX - box.left) / box.width;
    let best = 0;
    chart.points.forEach((point, index) => {
      if (Math.abs(point.x - x) < Math.abs(chart.points[best].x - x)) best = index;
    });
    show(best);
  });
  svg.addEventListener("pointerleave", clear);
  svg.addEventListener("blur", clear);
  svg.addEventListener("focus", () => show(chart.points.length - 1));
  svg.addEventListener("keydown", (event) => {
    const step = { ArrowLeft: -1, ArrowRight: 1 }[event.key];
    if (!step) return;
    event.preventDefault();
    show(Math.min(chart.points.length - 1, Math.max(0, (chart.selected ?? chart.points.length - 1) + step)));
  });
  return chart;
}

function drawCharts(samples) {
  for (const [key, label, format, limit] of CHARTS) {
    if (!charts.has(key)) {
      charts.set(key, createChart(label));
      find("charts").append(charts.get(key).figure);
    }
    const chart = charts.get(key);
    const start = Date.parse(samples[0]?.at);
    const span = Math.max(1, Date.parse(samples.at(-1)?.at) - start);
    const values = samples.filter((sample) => known(sample[key]));
    const top = limit ?? Math.max(1, ...values.map((sample) => sample[key])) * 1.1;
    chart.points = values.map((sample) => ({
      at: sample.at, value: sample[key],
      x: 100 * (Date.parse(sample.at) - start) / span, y: 40 * (1 - sample[key] / top),
    }));
    chart.format = format;
    chart.value.textContent = format(values.at(-1)?.[key]);
    const highest = Math.max(...values.map((sample) => sample[key]));
    chart.summary = values.length ? `Highest ${format(highest)}` : "Not measured on this system yet";
    if (chart.selected === undefined) chart.note.textContent = chart.summary;
    chart.line.setAttribute("d", chart.points.map((point, index) =>
      `${index ? "L" : "M"}${point.x.toFixed(2)} ${point.y.toFixed(2)}`).join(" "));
    chart.svg.setAttribute("aria-label", `${label}: now ${chart.value.textContent}. ${chart.summary}`);
  }
}

function drawRuns(runs) {
  const names = { succeeded: "Succeeded", failed: "Failed", processing: "Running", interrupted: "Interrupted", unreadable: "Unreadable" };
  const rows = [["Saved runs", String(runs.saved)]];
  for (const [state, count] of Object.entries(runs.outcomes)) rows.push([names[state] ?? state, String(count)]);
  if (runs.inspected) rows.push(
    ["Typical run time", seconds(runs.median_seconds)], ["Longest run", seconds(runs.max_seconds)],
    ["Typical engine CPU time", seconds(runs.median_cpu_seconds)],
    ["Highest engine memory", known(runs.max_peak_rss_bytes) ? bytes(runs.max_peak_rss_bytes) : "Not measured"],
  );
  find("runs").replaceChildren(...rows.flatMap(([name, value]) => [element("dt", name), element("dd", value)]));
  find("failures").replaceChildren(...runs.failures.map((item) =>
    problem(item.code, "failed", `${item.count} of the latest ${runs.inspected} runs`, item.cause, item.action)));
}

function draw(value) {
  const list = value.attention.map((item) => problem(item.source, item.status, item.detail, item.cause, item.action));
  find("attention").replaceChildren(...(list.length ? list : [element("li", "Nothing needs attention.")]));
  const samples = value.samples;
  find("window").textContent = samples.length > 1
    ? `Measured every ${value.sample_seconds} seconds from ${clock(samples[0].at)} to ${clock(samples.at(-1).at)}. Point at a chart or use the arrow keys to read a value.`
    : `Measured every ${value.sample_seconds} seconds. Charts start after the second measurement.`;
  drawCharts(samples);
  fill("services", value.services.map((row) => [row.name, badge(row.status), row.detail]), "No services checked.");
  fill("engines", value.engines.map((row) =>
    [`${row.id} ${row.name}`, badge(row.status, "Ready"), row.detail, row.development]), "The roadmap file is not in this build.");
  fill("routes", value.requests.routes.map((row) => [element("code", row.route), row.count, milliseconds(row.p50_ms),
    milliseconds(row.p95_ms), milliseconds(row.max_ms), row.rejected, row.failed]), "No requests yet.");
  drawRuns(value.runs);
  fill("errors", value.errors.map((row) =>
    [element("code", row.code), row.count, element("code", row.route), row.cause, row.action]), "No errors since start.");
  fill("log", value.log.map((row) => [new Date(row.at).toLocaleString(), row.level, row.event === "message" ? row.message : row.event,
    [row.exception_type, row.code, row.location ?? row.frames?.at(-1)].filter(Boolean).join(" · ")]), "No warnings since start.");
  fill("security", value.security.map((row) => [row.name, badge(row.status, "OK"), row.detail]), "No controls reported.");
  fill("storage", value.storage.map((row) =>
    [row.area, `${row.complete ? "" : "At least "}${bytes(row.bytes)}`, row.files]), "Not measured.");
  fill("packages", value.packages.map((row) => [row.name, badge(row.status, "Installed"), row.version ?? "–", row.detail]), "Not checked.");
}

if (root && context) {
  const refresh = find("refresh");
  const pause = find("pause");
  const status = find("status");
  let timer;
  let paused = false;
  let pending = false;
  let stopped = false;
  const page = bindPage("control", context, () => { stopped = true; clearTimeout(timer); });
  const schedule = () => {
    clearTimeout(timer);
    if (!paused && !stopped && !document.hidden) timer = setTimeout(load, REFRESH_SECONDS * 1000);
  };
  async function load() {
    if (pending || stopped) return;
    clearTimeout(timer);
    pending = true;
    refresh.disabled = true;
    root.setAttribute("aria-busy", "true");
    try {
      const value = await page.fetchCurrent("/observability");
      if (value?.version !== 1) throw new Error("unexpected version");
      draw(value);
      find("body").hidden = false;
      status.textContent = `${SUMMARY[value.status]} Checked at ${clock(value.at)}. Running for ${duration(value.uptime_seconds)}.`;
    } catch {
      if (!stopped) {
        find("body").hidden = true;
        status.textContent = "Measurements are unavailable. Refresh to retry, or run python -m backend.diagnose.";
      }
    } finally {
      pending = false;
      refresh.disabled = false;
      root.setAttribute("aria-busy", "false");
      schedule();
    }
  }
  refresh.addEventListener("click", load);
  pause.addEventListener("click", () => {
    paused = !paused;
    pause.textContent = paused ? "Resume updates" : "Pause updates";
    if (paused) clearTimeout(timer);
    else void load();
  });
  document.addEventListener("visibilitychange", () => { if (!document.hidden && !paused) void load(); });
  void load();
}
