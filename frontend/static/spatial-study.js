const root = document.getElementById("p03-study");
const status = document.getElementById("p03-status");
const panel = document.getElementById("p03-views");
const originals = document.getElementById("p03-originals");
const candidates = document.getElementById("p03-candidates");
const attempts = document.getElementById("p03-attempts");
const picker = document.getElementById("p03-revision");
const selection = document.getElementById("p03-selection");
const guidance = document.getElementById("p03-guidance");
const rootURL = "/api/v1/workspace/research";
const base = rootURL + "/spatial-studies/" + root.dataset.study;
const options = {headers: {"X-Workspace-Context": root.dataset.context}, cache: "no-store"};
const urls = [];
let valid = true;

async function request(url) {
  const response = await fetch(url, options);
  if (!response.ok) throw new Error("The spatial study is unavailable in this workspace.");
  return response;
}

async function checkAccess() {
  await request(rootURL + "/context");
  const receipt = await request(base);
  await receipt.body?.cancel();
}

function clear() {
  valid = false;
  panel.hidden = true;
  for (const url of urls.splice(0)) URL.revokeObjectURL(url);
  originals.replaceChildren();
  candidates.replaceChildren();
  attempts.replaceChildren();
  picker.replaceChildren();
  selection.replaceChildren();
  guidance.replaceChildren();
  for (const canvas of panel.querySelectorAll("canvas")) canvas.width = canvas.width;
  for (const side of ["before", "after"]) document.getElementById("p03-" + side + "-metrics").replaceChildren();
  status.textContent = "The spatial study is unavailable in this workspace.";
}

const COLOURS = {
  latest: {legend: "Teal points have support from the newest view; grey points do not.",
    pick: (track, cloud) => track.view_indices.includes(cloud.revision - 1) ? "#60e3c3" : "#a3afb7"},
  error: {legend: "Median reprojection error per point: teal ≤ 1 px, amber ≤ 2 px, red > 2 px.",
    pick: (track) => {
      const errors = [...track.reprojection_px].sort((a, b) => a - b);
      const median = errors.length ? errors[Math.floor((errors.length - 1) / 2)] : Infinity;
      return median <= 1 ? "#60e3c3" : median <= 2 ? "#ffce68" : "#ff7b7b";
    }},
  views: {legend: "Supporting views per point: grey 2, amber 3, teal 4 or more.",
    pick: (track) => track.view_indices.length >= 4 ? "#60e3c3" :
      track.view_indices.length === 3 ? "#ffce68" : "#a3afb7"},
};

function extent(cloud) {
  const points = cloud.tracks.map((t) => t.position);
  if (!points.length) return null;
  const lo = [0, 1, 2].map((i) => Math.min(...points.map((p) => p[i])));
  const hi = [0, 1, 2].map((i) => Math.max(...points.map((p) => p[i])));
  return {lo, hi, size: hi.map((x, i) => x - lo[i])};
}

function draw(canvas, cloud, basis, view) {
  const ctx = canvas.getContext("2d");
  const cy = Math.cos(view.yaw), sy = Math.sin(view.yaw);
  const cp = Math.cos(view.pitch), sp = Math.sin(view.pitch);
  const zoom = Math.min(canvas.width, canvas.height) * 0.77 * view.zoom;
  function project(p) {
    const [x, y, z] = p.map((v, i) => (v - basis.centre[i]) / basis.span);
    const sideways = x * cy + z * sy, flat = z * cy - x * sy;
    const up = y * cp - flat * sp, depth = flat * cp + y * sp;
    return {x: canvas.width / 2 + sideways * zoom, y: canvas.height / 2 - up * zoom, depth};
  }
  const colour = COLOURS[view.colour];
  const points = cloud.tracks.map((track) => ({...project(track.position), fill: colour.pick(track, cloud)}));
  const cameras = view.cameras ? cloud.poses.map((pose) => ({...project(pose.translation), direction: project(
    pose.translation.map((value, i) => value + 0.11 * basis.span * pose.rotation[i][2]))})) : [];
  ctx.fillStyle = "#13212a";
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  const box = view.box && extent(cloud);
  if (box) {
    const corner = (k) => project([0, 1, 2].map((i) => (k >> i) & 1 ? box.hi[i] : box.lo[i]));
    ctx.strokeStyle = "rgba(223, 230, 238, 0.35)";
    ctx.lineWidth = 1;
    for (let k = 0; k < 8; ++k) {
      for (const bit of [1, 2, 4]) {
        if (k & bit) continue;
        const a = corner(k), b = corner(k | bit);
        ctx.beginPath();
        ctx.moveTo(a.x, a.y);
        ctx.lineTo(b.x, b.y);
        ctx.stroke();
      }
    }
  }
  const plotted = [...points, ...cameras].sort((a, b) => b.depth - a.depth);
  ctx.strokeStyle = "#dfb0ff";
  ctx.lineWidth = 2;
  for (const p of plotted) {
    if (p.direction) {
      ctx.beginPath();
      ctx.moveTo(p.x, p.y);
      ctx.lineTo(p.direction.x, p.direction.y);
      ctx.stroke();
    }
    ctx.fillStyle = p.direction ? "#dfb0ff" : p.fill;
    ctx.beginPath();
    ctx.arc(p.x, p.y, p.direction ? 5 : 2.4, 0, Math.PI * 2);
    ctx.fill();
  }
  canvas.hidden = false;
}

function bounds(...clouds) {
  const points = clouds.flatMap((c) => [...c.tracks.map((t) => t.position), ...c.poses.map((p) => p.translation)]);
  const lo = [0, 1, 2].map((i) => Math.min(...points.map((p) => p[i])));
  const hi = [0, 1, 2].map((i) => Math.max(...points.map((p) => p[i])));
  return {
    centre: lo.map((x, i) => (x + hi[i]) / 2),
    span: Math.max(0.00001, ...hi.map((x, i) => x - lo[i])),
  };
}

function metrics(revision) {
  const errors = revision.tracks.flatMap((track) => track.reprojection_px).sort((a, b) => a - b);
  const midpoint = Math.floor(errors.length / 2);
  const median = errors.length % 2 ? errors[midpoint] : (errors[midpoint - 1] + errors[midpoint]) / 2;
  const reprojection = errors.length ? median.toFixed(2) + " px median reprojection error" :
    "No reprojection error available";
  const box = extent(revision);
  const longest = box && Math.max(...box.size);
  const shape = longest ? " · point extent " + box.size.map((x) => (x / longest).toFixed(2)).join(" : ") +
    " (relative, physical scale unknown)" : "";
  return revision.tracks.length + " inferred points · " + revision.poses.length + " estimated cameras · " +
    revision.new_tracks + " new tracks · " + revision.rejected_observations + " rejected observations · " +
    reprojection + shape;
}

function listItem(text) {
  const item = document.createElement("li");
  item.textContent = text;
  return item;
}

function showEvidence(receipt, revision) {
  const decision = revision.capture_guidance;
  guidance.textContent = decision ? [
    decision.candidate && "Requested orbit step " + decision.candidate,
    decision.reason,
  ].filter(Boolean).join(" · ") : "";
  const accepted = new Set(revision.views.map((view) => view.identifier));
  const rejected = new Map(receipt.rejected_views.map((row) => [row.image_id, row.reason]));
  attempts.replaceChildren(...receipt.captures.map(({capture_id}, index) => {
    let result = "Not included in this revision";
    if (accepted.has(capture_id)) result = "Registered in this revision";
    else if (rejected.has(capture_id)) result = "Rejected by reconstruction · " + rejected.get(capture_id);
    return listItem("Image " + (index + 1) + " · " + result);
  }));
  const usable = revision.next_views.filter((row) => row.heuristic_score !== null);
  candidates.replaceChildren(...usable.map((row, index) => listItem(
    (index === 0 ? "Suggested next view · " : "") + row.candidate.identifier + " · " +
    row.visible_support + " projected sparse points · " + (row.angular_gap * 180 / Math.PI).toFixed(1) +
    "° from the nearest registered direction · heuristic score " + row.heuristic_score.toFixed(3),
  )));
  if (!usable.length) candidates.append(listItem("No candidate passed the sparse overlap check."));
}

try {
  const [receipt, before, latest] = await Promise.all([
    request(base).then((r) => r.json()),
    request(base + "/revisions/" + root.dataset.before).then((r) => r.json()),
    request(base + "/revisions/" + root.dataset.after).then((r) => r.json()),
  ]);
  const sources = await Promise.all(receipt.captures.map((image) =>
    request(base + "/images/" + image.capture_id).then((r) => r.blob())));
  await checkAccess();
  const basis = bounds(before, latest);
  let after = latest;
  const initial = {yaw: 0.55, pitch: 0.33, zoom: 1};
  const view = {...initial, colour: "latest", cameras: true, box: true};
  let requestNumber = 0;
  const control = (id) => document.getElementById("p03-" + id);
  function render() {
    if (!valid) return;
    for (const [name, revision] of [["before", before], ["after", after]]) {
      const canvas = control(name);
      canvas.style.maxWidth = "100%";
      draw(canvas, revision, basis, view);
      control(name + "-metrics").textContent = metrics(revision);
    }
    control("legend").textContent = COLOURS[view.colour].legend;
  }
  function turn(yaw, pitch) {
    view.yaw += yaw;
    view.pitch = Math.max(-1.45, Math.min(1.45, view.pitch + pitch));
    render();
  }
  function scale(factor) {
    view.zoom = Math.max(0.25, Math.min(6, view.zoom * factor));
    render();
  }
  render();
  control("rotate").addEventListener("click", () => turn(Math.PI / 8, 0));
  control("zoom-in").addEventListener("click", () => scale(1.25));
  control("zoom-out").addEventListener("click", () => scale(0.8));
  control("reset").addEventListener("click", () => {
    Object.assign(view, initial);
    render();
  });
  control("colour").addEventListener("change", (event) => {
    view.colour = event.target.value in COLOURS ? event.target.value : "latest";
    render();
  });
  for (const name of ["cameras", "box"]) {
    control(name).addEventListener("change", (event) => {
      view[name] = event.target.checked;
      render();
    });
  }
  for (const name of ["before", "after"]) {
    const canvas = control(name);
    let drag = null;
    canvas.addEventListener("pointerdown", (event) => {
      drag = {x: event.clientX, y: event.clientY};
      canvas.setPointerCapture(event.pointerId);
    });
    canvas.addEventListener("pointermove", (event) => {
      if (!drag) return;
      const dx = event.clientX - drag.x, dy = event.clientY - drag.y;
      drag = {x: event.clientX, y: event.clientY};
      turn(dx * 0.01, dy * 0.01);
    });
    for (const type of ["pointerup", "pointercancel"]) canvas.addEventListener(type, () => { drag = null; });
    canvas.addEventListener("wheel", (event) => {
      event.preventDefault();
      scale(event.deltaY < 0 ? 1.1 : 1 / 1.1);
    }, {passive: false});
    canvas.addEventListener("keydown", (event) => {
      const step = Math.PI / 24;
      const action = {ArrowLeft: () => turn(-step, 0), ArrowRight: () => turn(step, 0),
        ArrowUp: () => turn(0, -step), ArrowDown: () => turn(0, step),
        "+": () => scale(1.25), "=": () => scale(1.25), "-": () => scale(0.8)}[event.key];
      if (!action) return;
      event.preventDefault();
      action();
    });
  }
  sources.forEach((body, index) => {
    const url = URL.createObjectURL(body);
    urls.push(url);
    const image = document.createElement("img");
    image.src = url;
    image.alt = "Original capture " + (index + 1);
    image.width = 138;
    originals.append(image, " ");
  });
  picker.replaceChildren(...receipt.revisions.map(({revision}) =>
    new Option("Revision " + revision, String(revision))));
  picker.value = String(latest.revision);
  picker.disabled = receipt.revisions.length < 2;
  showEvidence(receipt, latest);
  picker.addEventListener("change", async () => {
    const version = Number(picker.value);
    const current = ++requestNumber;
    selection.textContent = "Loading revision " + version + "…";
    try {
      const next = version === latest.revision ? latest : version === before.revision ? before :
        await request(base + "/revisions/" + version).then((r) => r.json());
      await checkAccess();
      if (!valid || current !== requestNumber) return;
      if (next.revision !== version) throw new Error("Study revision mismatch");
      after = next;
      document.getElementById("p03-after-title").textContent = "After · Revision " + version;
      render();
      showEvidence(receipt, next);
      selection.textContent = "Showing revision " + version + ".";
    } catch {
      if (current === requestNumber) clear();
    }
  });
  panel.hidden = false;
  status.textContent = before.revision === after.revision
    ? (receipt.study_mode === "calibrated_pair_preview" ?
      "Two calibrated source views supplied. One initial reconstruction revision is available." :
      "Only the initial pair qualified. No later reconstruction revision is available.")
    : "Validated reconstruction revisions and source images loaded.";
  window.addEventListener("focus", () => checkAccess().catch(clear));
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden && valid) void checkAccess().catch(clear);
  });
  window.addEventListener("pagehide", clear, {once: true});
} catch {
  clear();
}
