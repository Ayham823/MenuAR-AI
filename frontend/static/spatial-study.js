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

function draw(canvas, cloud, basis, angle) {
  const ctx = canvas.getContext("2d");
  const c = Math.cos(angle), s = Math.sin(angle);
  const zoom = Math.min(canvas.width, canvas.height) * 0.77;
  function project(p) {
    const [x, y, z] = p.map((v, i) => (v - basis.centre[i]) / basis.span);
    const sideways = x * c + z * s, depth = z * c - x * s;
    return {x: canvas.width / 2 + sideways * zoom,
      y: canvas.height / 2 - (y * 0.95 - depth * 0.31) * zoom, depth};
  }
  const points = cloud.tracks.map((track) => ({...project(track.position),
    latest: track.view_indices.includes(cloud.revision - 1)}));
  const cameras = cloud.poses.map((pose) => ({...project(pose.translation), direction: project(
    pose.translation.map((value, i) => value + 0.11 * basis.span * pose.rotation[i][2]))}));
  const plotted = [...points, ...cameras].sort((a, b) => b.depth - a.depth);
  ctx.fillStyle = "#13212a";
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  ctx.strokeStyle = "#dfb0ff";
  ctx.lineWidth = 2;
  for (const p of plotted) {
    if (p.direction) {
      ctx.beginPath();
      ctx.moveTo(p.x, p.y);
      ctx.lineTo(p.direction.x, p.direction.y);
      ctx.stroke();
    }
    ctx.fillStyle = p.direction ? "#dfb0ff" : p.latest ? "#60e3c3" : "#a3afb7";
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
  return revision.tracks.length + " inferred points · " + revision.poses.length + " estimated cameras · " +
    revision.new_tracks + " new tracks · " + revision.rejected_observations + " rejected observations · " + reprojection;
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
  let angle = 0.55;
  let requestNumber = 0;
  function render() {
    if (!valid) return;
    for (const [name, revision] of [["before", before], ["after", after]]) {
      const canvas = document.getElementById("p03-" + name);
      canvas.style.maxWidth = "100%";
      draw(canvas, revision, basis, angle);
      document.getElementById("p03-" + name + "-metrics").textContent = metrics(revision);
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
