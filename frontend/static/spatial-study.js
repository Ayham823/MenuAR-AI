const root = document.getElementById("p03-study");
const status = document.getElementById("p03-status");
const panel = document.getElementById("p03-views");
const originals = document.getElementById("p03-originals");
const candidates = document.getElementById("p03-candidates");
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
  for (const canvas of panel.querySelectorAll("canvas")) canvas.width = canvas.width;
  for (const side of ["before", "after"]) document.getElementById("p03-" + side + "-metrics").replaceChildren();
  status.textContent = "The spatial study is unavailable in this workspace.";
}

function draw(canvas, cloud, basis, angle) {
  const ctx = canvas.getContext("2d");
  const c = Math.cos(angle), s = Math.sin(angle);
  const points = cloud.tracks.map((t) => [t.position, t.view_indices.includes(cloud.revision - 1), false]);
  for (const pose of cloud.poses) points.push([pose.translation, false, true]);
  const plotted = points.map(([p, latest, camera]) => {
    const [x, y, z] = p.map((v, i) => (v - basis.centre[i]) / basis.span);
    const sideways = x * c + z * s, depth = z * c - x * s;
    return {x: sideways, y: y * 0.95 - depth * 0.31, depth, latest, camera};
  }).sort((a, b) => b.depth - a.depth);
  ctx.fillStyle = "#13212a";
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  const zoom = Math.min(canvas.width, canvas.height) * 0.77;
  for (const p of plotted) {
    ctx.fillStyle = p.camera ? "#dfb0ff" : p.latest ? "#60e3c3" : "#a3afb7";
    ctx.beginPath();
    ctx.arc(canvas.width / 2 + p.x * zoom, canvas.height / 2 - p.y * zoom, p.camera ? 5 : 2.4,
      0, Math.PI * 2);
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

try {
  const [receipt, before, after] = await Promise.all([
    request(base).then((r) => r.json()),
    request(base + "/revisions/" + root.dataset.before).then((r) => r.json()),
    request(base + "/revisions/" + root.dataset.after).then((r) => r.json()),
  ]);
  const sources = await Promise.all(receipt.captures.map((image) =>
    request(base + "/images/" + image.capture_id).then((r) => r.blob())));
  await checkAccess();
  const basis = bounds(before, after);
  let angle = 0.55;
  function render() {
    if (!valid) return;
    for (const [name, revision] of [["before", before], ["after", after]]) {
      const canvas = document.getElementById("p03-" + name);
      canvas.style.maxWidth = "100%";
      draw(canvas, revision, basis, angle);
      document.getElementById("p03-" + name + "-metrics").textContent =
        revision.tracks.length + " inferred points · " + revision.poses.length + " estimated cameras · " +
        revision.new_tracks + " new tracks · " + revision.rejected_observations + " rejected observations";
    }
  }
  render();
  document.getElementById("p03-rotate").addEventListener("click", () => {
    angle += Math.PI / 8;
    render();
  });
  sources.forEach((body, index) => {
    const url = URL.createObjectURL(body);
    urls.push(url);
    const image = document.createElement("img");
    image.src = url;
    image.alt = "Original capture " + (index + 1);
    image.width = 138;
    originals.append(image, " ");
  });
  const usable = after.next_views.filter((row) => row.heuristic_score !== null);
  for (const row of usable) {
    const item = document.createElement("li");
    item.textContent = row.candidate.identifier + " · " + row.visible_support +
        " projected sparse points · heuristic score " + row.heuristic_score.toFixed(3);
    candidates.append(item);
  }
  if (!usable.length) {
    const item = document.createElement("li");
    item.textContent = "No candidate passed the sparse overlap check.";
    candidates.append(item);
  }
  panel.hidden = false;
  status.textContent = before.revision === after.revision
    ? "Only the initial pair qualified. No later reconstruction revision is available."
    : "Validated reconstruction revisions and source images loaded.";
  window.addEventListener("focus", () => checkAccess().catch(clear));
  window.addEventListener("pagehide", clear, {once: true});
} catch {
  clear();
}
